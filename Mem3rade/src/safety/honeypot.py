"""Honeypot / sell-block detection.

Strategy:
  * Solana: simulate a buy then an immediate sell via Jupiter's quote API.
    If the sell quote fails, or returns far less than the buy cost, the token
    cannot be exited -> honeypot. If Jupiter cannot quote the token at all
    (pre-migration pump.fun mints are not indexed), fall back to a DexScreener
    heuristic: many buys but effectively zero sells = likely sell-blocked.
  * EVM: GoPlus runs a real simulation server-side and returns `is_honeypot`;
    the checker uses that, so nothing extra needed here.
"""
from __future__ import annotations

from typing import Dict

import requests

from ..log import logger
from ..models import TokenCandidate

SOL = "So11111111111111111111111111111111111111112"
BUY_LAMPORTS = 10_000_000  # 0.01 SOL simulated buy


class HoneypotChecker:
    def __init__(self, timeout: int = 12):
        self.session = requests.Session()
        self.timeout = timeout

    def jupiter_roundtrip(self, token_mint: str) -> Dict[str, object]:
        """Simulated SOL -> token -> SOL round trip. Never throws."""
        from ..sources.jupiter import jupiter_quote
        try:
            buy = jupiter_quote(self.session, SOL, token_mint, BUY_LAMPORTS,
                                slippage_bps=50, timeout=self.timeout)
            if not buy:
                return {"ok": False, "reason": "no buy quote"}
            bout = int(buy.get("outAmount", 0))
            if bout <= 0:
                return {"ok": False, "reason": "no buy output"}
            sell = jupiter_quote(self.session, token_mint, SOL, bout,
                                 slippage_bps=900, timeout=self.timeout)
            if not sell:
                return {"ok": False, "sell_fails": True,
                        "reason": "sell quote failed"}
            sout = int(sell.get("outAmount", 0))
            if sout <= BUY_LAMPORTS * 0.5:
                # round trip loses >50% -> tax/block makes exit uneconomical
                return {"ok": False, "sell_fails": True,
                        "reason": f"round trip returns {sout / BUY_LAMPORTS:.0%} of input"}
            return {"ok": True, "sell_lamports": sout}
        except Exception as e:  # pragma: no cover
            logger.debug("jupiter roundtrip error: %s", e)
            return {"ok": False, "reason": str(e)}

    def evaluate(self, c: TokenCandidate) -> Dict[str, object]:
        if c.chain.family == "solana":
            res = self.jupiter_roundtrip(c.address)
            if res.get("ok"):
                return {"honeypot": False, "method": "jupiter"}
            if res.get("sell_fails"):
                return {"honeypot": True, "method": "jupiter",
                        "reason": res.get("reason")}
            # Jupiter couldn't quote (likely pre-graduation) -> heuristic
            only_buys = (c.sells_5m + c.sells_1h) == 0 and (c.buys_5m + c.buys_1h) > 5
            return {"honeypot": only_buys, "method": "dex_heuristic",
                    "only_buys": only_buys,
                    # S3ntinel probes law: exit is UNKNOWN here (no route).
                    # unknown must be able to BLOCK, not pass silently.
                    "route_unknown": True}
        return {"honeypot": False, "method": "goplus", "skipped": True}
