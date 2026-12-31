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
    """Finite-float coercion for payload numbers; bool/NaN/inf → None.
    Huge ints (10**400) raise OverflowError in float() -- also None."""
    if isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError, OverflowError):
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


def parse_bitget_v3_open_interest(payload: Any) -> float | None:
    """Bitget v3 open interest in BASE coin (E2). Shape live-verified
    2026-12-31 via probe: GET /api/v3/market/open-interest?
    category=USDT-FUTURES&symbol=BTCUSDT ->
    {"data": {"list": [{"symbol": ..., "openInterest": "<base>"}],
              "ts": ...}}. USD conversion is the caller's job."""
    data = payload.get("data") if isinstance(payload, dict) else None
    rows = data.get("list") if isinstance(data, dict) else None
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict):
                v = _f(row.get("openInterest"))
                if v is not None and v > 0:
                    return v
    return None


def parse_okx_ctval(payload: Any, inst_id: str) -> float | None:
    """OKX instrument contract size (base coin per contract, linear).
    Defensive: data[0].ctVal for the matching instId only."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(data, list):
        for row in data:
            if isinstance(row, dict) and row.get("instId") == inst_id:
                v = _f(row.get("ctVal"))
                return v if (v is not None and v > 0) else None
    return None


def parse_bitget_v3_liquidations(payload: Any) -> tuple[list[dict], bool]:
    """Bitget v3 liquidations (E2). Shape live-verified 2026-12-31:
    GET /api/v3/market/liquidations?category=USDT-FUTURES&symbol=...
    -> data.list[{symbol, side, price, amount, ts}]; amount is base
    coin, ts is ms. Side semantics per Bitget docs: buy = LONG
    position liquidation, sell = SHORT position liquidation (position
    direction -- the opposite convention to OKX's forced-order side).
    Returns (rows, shape_ok); bad rows are skipped, never invented."""
    data = payload.get("data") if isinstance(payload, dict) else None
    rows_raw = data.get("list") if isinstance(data, dict) else None
    if not isinstance(rows_raw, list):
        return [], False
    rows: list[dict] = []
    for row in rows_raw:
        if not isinstance(row, dict):
            continue
        side = row.get("side")
        amount = _f(row.get("amount"))
        price = _f(row.get("price"))
        ts = _f(row.get("ts"))
        if side not in ("buy", "sell") or amount is None or price is None \
                or ts is None or amount <= 0 or price <= 0 or ts <= 0:
            continue
        notional = amount * price
        if not math.isfinite(notional) or notional <= 0:
            continue  # overflowed product is not a liquidation size
        rows.append({
            "position": "long" if side == "buy" else "short",
            "amount_base": amount,
            "price_usd": price,
            "notional_usd": round(notional, 2),
            "ts_ms": int(ts),
        })
    return rows, True


def parse_okx_liquidations(payload: Any, ctval: float | None) -> tuple[list[dict], bool]:
    """OKX liquidation orders (E2, shape UNVERIFIED live -- OKX blocks
    this sandbox's probe; the Render feed probe is the arbiter).
    Expected: data[{details: [{side, sz, px, ts}]}] where side is the
    FORCED closing order (sell => a long was liquidated) and sz is in
    contracts (base = sz * ctVal, linear). Missing ctVal/price means
    the row cannot be priced honestly and is skipped."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list):
        return [], False
    # Shape guard: a non-empty payload with NO details list anywhere
    # is a shape change, not "zero liquidations" -- fail closed so
    # aggregates never present invented zeros as a quiet market.
    if data and not any(isinstance(e, dict) and isinstance(e.get("details"), list)
                        for e in data):
        return [], False
    rows: list[dict] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        details = entry.get("details")
        if not isinstance(details, list):
            continue
        for det in details:
            if not isinstance(det, dict):
                continue
            side = det.get("side")
            sz = _f(det.get("sz"))
            price = _f(det.get("px") or det.get("avgPx") or det.get("price"))
            ts = _f(det.get("ts") or entry.get("ts"))
            if side not in ("buy", "sell") or sz is None or price is None \
                    or ts is None or sz <= 0 or price <= 0 or ts <= 0 \
                    or ctval is None or ctval <= 0:
                continue
            amount = sz * ctval
            notional = amount * price
            if not math.isfinite(notional) or notional <= 0:
                continue
            rows.append({
                "position": "long" if side == "sell" else "short",
                "amount_base": amount,
                "price_usd": price,
                "notional_usd": round(notional, 2),
                "ts_ms": int(ts),
            })
    return rows, True


def _liq_limit(limit: Any) -> int:
    """Sanitized page size for liquidation endpoints (never raises)."""
    try:
        n = int(limit)
    except (TypeError, ValueError, OverflowError):
        return 100
    return max(1, min(500, n))


def aggregate_liquidations(rows: list[dict], window_hours: float = 24) -> dict:
    """Sum liquidation notionals per position side over a window
    anchored at the NEWEST sampled row (sample-anchored, labelled --
    wall-clock anchoring would silently shrink the window when the
    newest event is old). Zero rows -> honest zeros with count 0."""
    out = {"long_usd": 0.0, "short_usd": 0.0, "total_usd": 0.0,
           "count": 0, "long_count": 0, "short_count": 0,
           "largest_usd": 0.0, "window_hours": window_hours,
           "covered_hours": 0.0}
    clean = [r for r in rows if isinstance(r, dict)
             and _f(r.get("ts_ms")) is not None and _f(r.get("notional_usd")) is not None]
    if not clean:
        return out
    newest = max(int(r["ts_ms"]) for r in clean)
    floor = newest - int(window_hours * 3600 * 1000)
    kept = [r for r in clean if int(r["ts_ms"]) >= floor]
    for r in kept:
        notional = float(r["notional_usd"])
        out["total_usd"] += notional
        out["largest_usd"] = max(out["largest_usd"], notional)
        out["count"] += 1
        if r.get("position") == "long":
            out["long_usd"] += notional
            out["long_count"] += 1
        elif r.get("position") == "short":
            out["short_usd"] += notional
            out["short_count"] += 1
    oldest = min(int(r["ts_ms"]) for r in kept)
    out["covered_hours"] = round((newest - oldest) / 3600_000.0, 2)
    for k in ("long_usd", "short_usd", "total_usd", "largest_usd"):
        out[k] = round(out[k], 2)
    return out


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

    def liquidations(self, base, limit=100):
        """(rows, shape_ok, err). Shape unverified live (see parser)."""
        inst = INSTRUMENTS[base]["okx_perp"]
        spec_url = ("https://www.okx.com/api/v5/public/instruments"
                    "?instType=SWAP&instId=" + urllib.parse.quote(inst, safe=""))
        ctval = parse_okx_ctval(self._get(spec_url), inst)
        url = ("https://www.okx.com/api/v5/public/liquidation-orders"
               "?instType=SWAP&instId=" + urllib.parse.quote(inst, safe="")
               + f"&limit={_liq_limit(limit)}")
        rows, ok = parse_okx_liquidations(self._get(url), ctval)
        return rows, ok, (None if ok else "unavailable")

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
        # E2: Bitget v3 open-interest is live-verified (base coin);
        # convert at this venue's own last price. Fall back to the
        # defensive v2 USD parser only if v3 cannot be priced.
        sym = INSTRUMENTS[base]["bitget"]
        url = ("https://api.bitget.com/api/v3/market/open-interest"
               "?category=USDT-FUTURES&symbol=" + urllib.parse.quote(sym, safe=""))
        base_oi = parse_bitget_v3_open_interest(self._get(url))
        if base_oi is not None:
            px, _err = self.price(base)
            if px is not None and px > 0:
                return round(base_oi * px, 2), None
        v = parse_bitget_open_interest(self._mix(base, "open-interest"))
        return v, (None if v is not None else "unavailable")

    def liquidations(self, base, limit=100):
        """(rows, shape_ok, err). Bitget v3, live-verified shape."""
        sym = INSTRUMENTS[base]["bitget"]
        url = ("https://api.bitget.com/api/v3/market/liquidations"
               "?category=USDT-FUTURES&symbol=" + urllib.parse.quote(sym, safe="")
               + f"&limit={_liq_limit(limit)}")
        rows, ok = parse_bitget_v3_liquidations(self._get(url))
        return rows, ok, (None if ok else "unavailable")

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
