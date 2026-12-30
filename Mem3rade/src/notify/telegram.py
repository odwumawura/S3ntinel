"""Telegram notifier — sends alerts when the bot recommends a token, executes a
paper/live trade, or trips a risk limit. Uses the plain Bot API (no deps).

If TELEGRAM_BOT_TOKEN/CHAT_ID are missing, notifications silently no-op so the
bot still runs.
"""
from __future__ import annotations

import time
from typing import Dict, List, Optional

import requests

from ..config import Config
from ..log import logger

API = "https://api.telegram.org/bot{token}/{method}"


class Notifier:
    def __init__(self, config: Config):
        self.config = config
        self.token = config.secrets.get("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = config.secrets.get("TELEGRAM_CHAT_ID", "")
        self.enabled = bool(self.token and self.chat_id)
        if not self.enabled:
            logger.info("notify: Telegram not configured — alerts disabled "
                        "(set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env)")

    def send(self, text: str, silent: bool = False) -> bool:
        if not self.enabled:
            return False
        try:
            r = requests.post(API.format(token=self.token, method="sendMessage"),
                              json={"chat_id": self.chat_id, "text": text,
                                    "parse_mode": "HTML",
                                    "disable_notification": silent},
                              timeout=12)
            return r.status_code == 200
        except Exception as e:  # pragma: no cover
            # requests exceptions embed the full URL (which contains the bot
            # token) — scrub it before logging
            msg = str(e).replace(self.token, "***") if self.token else str(e)
            logger.warning("telegram send failed: %s", msg)
            return False

    # ------------------------------------------------------------- #
    def recommendation(self, report_dict: Dict, rationale: Optional[str] = None) -> bool:
        c_score = report_dict.get("alpha_score", 0)
        s_score = report_dict.get("safety_score", 0)
        lines = [
            "🎯 <b>RECOMMENDATION</b>",
            f"<b>{report_dict.get('symbol')}</b> "
            f"({report_dict.get('chain')} · {report_dict.get('dex')})",
            f"<code>{report_dict.get('address')}</code>",
            "",
            f"mcap ${report_dict.get('market_cap', 0):,.0f} · "
            f"liq ${report_dict.get('liquidity_usd', 0):,.0f} · "
            f"vol24h ${report_dict.get('volume_24h', 0):,.0f}",
            f"1h {report_dict.get('_chg_1h', 0):+.1f}% · "
            f"age {report_dict.get('age_seconds', 0)/3600:.1f}h",
            "",
            f"alpha {c_score:.0f}/100 · safety {s_score:.0f}/100 · "
            f"strategy {report_dict.get('strategy', '-')}",
        ]
        if report_dict.get("warnings"):
            lines.append("⚠️ " + "; ".join(report_dict["warnings"][:2]))
        if rationale:
            lines += ["", rationale]
        return self.send("\n".join(lines))

    def trade(self, symbol: str, side: str, size_usd: float, price: float,
              mode: str = "paper", reason: str = "",
              rationale: Optional[str] = None) -> bool:
        emoji = "🟢" if side == "buy" else "🔴"
        text = (f"{emoji} <b>{side.upper()}</b> {symbol} ${size_usd:,.2f} "
                f"@ {price:.10f} [{mode}]"
                + (f"\nreason: {reason}" if reason else ""))
        if rationale:
            text += f"\n\n{rationale}"
        return self.send(text)

    def risk_event(self, text: str) -> bool:
        return self.send(f"🛑 <b>RISK</b>\n{text}")

    def summary(self, lines: List[str]) -> bool:
        return self.send("📊 <b>STATUS</b>\n" + "\n".join(lines))

    # ============================================================== #
    # COPILOT MODE — 1-tap Opportunity Cards (S3ntinel LESSONS A-1)
    # Human approves the ENTRY; the EXIT law stays machine-enforced.
    # Any Telegram failure ⇒ "timeout" (fail-closed: no blind entries).
    # ============================================================== #
    def _tg(self, method: str, payload: dict,
            timeout_override: Optional[int] = None) -> Optional[dict]:
        """POST to the Bot API; returns the parsed `result` or None.
        Exceptions are token-scrubbed before logging (same drill as send)."""
        if not self.enabled:
            return None
        try:
            r = requests.post(API.format(token=self.token, method=method),
                              json=payload,
                              timeout=timeout_override or 15)
            if r.status_code != 200:
                logger.warning("telegram %s failed: HTTP %s", method,
                               r.status_code)
                return None
            data = r.json()
            return data.get("result") if data.get("ok") else None
        except Exception as e:
            msg = str(e).replace(self.token, "***") if self.token else str(e)
            logger.warning("telegram %s failed: %s", method, msg)
            return None

    def send_opportunity_card(self, card: Dict, card_id: str) -> bool:
        """Send an Approve/Dismiss card. `card` holds the display fields.
        Returns True iff the message (with keyboard) was accepted."""
        if not self.enabled:
            return False
        kb = {"inline_keyboard": [[
            {"text": "⚡ Approve", "callback_data": f"copilot:{card_id}:yes"},
            {"text": "✕ Dismiss", "callback_data": f"copilot:{card_id}:no"},
        ]]}
        tps = card.get("tps") or []
        lines = [
            "🃏 <b>OPPORTUNITY — needs your tap</b>",
            f"<b>{card.get('symbol')}</b> ({card.get('chain')}) · "
            f"{card.get('strategy')}",
            f"mcap ${card.get('mcap_usd', 0):,.0f} · "
            f"liq ${card.get('liq_usd', 0):,.0f} · "
            f"1h {card.get('chg_1h_pct', 0):+.1f}%",
            f"alpha {card.get('alpha', 0):.0f}/100 · "
            f"safety {card.get('safety', 0):.0f}/100",
            f"size ${card.get('size_usd', 0):,.2f} · stop "
            f"{card.get('stop_loss_pct', 0):.0f}% · "
            f"TPs {'/'.join(str(t) for t in tps)} · trail "
            f"{card.get('trail_pct', 0):.0f}%",
            "",
            f"<i>auto-dismiss in {card.get('wait_s', 45)}s · exits stay "
            f"automatic either way</i>",
        ]
        res = self._tg("sendMessage", {
            "chat_id": self.chat_id, "text": "\n".join(lines),
            "parse_mode": "HTML", "reply_markup": kb,
        })
        return bool(res and res.get("message_id"))

    def _poll_updates(self, timeout_s: int) -> Optional[list]:
        """Single getUpdates consumer (ONE offset for the whole process —
        the approval waiter and the command receiver share it; they never
        run concurrently since the engine is single-threaded)."""
        tg_timeout = max(1, min(10, int(timeout_s)))
        res = self._tg("getUpdates", {
            "offset": getattr(self, "_tg_offset", 0),
            "timeout": tg_timeout,
            "allowed_updates": ["callback_query", "message"],
        }, timeout_override=tg_timeout + 8)
        if res is None:
            return None
        for upd in res or []:
            self._tg_offset = max(getattr(self, "_tg_offset", 0),
                                  int(upd.get("update_id", 0)) + 1)
        return res

    def poll_commands(self, handler, timeout_s: int = 4) -> None:
        """Drain Telegram updates and route TEXT COMMANDS ("/status", …)
        to `handler(text)`. Only messages from OUR chat AND our account are
        honored (group members / strangers ignored). callback_query updates
        that arrive while no card is pending are dropped (stale taps)."""
        if not self.enabled:
            return
        res = self._poll_updates(timeout_s)
        if not res:
            return
        for upd in res:
            msg = upd.get("message") or {}
            text = (msg.get("text") or "").strip()
            if not text.startswith("/"):
                continue
            chat = str((msg.get("chat") or {}).get("id"))
            frm = str((msg.get("from") or {}).get("id"))
            our = str(self.chat_id)
            if frm != our or chat != our:     # strict: owner's private chat
                continue
            try:
                handler(text.split()[0].split("@")[0].lower(), text)
            except Exception as e:
                logger.warning("telegram command handler failed: %s",
                               type(e).__name__)

    def wait_for_approval(self, card_id: str, timeout_s: int = 45) -> str:
        """Poll getUpdates for the card's button tap. Returns
        "approved" | "dismissed" | "timeout". Security: only callbacks from
        OUR chat AND account are honored (callback_data is guessable). Any
        API failure ⇒ "timeout" (fail-closed)."""
        if not self.enabled:
            return "timeout"
        deadline = time.time() + timeout_s
        verdict = "timeout"
        while time.time() < deadline:
            remaining = max(1, int(deadline - time.time()))
            res = self._poll_updates(min(8, remaining))
            if res is None:
                return "timeout"     # API failure ⇒ fail-closed
            for upd in res or []:
                cq = upd.get("callback_query") or {}
                data = cq.get("data") or ""
                if not data.startswith(f"copilot:{card_id}:"):
                    continue
                chat = str(((cq.get("message") or {}).get("chat") or {}).get("id"))
                frm = str((cq.get("from") or {}).get("id"))
                our = str(self.chat_id)
                # strict: BOTH the chat and the tapper must be our configured
                # chat id (owner's private chat) — group members / strangers
                # / forwarded-card taps are all ignored
                if not (frm == our and chat == our):
                    continue
                self._tg("answerCallbackQuery",
                         {"callback_query_id": cq.get("id")})
                verdict = ("approved" if data.endswith(":yes")
                           else "dismissed")
                break
            if verdict != "timeout":
                break
        return verdict
