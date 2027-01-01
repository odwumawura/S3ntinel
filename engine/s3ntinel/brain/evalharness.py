"""Evaluation harness / scorecards (S5 + backlog #9).

One deterministic roll-up over the journal that grades every
LLM role against outcomes and states, per role, whether the
evidence floors for trusting it more are met. Promotion here is
ADVISORY reporting only: ``promotable`` means "the recorded
evidence clears the sample floor", never auto-promotion --
enforcement (S3) and model/prompt swaps stay owner decisions
behind their existing gates. Adding a role to the scorecard
never changes trading behaviour.

Replay set: labelled cases built from recorded BRAIN_REVIEW ->
POSITION_CLOSED pairs (same FIFO, consume-once, strict-numeric
discipline as calibration). Honest limit: evidence BUNDLES are
not journaled, so the replay set re-scores recorded decisions
against outcomes; it cannot re-run prompts against new models
until bundle journaling exists. That gap is stated in the
payload note, not hidden.
"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from s3ntinel.brain.calibration import MIN_PAIRED_FOR_SIGNAL, build_calibration
from s3ntinel.brain.reviewer import EVALUATION_MIN_PER_COHORT, evaluate_shadow_reviews


def _parse_ts(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else None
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


def build_replay_set(entries: Any, limit: int = 100) -> list[dict[str, Any]]:
    """Labelled offline cases: symbol-carrying APPROVE reviews
    paired FIFO with the first later close on the same symbol
    (each close consumed once). Shadow labels attach when a
    validator-ok REVIEWER_SHADOW row for the symbol sits between
    the review and its paired close. Corrupt rows skipped."""
    if not isinstance(entries, (list, tuple)):
        return []
    try:
        limit = max(0, min(500, int(limit)))
    except (TypeError, ValueError):
        limit = 100
    pending: dict[str, list[dict[str, Any]]] = {}
    shadows: dict[str, list[tuple[float, str]]] = {}
    cases: list[dict[str, Any]] = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        event, d = e.get("event"), e.get("data")
        if not isinstance(d, dict):
            continue
        ts = _parse_ts(e.get("timestamp"))
        if ts is None:
            continue
        if event == "BRAIN_REVIEW":
            if str(d.get("decision") or "").upper() != "APPROVE":
                continue
            symbol = d.get("symbol")
            if not symbol:
                continue
            pending.setdefault(str(symbol), []).append({
                "symbol": str(symbol), "ts": ts,
                "confidence": _strict_num(d.get("confidence")),
                "provider": str(d.get("provider") or "") or None,
            })
        elif event == "REVIEWER_SHADOW":
            dec = str(d.get("reviewer_decision") or "").upper()
            symbol = d.get("symbol")
            if symbol and dec in ("APPROVE", "VETO") \
                    and d.get("validator_ok") is True:
                shadows.setdefault(str(symbol), []).append((ts, dec))
        elif event == "POSITION_CLOSED":
            if e.get("season") or e.get("shadow_sleeve") or e.get("futures_paper"):
                continue
            symbol = d.get("symbol")
            if not symbol:
                continue
            queue = pending.get(str(symbol))
            if not queue or queue[0]["ts"] > ts:
                continue
            pnl = _strict_num(d.get("pnl_usd"))
            if pnl is None:
                continue  # corrupt close: never paired, never consumed
            review = queue.pop(0)
            shadow_decision = None
            for sts, dec in shadows.get(str(symbol), []):
                if review["ts"] <= sts <= ts:
                    shadow_decision = dec  # latest in window wins
            cases.append({
                "case_ref": f"{symbol}@{e.get('timestamp')}",
                "symbol": str(symbol),
                "side": str(d.get("side") or "") or None,
                "fused_decision": "APPROVE",
                "fused_confidence": review["confidence"],
                "fused_provider": review["provider"],
                "shadow_decision": shadow_decision,
                "exit_reason": str(d.get("exit_reason") or "") or None,
                "pnl_usd": pnl,
                "pnl_r": _strict_num(d.get("pnl_r")),
                "outcome": "win" if pnl > 0 else "loss" if pnl < 0 else "flat",
            })
            if len(cases) >= limit:
                break
    return cases


def _gate(blockers: list[str]) -> dict[str, Any]:
    return {"promotable": not blockers, "blockers": blockers}


def _role_scorecards(entries: Any, proposals: Any = None,
                     tasks: Any = None) -> dict[str, Any]:
    rows = entries if isinstance(entries, (list, tuple)) else []
    calib = build_calibration(rows)
    shadow = evaluate_shadow_reviews(rows)

    fused_blockers: list[str] = []
    if calib.get("signal") != "scored":
        fused_blockers.append(
            f"calibration unscored: {calib.get('paired') or 0} paired "
            f"outcomes < {MIN_PAIRED_FOR_SIGNAL} floor")

    approve_n = (shadow.get("cohorts") or {}).get("approve", {}).get("n", 0)
    veto_n = (shadow.get("cohorts") or {}).get("veto", {}).get("n", 0)
    shadow_blockers: list[str] = []
    if shadow.get("signal") == "insufficient_evidence":
        shadow_blockers.append(
            f"cohorts below floor: approve {approve_n}, veto {veto_n} "
            f"(need {EVALUATION_MIN_PER_COHORT} each)")
    elif shadow.get("signal") != "vetoes_help":
        shadow_blockers.append(
            "veto cohort did not underperform approve cohort")

    digests = [e["data"] for e in rows
               if isinstance(e, dict) and e.get("event") == "DAILY_DIGEST"
               and isinstance(e.get("data"), dict)]
    withheld = sum(1 for d in digests if not d.get("validator_ok"))
    reporter_blockers: list[str] = []
    if len(digests) < 7:
        reporter_blockers.append(
            f"only {len(digests)} daily digests journaled (need 7)")
    if withheld:
        reporter_blockers.append(
            f"{withheld} digest narration(s) withheld by pinning validator")

    # Strategist: prefer the live proposal store when supplied;
    # fall back to journaled STRATEGIST_* events.
    prop_rows = proposals if isinstance(proposals, list) else None
    if prop_rows is None:
        counts = {"proposed": 0, "adopted": 0, "rejected": 0}
        for e in rows:
            if not isinstance(e, dict):
                continue
            ev = str(e.get("event") or "")
            if ev == "STRATEGIST_PROPOSED":
                counts["proposed"] += 1
            elif ev == "STRATEGIST_ADOPTED":
                counts["adopted"] += 1
            elif ev == "STRATEGIST_REJECTED":
                counts["rejected"] += 1
    else:
        counts = {
            "proposed": sum(1 for p in prop_rows
                            if isinstance(p, dict) and p.get("status") == "proposed"),
            "adopted": sum(1 for p in prop_rows
                           if isinstance(p, dict) and p.get("status") == "adopted"),
            "rejected": sum(1 for p in prop_rows
                            if isinstance(p, dict) and p.get("status") == "rejected"),
        }
    decided = counts["adopted"] + counts["rejected"]
    adoption_rate = (round(counts["adopted"] / decided * 100.0, 1)
                     if decided else None)
    strategist_blockers: list[str] = []
    if counts["adopted"] < 1:
        strategist_blockers.append("no proposal adopted yet — miner unproven")

    task_rows = tasks if isinstance(tasks, list) else []
    failed = sum(1 for t in task_rows
                 if isinstance(t, dict) and t.get("status") == "failed")
    done = sum(1 for t in task_rows
               if isinstance(t, dict) and t.get("status") == "done")
    finished = done + failed
    failure_rate = (round(failed / finished * 100.0, 1) if finished else None)
    task_blockers: list[str] = []
    if finished == 0:
        task_blockers.append("no finished sidecar jobs recorded")
    elif failure_rate is not None and failure_rate > 20.0:
        task_blockers.append(f"job failure rate {failure_rate}% > 20%")

    return {
        "fused_brain": {
            "reviews_total": calib["reviews_total"],
            "paired_outcomes": calib["paired"],
            "calibration_signal": calib["signal"],
            "win_rate_pct": calib["win_rate_pct"],
            "expectancy_r": calib["expectancy_r"],
            "calibration_gap_pp": calib["calibration_gap_pp"],
            **_gate(fused_blockers),
        },
        "shadow_reviewer": {
            "total_reviews": shadow["total_reviews"],
            "joined_outcomes": shadow["joined"],
            "approve_cohort_n": approve_n,
            "veto_cohort_n": veto_n,
            "evaluation_signal": shadow["signal"],
            **_gate(shadow_blockers),
        },
        "reflector_reporter": {
            "digests_journaled": len(digests),
            "withheld_narrations": withheld,
            "last_digest_date": (digests[-1].get("date") if digests else None),
            **_gate(reporter_blockers),
        },
        "strategist": {
            **counts,
            "adoption_rate_pct": adoption_rate,
            **_gate(strategist_blockers),
        },
        "sidecar_tasks": {
            "jobs_total": len(task_rows),
            "done": done, "failed": failed,
            "failure_rate_pct": failure_rate,
            **_gate(task_blockers),
        },
    }


def build_eval_scorecard(entries: Any, proposals: Any = None,
                         tasks: Any = None) -> dict[str, Any]:
    """Full S5 scorecard: per-role gates + replay-set summary.
    Deterministic over journal rows (+ optional live stores);
    never raises on corrupt input."""
    rows = entries if isinstance(entries, (list, tuple)) else []
    roles = _role_scorecards(rows, proposals, tasks)
    replay = build_replay_set(rows)
    wins = sum(1 for c in replay if c["outcome"] == "win")
    return {
        "roles": roles,
        "replay_set": {
            "cases": len(replay),
            "wins": wins,
            "losses": sum(1 for c in replay if c["outcome"] == "loss"),
            "sample": replay[:5],
        },
        "note": (
            "Promotable = recorded evidence clears the sample floor; "
            "it never auto-promotes anything. Enforcement (S3), "
            "model/prompt swaps and BYOK routing stay owner-gated. "
            "Replay cases re-score recorded decisions vs outcomes — "
            "evidence bundles are not journaled, so prompts cannot "
            "be re-run offline yet."
        ),
    }
