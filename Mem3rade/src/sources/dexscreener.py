"""DexScreener client (free, no API key required).

Used both for DISCOVERY (newly profiled / boosted tokens) and for live
MARKET DATA (price, liquidity, volume, buy/sell counts per token). DexScreener
covers Solana, Ethereum, Base and BSC, so it is our primary multi-chain feed.
"""
from __future__ import annotations

import time
from typing import Dict, List, Optional

import requests

from ..log import logger
from ..models import Chain, TokenCandidate

BASE = "https://api.dexscreener.com"


class DexScreenerClient:
    def __init__(self, timeout: int = 15):
        self.session = requests.Session()
        self.timeout = timeout

    # ----- discovery -----
    def token_profiles(self) -> List[Dict]:
        try:
            r = self.session.get(f"{BASE}/token-profiles/latest/v1", timeout=self.timeout)
            if r.status_code == 200:
                return r.json()
        except Exception as e:  # pragma: no cover
            logger.warning("dexscreener profiles error: %s", e)
        return []

    def token_boosts(self) -> List[Dict]:
        try:
            r = self.session.get(f"{BASE}/token-boosts/latest/v1", timeout=self.timeout)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        return []

    # ----- market data -----
    def get_pairs(self, addresses: List[str]) -> Dict[str, Dict]:
        """Return {address_lower: best_pair_dict} for the given token addresses.
        Picks the highest-liquidity pair per token."""
        out: Dict[str, Dict] = {}
        for i in range(0, len(addresses), 30):
            batch = addresses[i:i + 30]
            try:
                r = self.session.get(
                    f"{BASE}/latest/dex/tokens/{','.join(batch)}", timeout=self.timeout)
                if r.status_code != 200:
                    continue
                data = r.json()
                for pair in data.get("pairs") or []:
                    addr = (pair.get("baseToken") or {}).get("address", "").lower()
                    if not addr:
                        continue
                    cur = out.get(addr)
                    liq = (pair.get("liquidity") or {}).get("usd") or 0
                    if cur is None or ((cur.get("liquidity") or {}).get("usd") or 0) < liq:
                        out[addr] = pair
            except Exception as e:  # pragma: no cover
                logger.warning("dexscreener pairs error: %s", e)
        return out

    def search(self, query: str) -> List[Dict]:
        try:
            r = self.session.get(f"{BASE}/latest/dex/search", params={"q": query},
                                 timeout=self.timeout)
            if r.status_code == 200:
                return r.json().get("pairs") or []
        except Exception:
            pass
        return []


def _socials_from_pair(pair: Dict) -> List[str]:
    info = pair.get("info") or {}
    out = []
    for s in info.get("socials") or []:
        if s.get("url"):
            out.append(s["url"])
    for w in info.get("websites") or []:
        if w.get("url"):
            out.append(w["url"])
    return out


def pair_to_candidate(pair: Dict, source: str = "dexscreener") -> TokenCandidate:
    base = pair.get("baseToken") or {}
    chain = Chain.from_str(pair.get("chainId", "solana"))
    now_ms = time.time() * 1000
    created = pair.get("pairCreatedAt") or now_ms
    age = max(0.0, (now_ms - created) / 1000.0)
    txns = pair.get("txns") or {}
    t5 = txns.get("m5") or {}
    t1 = txns.get("h1") or {}
    vol = pair.get("volume") or {}
    pc = pair.get("priceChange") or {}
    info = pair.get("info") or {}
    return TokenCandidate(
        chain=chain,
        address=base.get("address", ""),
        symbol=base.get("symbol", ""),
        name=base.get("name", ""),
        dex=pair.get("dexId", ""),
        pair_address=pair.get("pairAddress", ""),
        source=source,
        price_usd=float(pair.get("priceUsd") or 0),
        liquidity_usd=(pair.get("liquidity") or {}).get("usd") or 0,
        volume_24h=vol.get("h24") or 0,
        volume_5m=vol.get("m5") or 0,
        market_cap=pair.get("marketCap") or 0,
        fdv=pair.get("fdv") or 0,
        age_seconds=age,
        buys_5m=int(t5.get("buys") or 0),
        sells_5m=int(t5.get("sells") or 0),
        buys_1h=int(t1.get("buys") or 0),
        sells_1h=int(t1.get("sells") or 0),
        price_change_5m_pct=float(pc.get("m5") or 0),
        price_change_1h_pct=float(pc.get("h1") or 0),
        price_change_24h_pct=float(pc.get("h24") or 0),
        socials=_socials_from_pair(pair),
        websites=[w.get("url") for w in info.get("websites") or [] if w.get("url")],
        image_url=info.get("imageUrl", ""),
    )
