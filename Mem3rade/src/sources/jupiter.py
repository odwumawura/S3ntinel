"""Jupiter quote client (shared by paper fills and the honeypot simulator).

Host history (2025-2026): `quote-api.jup.ag/v6` was sunset in favor of
`lite-api.jup.ag/swap/v1`. We try the lite host first and keep the old v6
host as a fallback so a host-side cutover degrades to "try both" instead of
silently disabling real-quote fills.
"""
from __future__ import annotations

from typing import Dict, Optional

import requests

from ..log import logger

JUP_HOSTS = [
    "https://lite-api.jup.ag/swap/v1",
    "https://quote-api.jup.ag/v6",
]


def jupiter_quote(session: Optional[requests.Session], input_mint: str,
                  output_mint: str, amount_raw: int,
                  slippage_bps: int = 150, timeout: int = 8) -> Optional[Dict]:
    """Return the raw quote dict (outAmount, priceImpactPct, routePlan...) or
    None when no host can quote this pair (e.g. pre-graduation mints)."""
    getter = session.get if session is not None else requests.get
    for base in JUP_HOSTS:
        try:
            r = getter(f"{base}/quote", params={
                "inputMint": input_mint, "outputMint": output_mint,
                "amount": int(amount_raw), "slippageBps": slippage_bps},
                timeout=timeout)
            if r.status_code == 200:
                d = r.json()
                if d.get("outAmount"):
                    return d
            # 4xx (not tradable / bad params) → next host might know the pair
        except Exception as e:  # pragma: no cover
            logger.debug("jupiter host %s failed: %s", base, e)
    return None


def quote_price_impact_pct(quote: Optional[Dict]) -> Optional[float]:
    """priceImpactPct from a quote dict → PERCENT (None-safe)."""
    if not quote:
        return None
    v = quote.get("priceImpactPct")
    if v is None:
        return None
    try:
        f = float(v)
    except Exception:
        return None
    return f * 100 if f <= 1.0 else f
