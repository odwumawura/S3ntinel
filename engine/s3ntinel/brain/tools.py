"""Typed tool registry (§12 backlog #3).

The §12 hand-off discipline (typed bundles, deterministic
validators) generalised: LLM roles never call functions
directly. The HOST runs registered tools over the journal,
validates every output (JSON-serialisable, finite numbers,
size-capped), and hands the result to a role as cited facts —
exactly the S1 bundle / S4 facts pattern, now with one contract
surface instead of ad-hoc assembly per role.

Tool outputs are deterministic functions of journal rows only.
A tool that raises, or whose output fails validation, returns an
error envelope — callers treat missing tool data as unavailable
evidence, never as zeros.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any, Callable

MAX_OUTPUT_CHARS = 200_000


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    inputs: tuple[str, ...]
    run: Callable[..., dict[str, Any]]


def _journal_stats(entries: Any, **_kw: Any) -> dict[str, Any]:
    from s3ntinel.execution.journal import summarize_journal
    return summarize_journal(entries)


def _reflection_summary(entries: Any, **_kw: Any) -> dict[str, Any]:
    from s3ntinel.execution.reflection import build_report
    report = build_report(entries)
    return {
        "available": report.get("available"),
        "summary": report.get("summary"),
        "weekly_digest": report.get("weekly_digest"),
        "digest_lines": report.get("digest_lines"),
    }


def _case_memory(entries: Any, **kw: Any) -> dict[str, Any]:
    from s3ntinel.execution.case_memory import find_similar_cases
    allowed = {k: kw[k] for k in ("symbol", "side", "exit_reason",
                                   "outcome", "limit") if k in kw}
    return find_similar_cases(entries, **allowed)


def _calibration(entries: Any, **_kw: Any) -> dict[str, Any]:
    from s3ntinel.brain.calibration import build_calibration
    return build_calibration(entries)


def _shadow_evaluation(entries: Any, **_kw: Any) -> dict[str, Any]:
    from s3ntinel.brain.reviewer import evaluate_shadow_reviews
    return evaluate_shadow_reviews(entries)


TOOL_REGISTRY: dict[str, ToolSpec] = {
    "journal_stats": ToolSpec(
        "journal_stats",
        "Deterministic journal summary (M3 math): closed trades, "
        "expectancy, drawdown, streaks, meme-lane totals.",
        (), _journal_stats),
    "reflection_summary": ToolSpec(
        "reflection_summary",
        "A2 reflection headline facts: summary, weekly digest, "
        "deterministic digest lines.",
        (), _reflection_summary),
    "case_memory": ToolSpec(
        "case_memory",
        "Cited similar setups from postmortems: newest matches by "
        "symbol/side/exit_reason/outcome with refs.",
        ("symbol", "side", "exit_reason", "outcome", "limit"),
        _case_memory),
    "calibration": ToolSpec(
        "calibration",
        "Fused-brain confidence calibration buckets vs realised "
        "outcomes (BRAIN_REVIEW paired FIFO with closes).",
        (), _calibration),
    "shadow_evaluation": ToolSpec(
        "shadow_evaluation",
        "S1 shadow Reviewer judged against outcomes: cohort "
        "expectancies, agreement, vetoes_help signal.",
        (), _shadow_evaluation),
}


def catalog() -> list[dict[str, Any]]:
    """Static contract list for inventory/UI consumers."""
    return [
        {"name": spec.name, "description": spec.description,
         "inputs": list(spec.inputs)}
        for spec in TOOL_REGISTRY.values()
    ]


def _output_valid(value: Any) -> bool:
    """Finite numbers only, JSON-serialisable, size-capped."""
    stack = [value]
    while stack:
        node = stack.pop()
        if isinstance(node, bool) or node is None or isinstance(node, str):
            continue
        if isinstance(node, int):
            continue
        if isinstance(node, float):
            if not math.isfinite(node):
                return False
            continue
        if isinstance(node, dict):
            stack.extend(node.values())
            continue
        if isinstance(node, (list, tuple)):
            stack.extend(node)
            continue
        return False
    try:
        dumped = json.dumps(value, allow_nan=False, default=str)
    except (TypeError, ValueError):
        return False
    return len(dumped) <= MAX_OUTPUT_CHARS


def run_tool(name: str, entries: Any, **kwargs: Any) -> dict[str, Any]:
    """Run one registered tool; validated envelope, never raises."""
    spec = TOOL_REGISTRY.get(str(name or ""))
    if spec is None:
        return {"tool": str(name or ""), "ok": False,
                "error": "unknown_tool"}
    try:
        result = spec.run(entries, **kwargs)
    except Exception as e:
        return {"tool": spec.name, "ok": False,
                "error_type": type(e).__name__, "error": "tool_failed"}
    if not isinstance(result, dict) or not _output_valid(result):
        return {"tool": spec.name, "ok": False,
                "error_type": "InvalidOutput", "error": "invalid_output"}
    return {"tool": spec.name, "ok": True, "result": result}
