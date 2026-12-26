from __future__ import annotations
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from s3ntinel.config import Settings, settings

ALERT_RULES = [
    # Structural Level Alerts
    {
        "id": "cross_below_cycle_low",
        "severity": "act",
        "direction": "below",
        "metric": "price",
        "level": 58526.0,
        "level_name": "June cycle low broken ($58,526)",
        "hysteresis": 0.02,
        "cooldown_hours": 72,
        "msg": "BTC traded below the June cycle low. Invalidation of recovery structure.",
    },
    {
        "id": "cross_above_breakout",
        "severity": "watch",
        "direction": "above",
        "metric": "price",
        "level": 87500.0,
        "level_name": "Breakout confirmation ($87,500)",
        "hysteresis": 0.02,
        "cooldown_hours": 72,
        "msg": "BTC broke above $87,500 key resistance.",
    },
    {
        "id": "cross_below_200dma",
        "severity": "watch",
        "direction": "below",
        "metric": "above_200dma_pct",
        "level": 0.0,
        "level_name": "200-day moving average",
        "hysteresis": 0.01,
        "cooldown_hours": 48,
        "msg": "BTC crossed below its 200-day moving average. Trend flipped negative.",
    },
    {
        "id": "cross_above_200dma",
        "severity": "info",
        "direction": "above",
        "metric": "above_200dma_pct",
        "level": 0.0,
        "level_name": "200-day moving average",
        "hysteresis": 0.01,
        "cooldown_hours": 48,
        "msg": "BTC reclaimed its 200-day moving average.",
    },
    {
        "id": "drawdown_deepens_40",
        "severity": "act",
        "direction": "below",
        "metric": "drawdown_pct",
        "level": -40.0,
        "level_name": "-40% drawdown from ATH",
        "hysteresis": 0.02,
        "cooldown_hours": 168,
        "msg": "Drawdown exceeded -40% from ATH. Historical base rate shifts to capitulation.",
    },
    # Positioning & Funding Alerts
    {
        "id": "funding_crowded_long",
        "severity": "watch",
        "direction": "above",
        "metric": "funding_pct",
        "level": 0.05,
        "level_name": "Funding > +0.05%/8h (~55% ann.)",
        "hysteresis": 0.20,
        "cooldown_hours": 24,
        "msg": "Perp funding rate elevated at {value:+.4f}%/8h — longs are heavily crowded. Squeeze risk.",
    },
    {
        "id": "funding_flipped_negative",
        "severity": "info",
        "direction": "below",
        "metric": "funding_pct",
        "level": -0.005,
        "level_name": "Negative funding",
        "hysteresis": 0.50,
        "cooldown_hours": 24,
        "msg": "Perp funding flipped negative ({value:+.4f}%/8h) — shorts paying longs.",
    },
    # Sentiment Extremes
    {
        "id": "fng_extreme_greed",
        "severity": "watch",
        "direction": "above",
        "metric": "fng",
        "level": 80.0,
        "level_name": "Fear & Greed >= 80",
        "hysteresis": 0.10,
        "cooldown_hours": 48,
        "msg": "Fear & Greed index reached {value:.0f} (extreme greed). Historically poor risk/reward entry.",
    },
    {
        "id": "fng_extreme_fear",
        "severity": "watch",
        "direction": "below",
        "metric": "fng",
        "level": 20.0,
        "level_name": "Fear & Greed <= 20",
        "hysteresis": 0.10,
        "cooldown_hours": 48,
        "msg": "Fear & Greed index dropped to {value:.0f} (extreme fear). Accumulation zone.",
    },
    # Macro Yield Headwind
    {
        "id": "ust10y_headwind",
        "severity": "watch",
        "direction": "above",
        "metric": "ust10y",
        "level": 5.01,
        "level_name": "US 10Y Yield > 5.01%",
        "hysteresis": 0.01,
        "cooldown_hours": 72,
        "msg": "US 10-year Treasury yield at {value:.3f}% — macro headwind for risk assets.",
    },
]


class AlertDispatcher:
    def __init__(self, s: Settings | None = None):
        self.s = s or settings
        self.state_file = self.s.state_dir / "alert_state.json"
        self.s.state_dir.mkdir(parents=True, exist_ok=True)

    def load_state(self) -> dict:
        if self.state_file.exists():
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_state(self, state: dict) -> None:
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        except Exception:
            pass

    def evaluate(self, metrics: dict, now: datetime | None = None) -> list[dict]:
        now_utc = now or datetime.now(timezone.utc)
        st = self.load_state()
        fired_alerts = []

        sev_rank = {"act": 3, "watch": 2, "info": 1}
        min_rank = sev_rank.get(self.s.min_alert_severity.lower(), 1)

        for rule in ALERT_RULES:
            r_id = rule["id"]
            metric_key = rule["metric"]
            val = metrics.get(metric_key)
            if val is None:
                continue

            threshold = rule["level"]
            direction = rule["direction"]
            hyst = rule["hysteresis"]
            cd_hours = rule["cooldown_hours"]

            r_state = st.get(r_id, {"armed": True, "last_fired": 0})
            is_armed = r_state.get("armed", True)
            last_fired_ts = r_state.get("last_fired", 0)
            elapsed_hours = (now_utc.timestamp() - last_fired_ts) / 3600.0

            # Condition Check
            crossed = (direction == "above" and val >= threshold) or (direction == "below" and val <= threshold)
            rearm_level = threshold * (1.0 - hyst) if direction == "above" else threshold * (1.0 + hyst)

            # Re-arm check
            if not is_armed:
                rearmed = (direction == "above" and val < rearm_level) or (direction == "below" and val > rearm_level)
                if rearmed:
                    r_state["armed"] = True

            # Fire Trigger
            if crossed and r_state.get("armed", True) and elapsed_hours >= cd_hours:
                r_state["armed"] = False
                r_state["last_fired"] = now_utc.timestamp()

                alert_data = {
                    "rule_id": r_id,
                    "severity": rule["severity"],
                    "title": rule["level_name"],
                    "message": rule["msg"].format(value=val),
                    "current_value": val,
                    "timestamp": now_utc.isoformat(),
                }

                if sev_rank.get(rule["severity"], 1) >= min_rank:
                    fired_alerts.append(alert_data)

            st[r_id] = r_state

        self.save_state(st)
        return fired_alerts

    def _telegram_post(self, method: str, payload: dict) -> dict | None:
        """POST a Bot API method as JSON; returns the decoded body or None."""
        if not self.s.telegram_bot_token:
            return None
        try:
            url = f"https://api.telegram.org/bot{self.s.telegram_bot_token}/{method}"
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "User-Agent": "s3ntinel/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"[dispatcher] Telegram {method} error: {e}")
            return None

    def send_telegram(self, text: str, reply_markup: dict | None = None) -> bool:
        if not self.s.telegram_bot_token or not self.s.telegram_chat_id:
            return False
        payload = {
            "chat_id": self.s.telegram_chat_id,
            "text": text,
            "parse_mode": "HTML",
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        res = self._telegram_post("sendMessage", payload)
        return bool(res and res.get("ok", False))

    def get_updates(
        self,
        offset: int = 0,
        timeout: int = 0,
        allowed_updates: list[str] | None = None,
    ) -> list[dict]:
        """Fetch pending Telegram updates (GET semantics, like the bot).

        With ``allowed_updates=["callback_query"]`` the worker can drain
        button presses without consuming chat messages meant for the
        interactive bot. Returns [] on any failure/unconfigured token.
        """
        if not self.s.telegram_bot_token:
            return []
        try:
            params = {"offset": offset, "timeout": timeout}
            if allowed_updates:
                params["allowed_updates"] = json.dumps(allowed_updates)
            query = urllib.parse.urlencode(params)
            url = f"https://api.telegram.org/bot{self.s.telegram_bot_token}/getUpdates?{query}"
            req = urllib.request.Request(url, headers={"User-Agent": "s3ntinel/1.0"})
            with urllib.request.urlopen(req, timeout=timeout + 10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if data.get("ok"):
                return data.get("result", []) or []
            return []
        except Exception as e:
            print(f"[dispatcher] Telegram getUpdates error: {e}")
            return []

    def answer_callback_query(self, callback_query_id: str, text: str = "", show_alert: bool = False) -> bool:
        """Acknowledge a button press (toast, or modal if show_alert)."""
        res = self._telegram_post("answerCallbackQuery", {
            "callback_query_id": callback_query_id,
            "text": text[:200],
            "show_alert": show_alert,
        })
        return bool(res and res.get("ok", False))

    def edit_message_text(
        self,
        chat_id: str,
        message_id: int,
        text: str,
        reply_markup: dict | None = None,
    ) -> bool:
        """Edit a sent message in place (e.g. stamp ⭐/⏭ decisions on it)."""
        payload = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "parse_mode": "HTML",
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        res = self._telegram_post("editMessageText", payload)
        return bool(res and res.get("ok", False))
