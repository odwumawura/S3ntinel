"""GoPlus Security client (EVM + Solana). Free, no key required.

Covers EVM chains (chain_id 1/56/8453...) and Solana. Gives buy/sell tax,
holder concentration, honeypot flag, creator share, open-source status and
top holders. We use it as the primary EVM safety source and a Solana cross-check.
"""
from __future__ import annotations

import time
from typing import Dict, List, Optional

import requests

from ..log import logger
from ..models import Chain

EVM_URL = "https://api.gopluslabs.io/api/v1/token_security/{chain_id}"
SOL_URL = "https://api.gopluslabs.io/api/v1/solana/token_security"


class GoPlusClient:
    def __init__(self, timeout: int = 15):
        self.timeout = timeout
        self.session = requests.Session()

    def security(self, chain: Chain, address: str) -> Optional[Dict]:
        if chain.family == "evm":
            cid = chain.goplus_chain_id
            if cid is None:
                return None
            url = EVM_URL.format(chain_id=cid)
        else:
            url = SOL_URL
        try:
            r = self.session.get(url, params={"contract_addresses": address},
                                 timeout=self.timeout)
            if r.status_code != 200:
                return None
            data = r.json()
            if data.get("code") != 1:
                return None
            result = data.get("result") or {}
            return result.get(address.lower()) or result.get(address) or None
        except Exception as e:  # pragma: no cover
            logger.debug("goplus error: %s", e)
            return None

    @staticmethod
    def parse(report: Optional[Dict]) -> Dict:
        if not report:
            return {"ok": False}
        def num(x, d=0.0):
            try:
                return float(x)
            except Exception:
                return d
        def pct(x):
            """GoPlus fractions ('0.05' = 5%) -> percent."""
            v = num(x)
            return v * 100 if v <= 1.0 else v
        holders = report.get("holders") or []
        top_pct = max([pct(h.get("percent")) for h in holders], default=0.0)
        return {
            "ok": True,
            "buy_tax": pct(report.get("buy_tax")),
            "sell_tax": pct(report.get("sell_tax")),
            "is_honeypot": str(report.get("is_honeypot", "")).lower()
                           in ("1", "true", "yes"),
            "cannot_sell": str(report.get("cannot_sell", "")).lower()
                            in ("1", "true", "yes"),
            "can_sell": str(report.get("can_sell", "")).lower()
                       in ("1", "true", "yes"),
            "holder_count": int(num(report.get("holder_count"), 0)),
            "creator_percent": pct(report.get("creator_percent")),
            "top_holder_pct": top_pct,
            "is_open_source": str(report.get("is_open_source", "")).lower()
                              in ("1", "true", "yes"),
            "holders": holders,
        }
