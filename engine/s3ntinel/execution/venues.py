"""Futures venue abstraction (Phase D1, vision §14).

One normalized snapshot per instrument — perp price, funding rate,
open interest, spot price, and perp−spot basis — sourced from OKX
(primary) with Bitget per-field failover ("OKX adapter (Bitget
second)", §14-D1). Platform-agnostic by design (USER_INTENT §4):
the paper simulator in futures.py consumes snapshots only, never
venue payloads.

Shape provenance (honest labelling):
- OKX funding (`/api/v5/public/funding-rate`) is production-proven —
  core/collectors.py already reads `fundingRate`/`nextFundingTime`
  live for the evidence panels.
- OKX ticker (`/api/v5/market/ticker`) and open interest
  (`/api/v5/rubik/stat/contracts/open-interest`) are standard v5
  shapes used defensively (any miss degrades that field to None).
- Bitget v2 mix shapes (`lastPr`, `fundingRate`, open interest)
  are NOT yet live-verified from this sandbox (exchange egress is
  blocked here); every Bitget field fails soft to None on any
  shape mismatch, and per-field `sources` labels say exactly where
  each number came from. Live re-verification rides the Render
  feed probe, not unit tests.

Transport is a single `_fetch_json` seam (patched in tests);
parsers are pure. Nothing here raises to callers: a field that
cannot be fetched/parsed is None with an error label — unknown is
never dressed up as a number.
"""
from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

FUNDING_INTERVAL_HOURS = 8  # labelled assumption: standard perp cadence
# Sanity bound on accepted funding rates (fraction per interval):
# 5%/8h ~ 5475% APR is already beyond any plausible market; a rate
# outside this implies a malformed payload or %-vs-fraction unit
# confusion, so the field degrades to unavailable (failover) rather
# than poisoning the simulator's accrual math.
FUNDING_RATE_SANITY_MAX = 0.05

INSTRUMENTS: dict[str, dict[str, str]] = {
    "BTC": {"okx_perp": "BTC-USDT-SWAP", "okx_spot": "BTC-USDT",
            "bitget": "BTCUSDT"},
    "ETH": {"okx_perp": "ETH-USDT-SWAP", "okx_spot": "ETH-USDT",
            "bitget": "ETHUSDT"},
}


def _f(value: Any) -> float | None:
    """Finite-float coercion for payload numbers; bool/NaN/inf → None."""
    if isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _fetch_json(url: str, timeout: float = 4) -> Any:
    """Transport seam. Raises on failure — venue methods catch."""
    req = urllib.request.Request(
        url, headers={"Accept": "application/json",
                      "User-Agent": "s3ntinel-futures/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize_instrument(raw: Any) -> str | None:
    """Canonical base ('BTC'/'ETH') from common spellings, or None.
    Inverse perps (BTC-USD-SWAP) are deliberately NOT accepted —
    linear USDT-margin only in D1."""
    if not isinstance(raw, str):
        return None
    s = raw.strip().upper()
    for base in INSTRUMENTS:
        if s in (base, f"{base}USDT", f"{base}-USDT", f"{base}-USDT-SWAP"):
            return base
    return None


def _iso_from_ms(ms: Any) -> str | None:
    v = _f(ms)
    if v is None or v <= 0:
        return None
    try:
        return datetime.fromtimestamp(v / 1000.0, tz=timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


# ------------------------------------------------------------------ #
# Pure payload parsers (never raise; unparseable -> None)
# ------------------------------------------------------------------ #

def _first(payload: Any) -> dict | None:
    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, list) and data and isinstance(data[0], dict):
            return data[0]
        if isinstance(data, dict):
            return data
    return None


def parse_okx_last(payload: Any) -> float | None:
    row = _first(payload)
    return _f(row.get("last")) if row else None


def parse_okx_funding(payload: Any) -> tuple[float | None, str | None]:
    """(fundingRate fraction, next_funding_at ISO). Production shape
    (collectors.py): data[0].fundingRate / .nextFundingTime (ms)."""
    row = _first(payload)
    if not row:
        return None, None
    return _f(row.get("fundingRate")), _iso_from_ms(row.get("nextFundingTime"))


def parse_okx_open_interest(payload: Any) -> float | None:
    row = _first(payload)
    return _f(row.get("oiUsd")) if row else None


def parse_bitget_last(payload: Any) -> float | None:
    row = _first(payload)
    return _f(row.get("lastPr")) if row else None


def parse_bitget_funding(payload: Any) -> float | None:
    row = _first(payload)
    return _f(row.get("fundingRate")) if row else None


def parse_bitget_open_interest(payload: Any) -> float | None:
    """Defensive over the plausible v2 shapes; None on any mismatch
    (this field is explicitly shape-unverified until the feed probe
    confirms it live)."""
    data = payload.get("data") if isinstance(payload, dict) else None
    candidates: list[dict] = []
    if isinstance(data, list):
        candidates = [r for r in data if isinstance(r, dict)]
    elif isinstance(data, dict):
        lst = data.get("openInterestList")
        if isinstance(lst, list):
            candidates = [r for r in lst if isinstance(r, dict)]
        else:
            candidates = [data]
    for row in candidates:
        for key in ("openInterestUsd", "open_interest_usd"):
            v = _f(row.get(key))
            if v is not None:
                return v
    return None


# ------------------------------------------------------------------ #
# Venues
# ------------------------------------------------------------------ #

class _VenueBase:
    name = "base"

    def _get(self, url: str) -> Any:
        try:
            return _fetch_json(url)
        except Exception:
            return None

    # Each returns (value, error_label|None); never raises.
    def price(self, base: str):  # pragma: no cover - overridden
        return None, "not_implemented"

    def funding(self, base: str):
        return (None, None), "not_implemented"

    def open_interest(self, base: str):
        return None, "not_implemented"

    def spot_price(self, base: str):
        return None, "not_implemented"


class OkxVenue(_VenueBase):
    name = "okx"

    def price(self, base):
        inst = INSTRUMENTS[base]["okx_perp"]
        url = ("https://www.okx.com/api/v5/market/ticker?instId="
               + urllib.parse.quote(inst, safe=""))
        v = parse_okx_last(self._get(url))
        return v, (None if v is not None else "unavailable")

    def funding(self, base):
        inst = INSTRUMENTS[base]["okx_perp"]
        url = ("https://www.okx.com/api/v5/public/funding-rate?instId="
               + urllib.parse.quote(inst, safe=""))
        rate, nxt = parse_okx_funding(self._get(url))
        return (rate, nxt), (None if rate is not None else "unavailable")

    def open_interest(self, base):
        inst = INSTRUMENTS[base]["okx_perp"]
        url = ("https://www.okx.com/api/v5/rubik/stat/contracts/open-interest"
               "?instId=" + urllib.parse.quote(inst, safe=""))
        v = parse_okx_open_interest(self._get(url))
        return v, (None if v is not None else "unavailable")

    def spot_price(self, base):
        inst = INSTRUMENTS[base]["okx_spot"]
        url = ("https://www.okx.com/api/v5/market/ticker?instId="
               + urllib.parse.quote(inst, safe=""))
        v = parse_okx_last(self._get(url))
        return v, (None if v is not None else "unavailable")


class BitgetVenue(_VenueBase):
    name = "bitget"

    def _mix(self, base, path, extra=""):
        sym = INSTRUMENTS[base]["bitget"]
        url = (f"https://api.bitget.com/api/v2/mix/market/{path}"
               f"?symbol={urllib.parse.quote(sym, safe='')}"
               f"&productType=USDT-FUTURES{extra}")
        return self._get(url)

    def price(self, base):
        v = parse_bitget_last(self._mix(base, "ticker"))
        return v, (None if v is not None else "unavailable")

    def funding(self, base):
        rate = parse_bitget_funding(self._mix(base, "funding-rate"))
        return (rate, None), (None if rate is not None else "unavailable")

    def open_interest(self, base):
        v = parse_bitget_open_interest(self._mix(base, "open-interest"))
        return v, (None if v is not None else "unavailable")

    def spot_price(self, base):
        sym = INSTRUMENTS[base]["bitget"]
        url = ("https://api.bitget.com/api/v2/spot/market/tickers?symbol="
               + urllib.parse.quote(sym, safe=""))
        v = parse_bitget_last(self._get(url))
        return v, (None if v is not None else "unavailable")


_VENUES = {"okx": OkxVenue, "bitget": BitgetVenue}


def get_snapshot(raw_instrument: Any,
                 venue_names: tuple[str, ...] = ("okx", "bitget")) -> dict[str, Any]:
    """Normalized per-field failover snapshot. Primary venue fills
    first; later venues fill only fields still missing. `sources`
    records the origin of every field (None when unavailable).
    Never raises."""
    base = normalize_instrument(raw_instrument)
    snap: dict[str, Any] = {
        "instrument": base,
        "available": False,
        "price_usd": None,
        "funding_rate": None,
        "funding_interval_hours": FUNDING_INTERVAL_HOURS,
        "next_funding_at": None,
        "open_interest_usd": None,
        "spot_price_usd": None,
        "basis_bps": None,
        "sources": {"price": None, "funding": None,
                    "open_interest": None, "spot": None},
        "errors": [],
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    if base is None:
        snap["errors"].append("unknown_instrument")
        return snap

    def _fill(field, source_key, call):
        if snap[field] is not None:
            return
        try:
            value, err = call()
        except Exception:
            value, err = None, "error"
        if field in ("price_usd", "spot_price_usd") and value is not None \
                and not value > 0:
            # A zero/negative mark is a malformed payload, not data:
            # degrade to unavailable so failover can fill the field.
            value, err = None, "implausible"
        if value is not None:
            snap[field] = value
            snap["sources"][source_key] = venue.name
        elif err:
            snap["errors"].append(f"{venue.name}:{source_key}:{err}")

    for vname in venue_names:
        cls = _VENUES.get(vname)
        if cls is None:
            continue
        venue = cls()
        _fill("price_usd", "price", lambda v=venue: v.price(base))
        if snap["funding_rate"] is None:
            try:
                (rate, nxt), err = venue.funding(base)
            except Exception:
                rate, nxt, err = None, None, "error"
            if rate is not None and abs(rate) > FUNDING_RATE_SANITY_MAX:
                rate, nxt, err = None, None, "implausible"
            if rate is not None:
                snap["funding_rate"] = rate
                snap["next_funding_at"] = nxt
                snap["sources"]["funding"] = venue.name
            elif err:
                snap["errors"].append(f"{venue.name}:funding:{err}")
        _fill("open_interest_usd", "open_interest",
              lambda v=venue: v.open_interest(base))
        _fill("spot_price_usd", "spot", lambda v=venue: v.spot_price(base))
        if all(snap[k] is not None for k in
               ("price_usd", "funding_rate", "open_interest_usd", "spot_price_usd")):
            break

    price, spot = snap["price_usd"], snap["spot_price_usd"]
    if price is not None and spot is not None and spot > 0:
        snap["basis_bps"] = round((price - spot) / spot * 10000.0, 2)
    snap["available"] = snap["price_usd"] is not None
    return snap
