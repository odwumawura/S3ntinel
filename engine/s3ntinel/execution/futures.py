"""Futures paper simulator (Phase D1, vision §14) — PAPER ONLY.

A deterministic, operator-driven paper loop over venue snapshots
(execution/venues.py): open/mark/close perpetual positions with
leverage (1x default, 3x ceiling — USER_INTENT §4), taker fees,
funding accrual, and a liquidation-distance guardrail that
auto-liquidates on mark. No live order path exists in this module
and none is implied: live futures stay locked behind the evidence
gates + written owner approval (§14 preamble).

Model simplifications (labelled, deliberate — this is a paper
evidence engine, not a venue replica):
- TAKER_FEE_PCT and MAINTENANCE_MARGIN_PCT are flat assumptions
  (0.05% / 0.5%), not per-venue schedules.
- Funding accrues in whole FUNDING_INTERVAL_HOURS steps at the
  rate carried by the snapshot applied at mark/close time (the
  rate path between marks is not integrated).
- Liquidation price uses the isolated-margin approximation
  distance = 1/leverage - maintenance; settlement at that price.
- Scheduled unattended marking is NOT wired in D1 (the daemon tick
  stays majors-only and health-gated); POST /api/futures/paper/mark
  is the driver. Wiring lands with the D2 panels.

State (`outputs/futures_state.json`) mirrors the season/research
discipline: module RLock serializing API + worker writes,
normalize-on-load (corrupt rows dropped, never wedged), unique-tmp
atomic writes. Mutations are state-first; callers journal the
returned payloads only after a successful apply (C3 law).

Evidence rows are stamped `futures_paper` (hoisted top-level by
the journal, like `season`/`shadow_sleeve`) and excluded from
wallet/gate/Reflection aggregation — futures paper performance
never inflates spot-lane statistics.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any

from s3ntinel.config import settings

PAPER_MODEL = "futures-paper-v1"
DEFAULT_LEVERAGE = 1.0
MAX_LEVERAGE = 3.0            # owner §4: 1x default / 3x ceiling (paper)
TAKER_FEE_PCT = 0.05          # assumption (labelled) — per side, % of notional
MAINTENANCE_MARGIN_PCT = 0.5  # assumption (labelled)
MAX_MARGIN_USD = 1000.0       # paper guardrail (mirrors $1k sleeves)
MAX_OPEN_POSITIONS = 5
FUNDING_INTERVAL_HOURS = 8    # mirrors venues.FUNDING_INTERVAL_HOURS

_STATE_LOCK = threading.RLock()
_INTERVAL_SECONDS = FUNDING_INTERVAL_HOURS * 3600.0


def _state_path():
    return settings.output_dir / "futures_state.json"


def _num(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


# ------------------------------------------------------------------ #
# Sanitizers (fail-closed: garbage -> None -> caller refuses)
# ------------------------------------------------------------------ #

def sanitize_leverage(value: Any) -> float | None:
    """1x default when unset (value None -> DEFAULT handled by caller
    passing None explicitly); here: strict (0, MAX_LEVERAGE]."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    lev = _num(value)
    if lev is None or lev <= 0 or lev > MAX_LEVERAGE:
        return None
    return lev


def sanitize_margin(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    m = _num(value)
    if m is None or m <= 0 or m > MAX_MARGIN_USD:
        return None
    return m


def sanitize_side(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    s = value.strip().lower()
    return s if s in ("long", "short") else None


# ------------------------------------------------------------------ #
# Pure position math
# ------------------------------------------------------------------ #

def _sign(side: str) -> float:
    return 1.0 if side == "long" else -1.0


def liquidation_price(entry_price: float, side: str, leverage: float) -> float:
    """Isolated-margin approximation (labelled simplification):
    distance fraction = 1/leverage - maintenance rate."""
    dist = 1.0 / max(float(leverage), 1e-9) - MAINTENANCE_MARGIN_PCT / 100.0
    dist = max(0.001, min(0.999, dist))
    if side == "long":
        return entry_price * (1.0 - dist)
    return entry_price * (1.0 + dist)


def price_pnl(entry_price: float, exit_price: float, side: str,
              notional_usd: float) -> float:
    if entry_price <= 0:
        return 0.0
    out = _sign(side) * (exit_price - entry_price) / entry_price * notional_usd
    # Absurd marks (e.g. subnormal entry) can overflow to inf, which
    # would serialize as invalid JSON (`Infinity`) into the journal.
    return out if math.isfinite(out) else 0.0


def funding_payment(side: str, rate: float, notional_usd: float,
                    intervals: int) -> float:
    """Signed funding RECEIVED by the position over `intervals`
    funding steps at fractional `rate` per step. Positive rate:
    longs pay shorts (long receives negative), shorts receive."""
    if intervals <= 0:
        return 0.0
    out = -_sign(side) * rate * notional_usd * float(intervals)
    return out if math.isfinite(out) else 0.0


def intervals_elapsed(last_ts: float, now_ts: float) -> int:
    if not (math.isfinite(last_ts) and math.isfinite(now_ts)):
        return 0
    delta = now_ts - last_ts
    if delta < _INTERVAL_SECONDS:
        return 0
    return int(delta // _INTERVAL_SECONDS)


def crossed_liquidation(mark: float, side: str, liq_price: float) -> bool:
    return mark <= liq_price if side == "long" else mark >= liq_price


# ------------------------------------------------------------------ #
# State load/normalize/save (season/research discipline)
# ------------------------------------------------------------------ #

def _normalize_position(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    side = sanitize_side(raw.get("side"))
    entry = _num(raw.get("entry_price"))
    margin = _num(raw.get("margin_usd"))
    notional = _num(raw.get("notional_usd"))
    leverage = _num(raw.get("leverage"))
    inst = raw.get("instrument")
    pid = raw.get("id")
    if (side is None or entry is None or entry <= 0 or margin is None
            or margin <= 0 or notional is None or notional <= 0
            or leverage is None or leverage <= 0
            or not isinstance(inst, str) or not inst
            or not isinstance(pid, str) or not pid):
        return None
    status = str(raw.get("status") or "OPEN").upper()
    if status not in ("OPEN", "CLOSED", "LIQUIDATED"):
        # Corrupt status: a row carrying close artifacts stays
        # closed — resurrecting it as OPEN would allow a second
        # close and double-counted evidence.
        status = "CLOSED" if (raw.get("closed_at") is not None
                              or raw.get("net_pnl_usd") is not None) else "OPEN"
    opened_ts = _num(raw.get("opened_ts")) or 0.0
    return {
        "id": pid,
        "instrument": inst,
        "side": side,
        "leverage": leverage,
        "margin_usd": margin,
        "notional_usd": notional,
        "entry_price": entry,
        "entry_fee_usd": _num(raw.get("entry_fee_usd")) or 0.0,
        "funding_usd": _num(raw.get("funding_usd")) or 0.0,
        "opened_at": raw.get("opened_at"),
        "opened_ts": opened_ts,
        "last_accrual_ts": _num(raw.get("last_accrual_ts")) or opened_ts,
        "status": status,
        "close_price": _num(raw.get("close_price")),
        "exit_fee_usd": _num(raw.get("exit_fee_usd")),
        "price_pnl_usd": _num(raw.get("price_pnl_usd")),
        "net_pnl_usd": _num(raw.get("net_pnl_usd")),
        "close_reason": raw.get("close_reason"),
        "closed_at": raw.get("closed_at"),
        "venue": raw.get("venue"),
    }


def _normalize(state: Any) -> dict[str, Any]:
    if not isinstance(state, dict):
        return {"positions": [], "next_id": 1}
    positions = []
    for raw in state.get("positions") or []:
        pos = _normalize_position(raw)
        if pos is not None:
            positions.append(pos)
    next_id = state.get("next_id")
    if not isinstance(next_id, int) or isinstance(next_id, bool) or next_id < 1:
        next_id = 1
    # Never reuse an id still present in the ledger: a corrupt
    # next_id of len+1 collides with sparse ids (FUT-7 present,
    # len+1 = 2, ...) and close-by-id would find the wrong row.
    for pos in positions:
        suffix = str(pos["id"]).rsplit("-", 1)[-1]
        if suffix.isdigit():
            next_id = max(next_id, int(suffix) + 1)
    return {"positions": positions, "next_id": next_id}


def load_state() -> dict[str, Any]:
    path = _state_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return _normalize(None)
    return _normalize(raw)


def get_futures_state() -> dict[str, Any]:
    with _STATE_LOCK:
        return load_state()


def _save(state: dict[str, Any]) -> None:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Unique tmp per write: concurrent handler threads must never
    # share one temp path (season.py pattern).
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(path)


# ------------------------------------------------------------------ #
# Journal payloads (caller journals AFTER successful apply)
# ------------------------------------------------------------------ #

def _open_payload(pos: dict[str, Any]) -> dict[str, Any]:
    return {
        "futures_paper": True,
        "paper_model": PAPER_MODEL,
        "position_id": pos["id"],
        "instrument": pos["instrument"],
        "side": pos["side"],
        "leverage": pos["leverage"],
        "margin_usd": round(pos["margin_usd"], 4),
        "notional_usd": round(pos["notional_usd"], 4),
        "entry_price": pos["entry_price"],
        "entry_fee_usd": round(pos["entry_fee_usd"], 4),
        "liquidation_price": round(
            liquidation_price(pos["entry_price"], pos["side"], pos["leverage"]), 8),
        "venue": pos.get("venue"),
    }


def _close_payload(pos: dict[str, Any]) -> dict[str, Any]:
    fees = (pos.get("entry_fee_usd") or 0.0) + (pos.get("exit_fee_usd") or 0.0)
    return {
        "futures_paper": True,
        "paper_model": PAPER_MODEL,
        "position_id": pos["id"],
        "instrument": pos["instrument"],
        "side": pos["side"],
        "leverage": pos["leverage"],
        "margin_usd": round(pos["margin_usd"], 4),
        "notional_usd": round(pos["notional_usd"], 4),
        "entry_price": pos["entry_price"],
        "close_price": pos.get("close_price"),
        "price_pnl_usd": round(pos.get("price_pnl_usd") or 0.0, 4),
        "funding_usd": round(pos.get("funding_usd") or 0.0, 4),
        "fees_usd": round(fees, 4),
        "net_pnl_usd": round(pos.get("net_pnl_usd") or 0.0, 4),
        "reason": pos.get("close_reason"),
        "liquidation": pos.get("status") == "LIQUIDATED",
        "venue": pos.get("venue"),
    }


# ------------------------------------------------------------------ #
# Apply points (locked reload -> mutate -> save; raise on refusal)
# ------------------------------------------------------------------ #

def open_position(*, instrument: str, side: str, leverage: float,
                  margin_usd: float, price: float,
                  venue: str | None = None,
                  now_ts: float | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Open a paper position at `price` (snapshot mark). State-first:
    returns (position, journal_payload); caller journals after.
    Raises ValueError on any guard refusal (nothing persisted)."""
    now_ts = time.time() if now_ts is None else float(now_ts)
    if not isinstance(instrument, str) or not instrument.strip():
        raise ValueError("instrument required")
    side = sanitize_side(side)
    if side is None:
        raise ValueError("side must be long or short")
    lev_f = _num(leverage)
    if lev_f is None or sanitize_leverage(lev_f) is None:
        raise ValueError(f"leverage must be in (0, {MAX_LEVERAGE}]")
    margin_f = _num(margin_usd)
    if margin_f is None or sanitize_margin(margin_f) is None:
        raise ValueError(f"margin_usd must be in (0, {MAX_MARGIN_USD}]")
    price_f = _num(price)
    if price_f is None or price_f <= 0:
        raise ValueError("entry price unavailable")
    with _STATE_LOCK:
        state = load_state()
        opens = [p for p in state["positions"] if p["status"] == "OPEN"]
        if len(opens) >= MAX_OPEN_POSITIONS:
            raise ValueError(f"max open positions ({MAX_OPEN_POSITIONS}) reached")
        if any(p["instrument"] == instrument for p in opens):
            raise ValueError(f"{instrument} already has an open position")
        notional = margin_f * lev_f
        pos = {
            "id": f"FUT-{state['next_id']}",
            "instrument": instrument,
            "side": side,
            "leverage": lev_f,
            "margin_usd": margin_f,
            "notional_usd": notional,
            "entry_price": price_f,
            "entry_fee_usd": notional * TAKER_FEE_PCT / 100.0,
            "funding_usd": 0.0,
            "opened_at": _iso(now_ts),
            "opened_ts": now_ts,
            "last_accrual_ts": now_ts,
            "status": "OPEN",
            "close_price": None,
            "exit_fee_usd": None,
            "price_pnl_usd": None,
            "net_pnl_usd": None,
            "close_reason": None,
            "closed_at": None,
            "venue": venue,
        }
        state["positions"].append(pos)
        state["next_id"] += 1
        _save(state)
    return pos, _open_payload(pos)


def _accrue(pos: dict[str, Any], rate: float | None, now_ts: float) -> None:
    """Accrue whole funding intervals since last_accrual_ts at the
    snapshot rate (labelled simplification). Mutates pos in place."""
    if rate is None or not math.isfinite(rate):
        return
    n = intervals_elapsed(float(pos.get("last_accrual_ts") or 0.0), now_ts)
    if n <= 0:
        return
    pos["funding_usd"] = (pos.get("funding_usd") or 0.0) + funding_payment(
        pos["side"], rate, pos["notional_usd"], n)
    pos["last_accrual_ts"] = float(pos["last_accrual_ts"]) + n * _INTERVAL_SECONDS


def _finalize_close(pos: dict[str, Any], exit_price: float, reason: str,
                    now_ts: float) -> None:
    pos["close_price"] = exit_price
    pos["exit_fee_usd"] = pos["notional_usd"] * TAKER_FEE_PCT / 100.0
    pos["price_pnl_usd"] = price_pnl(pos["entry_price"], exit_price,
                                     pos["side"], pos["notional_usd"])
    fees = (pos.get("entry_fee_usd") or 0.0) + pos["exit_fee_usd"]
    pos["net_pnl_usd"] = pos["price_pnl_usd"] - fees + (pos.get("funding_usd") or 0.0)
    pos["close_reason"] = reason
    pos["closed_at"] = _iso(now_ts)
    pos["status"] = "LIQUIDATED" if reason == "liquidation" else "CLOSED"


def close_position(position_id: str, *, price: float, funding_rate: float | None,
                   venue: str | None = None,
                   now_ts: float | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Close an OPEN position at `price`. If the mark has crossed the
    liquidation price, settlement happens at liquidation instead
    (a close request can never dodge a liquidation the mark implies).
    Returns (position, journal_payload); raises ValueError if the
    position is unknown or not OPEN (nothing persisted)."""
    now_ts = time.time() if now_ts is None else float(now_ts)
    price_f = _num(price)
    if price_f is None or price_f <= 0:
        raise ValueError("close price unavailable")
    with _STATE_LOCK:
        state = load_state()
        pos = next((p for p in state["positions"] if p["id"] == position_id), None)
        if pos is None or pos["status"] != "OPEN":
            raise ValueError("position not open")
        _accrue(pos, funding_rate, now_ts)
        liq = liquidation_price(pos["entry_price"], pos["side"], pos["leverage"])
        if crossed_liquidation(price_f, pos["side"], liq):
            _finalize_close(pos, liq, "liquidation", now_ts)
        else:
            _finalize_close(pos, price_f, "manual_close", now_ts)
        if venue:
            pos["venue"] = venue
        _save(state)
    return pos, _close_payload(pos)


def mark_positions(snapshots: dict[str, dict[str, Any]],
                   now_ts: float | None = None) -> list[tuple[str, dict[str, Any]]]:
    """Accrue funding on every OPEN position from its instrument
    snapshot and liquidate any whose mark crossed its liquidation
    price. State-first: returns FUTURES_CLOSED payloads for the
    caller to journal. Instruments without a usable snapshot are
    left untouched (unknown is not zero)."""
    now_ts = time.time() if now_ts is None else float(now_ts)
    events: list[tuple[str, dict[str, Any]]] = []
    with _STATE_LOCK:
        state = load_state()
        changed = False
        for pos in state["positions"]:
            if pos["status"] != "OPEN":
                continue
            snap = snapshots.get(pos["instrument"]) or {}
            mark = _num(snap.get("price_usd"))
            if mark is None or mark <= 0:
                continue
            before = (pos.get("funding_usd"), pos.get("last_accrual_ts"))
            _accrue(pos, _num(snap.get("funding_rate")), now_ts)
            if (pos.get("funding_usd"), pos.get("last_accrual_ts")) != before:
                changed = True
            liq = liquidation_price(pos["entry_price"], pos["side"], pos["leverage"])
            if crossed_liquidation(mark, pos["side"], liq):
                _finalize_close(pos, liq, "liquidation", now_ts)
                events.append(("FUTURES_CLOSED", _close_payload(pos)))
                changed = True
        if changed:
            _save(state)
    return events


# ------------------------------------------------------------------ #
# Views + evidence (computed on read; never mutate)
# ------------------------------------------------------------------ #

def position_view(pos: dict[str, Any], snapshot: dict[str, Any] | None,
                  now_ts: float | None = None) -> dict[str, Any]:
    view = dict(pos)
    if pos["status"] != "OPEN":
        return view
    now_ts = time.time() if now_ts is None else float(now_ts)
    snap = snapshot or {}
    mark = _num(snap.get("price_usd"))
    liq = liquidation_price(pos["entry_price"], pos["side"], pos["leverage"])
    view["liquidation_price"] = round(liq, 8)
    if mark is not None and mark > 0:
        est_funding = pos.get("funding_usd") or 0.0
        rate = _num(snap.get("funding_rate"))
        if rate is not None:
            est_funding += funding_payment(
                pos["side"], rate, pos["notional_usd"],
                intervals_elapsed(float(pos.get("last_accrual_ts") or 0.0), now_ts))
        pnl = price_pnl(pos["entry_price"], mark, pos["side"], pos["notional_usd"])
        exit_fee_est = pos["notional_usd"] * TAKER_FEE_PCT / 100.0
        fees = (pos.get("entry_fee_usd") or 0.0) + exit_fee_est
        view.update({
            "mark_price": mark,
            "unrealized_pnl_usd": round(pnl, 4),
            "est_funding_usd": round(est_funding, 4),
            "est_net_pnl_usd": round(pnl - fees + est_funding, 4),
            "liq_distance_pct": round(
                abs(mark - liq) / mark * 100.0, 2) if mark > 0 else None,
            # Crossed but not yet marked/liquidated (view is
            # read-only): surface it instead of a benign-looking
            # distance. The next mark settles it at liquidation.
            "liquidation_crossed": crossed_liquidation(mark, pos["side"], liq),
        })
    return view


def futures_view(state: dict[str, Any], snapshots: dict[str, dict[str, Any]],
                 now_ts: float | None = None) -> dict[str, Any]:
    opens = [position_view(p, snapshots.get(p["instrument"]), now_ts)
             for p in state["positions"] if p["status"] == "OPEN"]
    margins = sum(p["margin_usd"] for p in state["positions"] if p["status"] == "OPEN")
    return {
        "paper_model": PAPER_MODEL,
        "guardrails": {
            "default_leverage": DEFAULT_LEVERAGE,
            "max_leverage": MAX_LEVERAGE,
            "max_margin_usd": MAX_MARGIN_USD,
            "max_open_positions": MAX_OPEN_POSITIONS,
            "taker_fee_pct_assumed": TAKER_FEE_PCT,
            "maintenance_margin_pct_assumed": MAINTENANCE_MARGIN_PCT,
            "funding_interval_hours": FUNDING_INTERVAL_HOURS,
        },
        "open_positions": opens,
        "open_margin_usd": round(margins, 4),
        "open_count": len(opens),
    }


def futures_evidence(entries: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Funding-costed evidence over FUTURES_CLOSED journal rows
    (expectancy-first, like the wallet summary; win rate reported
    but never headlined)."""
    nets: list[float] = []
    price_pnls: list[float] = []
    fees_total = 0.0
    funding_total = 0.0
    liquidations = 0
    by_inst: dict[str, dict[str, Any]] = {}
    for e in entries or []:
        if not isinstance(e, dict) or e.get("event") != "FUTURES_CLOSED":
            continue
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        if not (e.get("futures_paper") or data.get("futures_paper")):
            continue
        net = _num(data.get("net_pnl_usd"))
        if net is None:
            continue
        nets.append(net)
        pp = _num(data.get("price_pnl_usd")) or 0.0
        price_pnls.append(pp)
        fees_total += _num(data.get("fees_usd")) or 0.0
        funding_total += _num(data.get("funding_usd")) or 0.0
        is_liq = bool(data.get("liquidation")) or data.get("reason") == "liquidation"
        liquidations += 1 if is_liq else 0
        inst = str(data.get("instrument") or "UNKNOWN")
        agg = by_inst.setdefault(inst, {"closed": 0, "net_pnl_usd": 0.0})
        agg["closed"] += 1
        agg["net_pnl_usd"] = round(agg["net_pnl_usd"] + net, 4)
    total = len(nets)
    wins = sum(1 for n in nets if n > 0)
    return {
        "closed_trades": total,
        "winning_trades": wins,
        "win_rate_pct": round(wins / total * 100.0, 1) if total else 0.0,
        "expectancy_usd": round(sum(nets) / total, 4) if total else 0.0,
        "total_net_pnl_usd": round(sum(nets), 4),
        "total_price_pnl_usd": round(sum(price_pnls), 4),
        "total_fees_usd": round(fees_total, 4),
        "total_funding_usd": round(funding_total, 4),
        "liquidations": liquidations,
        "by_instrument": by_inst,
    }
