"""Discovery manager: pulls candidate tokens from every enabled source, merges
and de-duplicates them, and applies the cheap pre-safety filters from config
(min/max market cap, liquidity, volume, age). Heavy safety checks happen later.
"""
from __future__ import annotations

import time
from typing import Dict, List

from ..config import Config
from ..log import logger
from ..models import Chain, TokenCandidate
from .dexscreener import DexScreenerClient, pair_to_candidate


class Discovery:
    def __init__(self, config: Config):
        self.config = config
        self.ds = DexScreenerClient()
        self.sources_cfg = config.get("discovery", "sources", default={})

    def _collect_addresses(self) -> Dict[str, str]:
        """address(lower) -> source_name"""
        found: Dict[str, str] = {}
        if self.sources_cfg.get("dexscreener_profiles", True):
            for p in self.ds.token_profiles():
                addr = (p.get("tokenAddress") or "").lower()
                ch = (p.get("chainId") or "solana").lower()
                if addr:
                    found.setdefault(f"{ch}:{addr}", "dexscreener_profiles")
        if self.sources_cfg.get("dexscreener_boosts", True):
            for b in self.ds.token_boosts():
                addr = (b.get("tokenAddress") or "").lower()
                ch = (b.get("chainId") or "solana").lower()
                if addr:
                    found.setdefault(f"{ch}:{addr}", "dexscreener_boosts")
        # RugCheck "new" tokens (Solana) - gives fresh mints
        if self.sources_cfg.get("rugcheck_new", True):
            found.update(self._rugcheck_new())
        return found

    def _rugcheck_new(self) -> Dict[str, str]:
        import requests
        out: Dict[str, str] = {}
        try:
            r = requests.get("https://api.rugcheck.xyz/v1/tokens/new", timeout=15)
            if r.status_code == 200:
                for item in r.json() or []:
                    mint = (item.get("mint") or "").lower()
                    if mint:
                        out[f"solana:{mint}"] = "rugcheck_new"
        except Exception as e:  # pragma: no cover
            logger.debug("rugcheck_new error: %s", e)
        return out

    def discover(self) -> List[TokenCandidate]:
        dcfg = self.config.get("discovery", default={})
        addrs = self._collect_addresses()
        # limit
        maxc = int(dcfg.get("max_candidates_per_scan", 60))
        chain_filter = {c.value for c in self.config.chains}

        # group addresses by chain for batched pair fetches
        by_chain: Dict[str, List[str]] = {}
        for key in list(addrs.keys())[: maxc * 3]:
            chain, addr = key.split(":", 1)
            if chain not in chain_filter:
                continue
            by_chain.setdefault(chain, []).append(addr)

        candidates: List[TokenCandidate] = []
        for chain, alist in by_chain.items():
            pairs = self.ds.get_pairs(alist)
            for addr, pair in pairs.items():
                c = pair_to_candidate(pair, source=addrs.get(f"{chain}:{addr}", "dexscreener"))
                if self._passes_prescan(c, dcfg):
                    candidates.append(c)

        # sort: highest alpha-ish signal first (liquidity + volume) for early cut
        candidates.sort(key=lambda c: (c.liquidity_usd + c.volume_24h), reverse=True)
        return candidates[:maxc]

    @staticmethod
    def _passes_prescan(c: TokenCandidate, dcfg: dict) -> bool:
        if c.market_cap and not (dcfg.get("min_market_cap_usd", 0) <= c.market_cap <= dcfg.get("max_market_cap_usd", 1e12)):
            return False
        if c.liquidity_usd < dcfg.get("min_liquidity_usd", 0):
            return False
        if c.volume_24h < dcfg.get("min_volume_24h_usd", 0):
            return False
        age = c.age_seconds
        if age < dcfg.get("min_age_seconds", 0) or age > dcfg.get("max_age_seconds", 1e12):
            return False
        return True
