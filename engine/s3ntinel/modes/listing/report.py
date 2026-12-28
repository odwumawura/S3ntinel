"""M6.2 judge report: expectancy-first, ≥30-event gate, binding kill.

Pure builder over (candidate-log records, paper positions, rules,
watcher runtime) — same pattern as the M5 meme gate: `pilot_blocked`
is always true in v1; PASS only earns the right to *propose* a
micro-live pilot to the owner (§2.5), KILLED is binding (spec §7).
"""
from __future__ import annotations

import statistics
import time
from datetime import datetime, timezone
from typing import Any

from .paper import PaperTracker, paper_rules
from .watcher import CandidateLog, _STATUS

JUDGE_REQUIRED_CLOSED_TRADES = 30
OUTCOME_WINDOW_DAYS = 30


def _epoch(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def _iso(epoch: float | None) -> str | None:
    if epoch is None:
        return None
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


def build_listing_report(candidate_records: list[dict[str, Any]],
                         positions: list[dict[str, Any]],
                         rules: dict[str, Any],
                         runtime: dict[str, Any] | None = None,
                         now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now

    # Candidate tallies: latest event per candidate + detection times.
    latest: dict[str, dict[str, Any]] = {}
    detected_at: dict[str, float] = {}
    outcome_at: dict[str, float] = {}
    for rec in candidate_records or []:
        cid = rec.get("candidate_id")
        if not cid:
            continue
        latest[cid] = rec
        ts = _epoch(rec.get("ts"))
        if rec.get("event") == "DETECTED" and ts is not None:
            detected_at.setdefault(cid, ts)
        if rec.get("event") == "LISTING_OUTCOME_DETECTED" and ts is not None:
            outcome_at.setdefault(cid, ts)
    state_tally: dict[str, int] = {}
    for rec in latest.values():
        ev = str(rec.get("event") or "UNKNOWN")
        state_tally[ev] = state_tally.get(ev, 0) + 1

    entered = list(positions or [])
    closed = [p for p in entered if p.get("state") == "closed"]
    pnls = [float(p["pnl_usd"]) for p in closed
            if isinstance(p.get("pnl_usd"), (int, float))]
    expectancy = (sum(pnls) / len(pnls)) if pnls else None
    median_pnl = statistics.median(pnls) if pnls else None
    win_rate = (sum(1 for v in pnls if v > 0) / len(pnls)) if pnls else None

    ordered = sorted((p for p in closed if isinstance(p.get("pnl_usd"), (int, float))),
                     key=lambda p: float(p.get("exit_ts") or 0))
    streak = longest = 0
    cumulative = peak = max_dd = 0.0
    for p in ordered:
        v = float(p["pnl_usd"])
        streak = streak + 1 if v < 0 else 0
        longest = max(longest, streak)
        cumulative += v
        peak = max(peak, cumulative)
        max_dd = max(max_dd, peak - cumulative)

    entered_ids = {p.get("candidate_id") for p in entered}
    hits = 0
    for cid in entered_ids:
        if cid in outcome_at and cid in detected_at:
            if outcome_at[cid] - detected_at[cid] <= OUTCOME_WINDOW_DAYS * 86_400:
                hits += 1
    hit_rate = (hits / len(entered_ids)) if entered_ids else None

    per_venue: dict[str, Any] = {}
    for p in entered:
        bucket = per_venue.setdefault(str(p.get("venue") or "?"),
                                      {"entered": 0, "closed": 0, "_pnls": []})
        bucket["entered"] += 1
        if p.get("state") == "closed" and isinstance(p.get("pnl_usd"), (int, float)):
            bucket["closed"] += 1
            bucket["_pnls"].append(float(p["pnl_usd"]))
    for bucket in per_venue.values():
        vals = bucket.pop("_pnls")
        bucket["expectancy_usd"] = (sum(vals) / len(vals)) if vals else None

    entry_epochs = [float(p["entry_ts"]) for p in entered
                    if isinstance(p.get("entry_ts"), (int, float))]
    epoch_start = min(entry_epochs) if entry_epochs else None

    if not entered:
        phase = "NOT_STARTED"
    elif len(closed) < JUDGE_REQUIRED_CLOSED_TRADES:
        phase = "COLLECTING"
    elif expectancy is not None and expectancy > 0:
        phase = "PASS"
    else:
        phase = "KILLED"

    return {
        "phase": phase,
        "epoch_started_at": _iso(epoch_start),
        "ruleset": rules,
        "candidates": {
            "total": len(latest),
            "by_latest_state": state_tally,
            "entered": len(entered),
            "open_positions": len(entered) - len(closed),
            "closed_trades": len(closed),
        },
        "listed_hit_rate": hit_rate,
        "listed_hits_within_30d": hits,
        "expectancy_usd_per_trade": expectancy,
        "median_pnl_usd": median_pnl,
        "win_rate": win_rate,
        "longest_losing_streak": longest,
        "max_drawdown_usd": max_dd if ordered else None,
        "per_venue": per_venue,
        "judge": {
            "required_closed_trades": JUDGE_REQUIRED_CLOSED_TRADES,
            "closed_trades": len(closed),
            "criteria_met": phase == "PASS",
            "kill_criteria_triggered": phase == "KILLED",
        },
        "checklist": {
            "epoch_starts_at_first_entry": epoch_start is not None,
            "all_closed_have_numeric_pnl": all(
                isinstance(p.get("pnl_usd"), (int, float)) for p in closed),
            "blocked_and_unmapped_counts_visible": True,
        },
        "detector": runtime or {
            "started_at": _STATUS.get("started_at"),
            "last_cycle_at": _STATUS.get("last_cycle_at"),
            "cycles_completed": _STATUS.get("cycles_completed", 0),
            "venue_runtime": _STATUS.get("venues", {}),
        },
        "pilot_blocked": True,
        "pilot_block_reasons": [
            "micro_live_requires_separate_written_owner_approval",
            "no_live_adapter_exists",
            *([] if phase == "PASS" else ["judge_not_passed"]),
        ],
        "generated_at": _iso(now),
    }


def load_listing_report() -> dict[str, Any]:
    """Disk reader for the API endpoint (fail-closed: caller maps errors)."""
    tracker = PaperTracker()
    return build_listing_report(
        CandidateLog().records(),
        [p.to_dict() for p in tracker.positions.values()],
        paper_rules(),
    )
