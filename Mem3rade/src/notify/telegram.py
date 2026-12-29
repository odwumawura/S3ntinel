"""Telegram notifier — sends alerts when the bot recommends a token, executes a
paper/live trade, or trips a risk limit. Uses the plain Bot API (no deps).

If TELEGRAM_BOT_TOKEN/CHAT_ID are missing, notifications silently no-op so the
bot still runs.
"""
from __future__ import annotations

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
