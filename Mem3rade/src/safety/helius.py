"""Helius client — wallet-activity monitoring for emergency exits.

Uses the free Helius Enhanced API (`/v0/addresses/{wallet}/transactions`,
parsed transactions). One job: given a wallet we watch (token creator, an
insider, or the largest holder — chosen at ENTRY and stored on the position),
detect whether that wallet SOLD the token since our entry. That is the
"dev sells → bail" exit, which previously had no data source.

Shape verified live (2026-12-27): tx dicts carry
  {type, timestamp, tokenTransfers: [{mint, fromUserAccount, toUserAccount,
   tokenAmount, ...}], ...}
A SELL of the watched mint = a transfer of that mint FROM the wallet in a
SWAP (dex sell) or TRANSFER. Incoming transfers (toUserAccount == wallet)
are buys and must NOT trigger.
"""
from __future__ import annotations

from typing import Dict, List, Optional

import requests

from ..log import logger

SELL_TYPES = {"SWAP", "TRANSFER"}


class HeliusClient:
    def __init__(self, api_key: str, timeout: int = 12):
        self.api_key = (api_key or "").strip()
        self.timeout = timeout
        self.session = requests.Session()
        self.last_error = ""

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    # ------------------------------------------------------------ #
    def wallet_transactions(self, wallet: str, limit: int = 25) -> List[Dict]:
        """Parsed recent transactions for a wallet. [] on any failure
        (rate limits, unknown wallet) — never raises."""
        if not self.enabled or not wallet:
            return []
        try:
            r = self.session.get(
                f"https://api.helius.xyz/v0/addresses/{wallet}/transactions",
                params={"api-key": self.api_key, "limit": limit},
                timeout=self.timeout)
            if r.status_code == 200:
                self.last_error = ""
                return r.json() or []
            self.last_error = f"HTTP {r.status_code}"
            logger.debug("helius txns HTTP %s for %s…", r.status_code, wallet[:8])
        except Exception as e:  # pragma: no cover
            self.last_error = str(e)[:80]
            logger.debug("helius txns error: %s", e)
        return []

    # ------------------------------------------------------------ #
    def wallet_sold_token(self, wallet: str, mint: str,
                          since_ts: float) -> Dict[str, object]:
        """Did `wallet` SEND `mint` away (a sell) after `since_ts`?
        Returns {"sold": bool, "detail": str, "checked": bool}."""
        txs = self.wallet_transactions(wallet)
        if not txs and self.last_error:
            return {"sold": False, "detail": f"feed unavailable ({self.last_error})",
                    "checked": False}
        for tx in txs:
            ts = tx.get("timestamp") or 0
            if since_ts and ts and ts < since_ts:
                continue
            if (tx.get("type") or "") not in SELL_TYPES:
                continue
            if tx.get("transactionError"):
                continue   # failed tx = never happened
            for tt in tx.get("tokenTransfers") or []:
                if (tt.get("mint") or "").strip() != mint:
                    continue
                if tt.get("fromUserAccount") == wallet:
                    amt = tt.get("tokenAmount") or 0
                    return {"sold": True,
                            "detail": f"{tx.get('type')} {amt} @ ts {ts}",
                            "checked": True}
        return {"sold": False, "detail": "no outgoing transfer of mint",
                "checked": True}
