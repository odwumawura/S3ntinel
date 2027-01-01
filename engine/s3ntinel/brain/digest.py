"""Reporter daily digest (§12 roster): one pinned narration per
UTC day over deterministic reflection facts.

The deterministic digest numbers always come from the A2 report
(the same math the Journal shows). The LLM layer is only the S4
narration over them — numbers pin-validated, Mock and the
reporter kill switch abstain — journaled once per day as
DAILY_DIGEST so the digest is durable evidence with provenance
(provider, validator verdict), not a transient page render.
The worker triggers it on its sync cycle; dedupe is by journal
scan (a DAILY_DIGEST row dated today suppresses re-runs), so
restarts within a day never double-post.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def build_daily_digest(entries: Any, provider: Any = None,
                       now: datetime | None = None) -> dict[str, Any]:
    """Deterministic digest numbers + pinned narration envelope."""
    from s3ntinel.brain.provider import get_llm_provider
    from s3ntinel.brain.reflector import NARRATION_LABEL, narrate_reflection
    from s3ntinel.brain.safety import role_disabled
    from s3ntinel.execution.reflection import build_report

    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    report = build_report(entries)
    summary = report.get("summary") or {}
    if role_disabled("reporter"):
        prov = provider if provider is not None else get_llm_provider()
        narration = {
            "available": False, "reason": "role_disabled",
            "label": NARRATION_LABEL, "narration": None, "takeaways": [],
            "validator_ok": False, "invalid_numbers": [],
            "provider": str(getattr(prov, "name", "") or "unknown"),
            "error_type": None, "cached": False, "facts_hash": "",
        }
    else:
        narration = narrate_reflection(report, provider)
    return {
        "date": moment.date().isoformat(),
        "generated_at": moment.isoformat(),
        "digest_lines": report.get("digest_lines") or [],
        "numbers": {
            "closed_trades": summary.get("closed_trades"),
            "expectancy_usd": summary.get("expectancy_usd"),
            "expectancy_r": summary.get("expectancy_r"),
            "total_pnl_usd": summary.get("total_pnl_usd"),
            "win_rate_pct": summary.get("win_rate_pct"),
            "longest_losing_streak": summary.get("longest_losing_streak"),
        },
        "narration": narration,
    }


def latest_digest(entries: Any) -> dict[str, Any] | None:
    """Most recent DAILY_DIGEST journal row payload, or None."""
    if not isinstance(entries, (list, tuple)):
        return None
    for entry in reversed(entries):
        if isinstance(entry, dict) and entry.get("event") == "DAILY_DIGEST":
            data = entry.get("data")
            return dict(data) if isinstance(data, dict) else None
    return None


def journal_daily_digest(entries: Any, provider: Any = None,
                         log: Any = None,
                         now: datetime | None = None) -> dict[str, Any]:
    """Build today's digest and journal it once. Never raises.

    ``log`` is injectable for tests; defaults to the execution
    journal. Returns a summary envelope (journaled or skip reason).
    """
    try:
        moment = now or datetime.now(timezone.utc)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        today = moment.date().isoformat()
        rows = entries if isinstance(entries, (list, tuple)) else []
        for entry in rows:
            if isinstance(entry, dict) and entry.get("event") == "DAILY_DIGEST":
                data = entry.get("data") or {}
                if isinstance(data, dict) and data.get("date") == today:
                    return {"journaled": False, "reason": "already_today",
                            "date": today}
        digest = build_daily_digest(rows, provider, now=moment)
        narration = digest.get("narration") or {}
        numbers = digest.get("numbers") or {}
        payload = {
            "date": today,
            "available": bool(narration.get("available")),
            "reason": narration.get("reason"),
            "validator_ok": bool(narration.get("validator_ok")),
            "provider": narration.get("provider"),
            "narration": (narration.get("narration") or "")[:2000] or None,
            "closed_trades": numbers.get("closed_trades"),
            "expectancy_r": numbers.get("expectancy_r"),
            "total_pnl_usd": numbers.get("total_pnl_usd"),
        }
        emit = log
        if emit is None:
            from s3ntinel.execution.journal import ExecutionJournal
            emit = ExecutionJournal().log
        emit("DAILY_DIGEST", payload)
        return {"journaled": True, "date": today, "digest": payload}
    except Exception as e:  # digest must never break the worker cycle
        return {"journaled": False, "reason": "internal_error",
                "error_type": type(e).__name__}
