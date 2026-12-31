"""Dev-sell watch (Phase C4, vision §13.4) — mechanism absorbed
from Mem3rade's safety/helius.py (shadow donor; its code is
untouched, this is a fresh S3ntinel implementation):

Given a watch wallet chosen at ENTRY (token creator, flagged
insider, or largest holder — stored on the position), detect
whether that wallet SOLD the token after entry via the Helius
Enhanced Transactions API. That is the classic "dev dumps →
bail" emergency signal, which previously had no data source.

**Advisory-only in C4** (vision §13.4): a detection fires a
Telegram + journal advisory on the open paper position. It never
auto-exits — enforcement is decided after a shadow observation
period over the accumulated DEV_SELL_ADVISORY evidence.

Key-gated and fail-closed: without `HELIUS_API_KEY` the watch is
inert (nothing fetched, nothing fabricated); transport failures
degrade to "unknown", and unknown NEVER fires an advisory.
Detection itself (`detect_dev_sells`) is a pure function over
already-fetched transactions, unit-tested offline.
"""
from __future__ import annotations

import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

SELL_TYPES = {"SWAP", "TRANSFER"}
HELIUS_TX_URL = "https://api.helius.xyz/v0/addresses/{wallet}/transactions"
ADVISORY_EVENT = "DEV_SELL_ADVISORY"


def helius_api_key() -> str:
    return (os.getenv("HELIUS_API_KEY") or "").strip()


def helius_enabled() -> bool:
    return bool(helius_api_key())


def fetch_wallet_transactions(wallet: str, *, api_key: str | None = None,
                              limit: int = 25,
                              timeout: float = 8) -> tuple[list[dict], str]:
    """(transactions, error) from the Helius Enhanced API.

    Never raises. error == "" on success; "helius_not_configured"
    when no key is set (feature inert by design); otherwise the
    HTTP status or exception type — callers treat any error as
    "unknown", never as "sold" or "not sold"."""
    key = helius_api_key() if api_key is None else (api_key or "").strip()
    if not key:
        return [], "helius_not_configured"
    if not isinstance(wallet, str) or not wallet.strip():
        return [], "no_wallet"
    try:
        lim = int(limit)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        lim = 25
    lim = max(1, min(100, lim))
    url = HELIUS_TX_URL.format(wallet=urllib.parse.quote(wallet.strip(), safe="")) \
        + "?" + urllib.parse.urlencode({"api-key": key, "limit": lim})
    try:
        req = urllib.request.Request(
            url, headers={"Accept": "application/json",
                          "User-Agent": "s3ntinel-sniper/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return [], f"HTTP {e.code}"
    except Exception as e:
        return [], type(e).__name__
    return (data if isinstance(data, list) else []), ""


def sell_key(sell: dict[str, Any]) -> str:
    """Stable dedupe key for one detected sell: the tx signature,
    or a composite when the payload carried none."""
    sig = str(sell.get("signature") or "")
    if sig:
        return sig
    return f"{sell.get('timestamp')}:{sell.get('type')}:{sell.get('amount')}"


def detect_dev_sells(transactions: Any, wallet: str, mint: str,
                     since_ts: float | None) -> list[dict[str, Any]]:
    """Pure detection over parsed Helius transactions.

    A dev sell = an outgoing transfer of `mint` FROM `wallet` in a
    SWAP (dex sell) or TRANSFER at/after `since_ts`; failed
    transactions never happened and are excluded. Incoming
    transfers (buys/receipts) never trigger. Returns every match
    as {signature, timestamp, type, amount} — the caller dedupes
    by sell_key. Unparseable rows are skipped (fail-closed)."""
    wallet = str(wallet or "").strip()
    mint = str(mint or "").strip()
    out: list[dict[str, Any]] = []
    if not wallet or not mint:
        return out
    try:
        since = float(since_ts or 0.0)
    except (TypeError, ValueError):
        since = 0.0
    if not math.isfinite(since) or since < 0:
        since = 0.0
    for tx in transactions or []:
        if not isinstance(tx, dict):
            continue
        if (tx.get("type") or "") not in SELL_TYPES:
            continue
        if tx.get("transactionError"):
            continue
        try:
            ts = float(tx.get("timestamp"))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(ts):
            continue
        if since and ts < since:
            continue
        for tt in tx.get("tokenTransfers") or []:
            if not isinstance(tt, dict):
                continue
            if str(tt.get("mint") or "").strip() != mint:
                continue
            if tt.get("fromUserAccount") != wallet:
                continue
            amt = tt.get("tokenAmount")
            if isinstance(amt, bool):
                amt_f = None
            else:
                try:
                    amt_f = float(amt) if amt is not None else None
                except (TypeError, ValueError):
                    amt_f = None
            if amt_f is not None and not math.isfinite(amt_f):
                amt_f = None
            out.append({
                "signature": str(tx.get("signature") or ""),
                "timestamp": ts,
                "type": str(tx.get("type")),
                "amount": amt_f,
            })
    return out


def advisory_stats(entries: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Observation-period tally over DEV_SELL_ADVISORY rows — the
    evidence base for the later enforcement decision (§13.4)."""
    advisories = 0
    tokens: set[str] = set()
    first_ts: str | None = None
    last_ts: str | None = None
    for e in entries or []:
        if not isinstance(e, dict) or e.get("event") != ADVISORY_EVENT:
            continue
        advisories += 1
        data = e.get("data")
        addr = str(data.get("address") or "") if isinstance(data, dict) else ""
        if addr:
            tokens.add(addr)
        ts = e.get("timestamp")
        if isinstance(ts, str):
            first_ts = first_ts or ts
            last_ts = ts
    return {
        "advisories": advisories,
        "tokens_affected": len(tokens),
        "first_at": first_ts,
        "last_at": last_ts,
    }
