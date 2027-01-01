"""Fused-brain calibration scorecard (§12 backlog #6).

The fused brain logs a confidence with every BRAIN_REVIEW row
(daemon + paper + api paths), but until now nothing ever graded
those confidences against outcomes — "confidence: unvalidated
range" was a standing S0 known-gap. This module pairs each
symbol-carrying APPROVE review FIFO with the first later
POSITION_CLOSED on the same symbol (each close consumed once —
the same documented approximation as the S1 shadow evaluation),
excludes season/shadow/futures-stamped closes and non-finite or
non-numeric PnL (strict, journal-stats discipline), and buckets
realised win-rate / expectancy by stated confidence.

Honest limits, stated in the payload note:
- Only APPROVE rows pair (a VETO blocks the trade, so its
  counterfactual outcome is unobservable here — the shadow
  Reviewer evaluation is the veto-side instrument).
- Paper-engine BRAIN_REVIEW rows carry no symbol (pre-existing
  row shape) and are counted as symbol_less, never paired.
- Buckets score only once >= MIN_PAIRED_FOR_SIGNAL outcomes
  exist; below that the signal is insufficient_evidence.
"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Any

MIN_PAIRED_FOR_SIGNAL = 30

_BUCKET_EDGES = ((0.0, 0.5), (0.5, 0.6), (0.6, 0.7),
                 (0.7, 0.8), (0.8, 0.9), (0.9, 1.0))


def _parse_ts(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        f = float(value)
        return f if math.isfinite(f) else None
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(
            value.strip().replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _strict_num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    return f if math.isfinite(f) else None


def _bucket_label(lo: float, hi: float) -> str:
    return f"{lo:.2f}-{hi:.2f}"


def build_calibration(entries: Any) -> dict[str, Any]:
    """Confidence-vs-outcome scorecard over BRAIN_REVIEW rows."""
    result: dict[str, Any] = {
        "reviews_total": 0,
        "approves_total": 0,
        "vetoes_total": 0,
        "symbol_less": 0,
        "invalid_confidence": 0,
        "paired": 0,
        "win_rate_pct": None,
        "mean_confidence": None,
        "calibration_gap_pp": None,
        "expectancy_usd": None,
        "expectancy_r": None,
        "buckets": [
            {"range": _bucket_label(lo, hi), "n": 0,
             "avg_confidence": None, "win_rate_pct": None,
             "expectancy_usd": None, "expectancy_r": None}
            for lo, hi in _BUCKET_EDGES
        ],
        "min_paired_for_signal": MIN_PAIRED_FOR_SIGNAL,
        "signal": "insufficient_evidence",
        "note": (
            "APPROVE reviews paired FIFO with the first later close on "
            "the same symbol (each close consumed once). VETO outcomes "
            "are unobservable (no trade taken) — see the S1 shadow "
            "evaluation for the veto side. Paper-engine reviews carry "
            "no symbol and never pair."
        ),
    }
    if not isinstance(entries, (list, tuple)):
        return result

    pending: dict[str, list[tuple[float, float]]] = {}  # symbol -> [(ts, confidence)]
    paired: list[tuple[float, float, float | None]] = []  # (conf, pnl_usd, pnl_r)

    for e in entries:
        if not isinstance(e, dict):
            continue
        event = e.get("event")
        d = e.get("data")
        if not isinstance(d, dict):
            continue
        if event == "BRAIN_REVIEW":
            result["reviews_total"] += 1
            decision = str(d.get("decision") or "").upper()
            if decision == "VETO":
                result["vetoes_total"] += 1
                continue
            if decision != "APPROVE":
                continue
            result["approves_total"] += 1
            symbol = d.get("symbol")
            if not symbol:
                result["symbol_less"] += 1
                continue
            conf = _strict_num(d.get("confidence"))
            if conf is None or not (0.0 <= conf <= 1.0):
                result["invalid_confidence"] += 1
                continue
            ts = _parse_ts(e.get("timestamp"))
            if ts is None:
                continue
            pending.setdefault(str(symbol), []).append((ts, conf))
        elif event == "POSITION_CLOSED":
            if e.get("season") or e.get("shadow_sleeve") or e.get("futures_paper"):
                continue
            pnl = _strict_num(d.get("pnl_usd"))
            ts = _parse_ts(e.get("timestamp"))
            symbol = d.get("symbol")
            if pnl is None or ts is None or not symbol:
                continue
            queue = pending.get(str(symbol))
            if not queue:
                continue
            # FIFO: pair with the oldest pending review for this symbol.
            _review_ts, conf = queue.pop(0)
            paired.append((conf, pnl, _strict_num(d.get("pnl_r"))))

    result["paired"] = len(paired)
    if not paired:
        return result

    wins = sum(1 for _c, pnl, _r in paired if pnl > 0)
    win_rate = 100.0 * wins / len(paired)
    mean_conf = sum(c for c, _p, _r in paired) / len(paired)
    result["win_rate_pct"] = round(win_rate, 1)
    result["mean_confidence"] = round(mean_conf, 3)
    result["calibration_gap_pp"] = round(abs(mean_conf * 100.0 - win_rate), 1)
    result["expectancy_usd"] = round(
        sum(p for _c, p, _r in paired) / len(paired), 2)
    rs = [r for _c, _p, r in paired if r is not None]
    result["expectancy_r"] = round(sum(rs) / len(rs), 3) if rs else None

    for (lo, hi), bucket in zip(_BUCKET_EDGES, result["buckets"]):
        last = hi == 1.0
        rows = [(c, p, r) for c, p, r in paired
                if (lo <= c <= hi if last else lo <= c < hi)]
        if not rows:
            continue
        bucket["n"] = len(rows)
        bucket["avg_confidence"] = round(
            sum(c for c, _p, _r in rows) / len(rows), 3)
        bucket["win_rate_pct"] = round(
            100.0 * sum(1 for _c, p, _r in rows if p > 0) / len(rows), 1)
        bucket["expectancy_usd"] = round(
            sum(p for _c, p, _r in rows) / len(rows), 2)
        brs = [r for _c, _p, r in rows if r is not None]
        bucket["expectancy_r"] = round(sum(brs) / len(brs), 3) if brs else None

    if len(paired) >= MIN_PAIRED_FOR_SIGNAL:
        result["signal"] = "scored"
    return result
