"""Ticker -> mint mapping via DexScreener search (spec §5, paranoid).

Rules, in order:
1. Announced contract address (when present) must resolve to a Solana
   pair carrying that mint — symbol lookalikes never override it.
2. Else symbol/name search: Solana pairs whose baseToken matches,
   highest liquidity wins.
3. No match ⇒ None (caller logs UNMAPPED; never enters).
"""
from __future__ import annotations

import urllib.parse
import urllib.request
import json
from typing import Any

from .announcements import UA


def fetch_symbol_pairs(query: str, timeout: float = 10.0) -> list[dict[str, Any]]:
    """DexScreener symbol/name search (pairs list; may be empty)."""
    url = "https://api.dexscreener.com/latest/dex/search?q=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers=dict(UA))
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    pairs = payload.get("pairs") if isinstance(payload, dict) else None
    return [p for p in (pairs or []) if isinstance(p, dict)]


def _liquidity(pair: dict) -> float:
    liq = pair.get("liquidity")
    if isinstance(liq, dict):
        try:
            return float(liq.get("usd") or 0.0)
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def _price(pair: dict) -> float | None:
    try:
        return float(pair.get("priceUsd"))
    except (TypeError, ValueError):
        return None


def _normalize(pair: dict, mint: str) -> dict[str, Any]:
    base = pair.get("baseToken") or {}
    return {
        "mint": mint,
        "symbol": base.get("symbol"),
        "name": base.get("name"),
        "pair_address": pair.get("pairAddress"),
        "price_usd": _price(pair),
        "liquidity_usd": _liquidity(pair),
        "dex_id": pair.get("dexId"),
    }


def select_pair(pairs: list[dict[str, Any]], symbol: str | None = None,
                contract: str | None = None) -> dict[str, Any] | None:
    """Pure selection over a DexScreener pairs payload (see module doc)."""
    solana = [p for p in (pairs or [])
              if p.get("chainId") == "solana" and isinstance(p.get("baseToken"), dict)]

    if contract:
        matches = []
        for p in solana:
            base = p.get("baseToken") or {}
            quote = p.get("quoteToken") or {}
            if base.get("address") == contract:
                matches.append((p, contract))
            elif isinstance(quote, dict) and quote.get("address") == contract:
                matches.append((p, contract))
        if not matches:
            return None
        matches.sort(key=lambda pm: _liquidity(pm[0]), reverse=True)
        return _normalize(matches[0][0], matches[0][1])

    if not symbol:
        return None
    wanted = symbol.strip().upper()
    matches = []
    for p in solana:
        base = p.get("baseToken") or {}
        sym = str(base.get("symbol") or "").strip().upper()
        name = str(base.get("name") or "").strip().upper()
        addr = base.get("address")
        if addr and (sym == wanted or name == wanted):
            matches.append(p)
    if not matches:
        return None
    matches.sort(key=_liquidity, reverse=True)
    best = matches[0]
    return _normalize(best, str((best.get("baseToken") or {}).get("address")))
