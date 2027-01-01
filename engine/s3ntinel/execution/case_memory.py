"""Cited case memory (§12 backlog #2): retrievable similar setups.

The journal is episodic memory, but until now nothing could answer
"have we seen this setup before, and how did it end?" — the
question owner, Reviewer and narrator all need. This module
queries deterministic postmortems (A2) by setup dimensions
(symbol / side / exit_reason / outcome) and returns each case
with a citation ref (symbol@closed_at) so every claim made from
memory can be audited back to a recorded trade. No LLM, no
embeddings: exact-match dimensions over computed facts, newest
first. Unknown dimensions simply match nothing — never fuzzed
into a guess.
"""
from __future__ import annotations

from typing import Any

_CASE_FIELDS = ("symbol", "side", "pnl_usd", "pnl_r",
                "exit_reason", "closed_at", "hold_seconds")


def case_ref(post: dict[str, Any]) -> str:
    """Stable citation for one case: symbol@closed_at."""
    return f"{post.get('symbol') or '?'}@{post.get('closed_at') or '?'}"


def _case_dict(post: dict[str, Any]) -> dict[str, Any]:
    out = {k: post.get(k) for k in _CASE_FIELDS}
    out["ref"] = case_ref(post)
    return out


def _sort_key(post: dict[str, Any]) -> str:
    ts = post.get("closed_at")
    return ts if isinstance(ts, str) else ""


def _outcome(post: dict[str, Any]) -> str | None:
    value = post.get("pnl_r")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        value = post.get("pnl_usd")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    if value > 0:
        return "win"
    if value < 0:
        return "loss"
    return None


def find_cases(
    posts: Any,
    *,
    symbol: str | None = None,
    side: str | None = None,
    exit_reason: str | None = None,
    outcome: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Query postmortems by setup dimensions; newest first.

    Dimension filters are exact matches (side case-insensitive).
    ``outcome`` is "win" | "loss" | None (any) over pnl_r/pnl_usd.
    Returns total_matches (before limit) so callers can say
    "3 of 17 similar setups shown" honestly.
    """
    rows = [p for p in (posts or []) if isinstance(p, dict)]
    want_outcome = str(outcome).lower() if outcome else None
    if want_outcome not in ("win", "loss"):
        want_outcome = None
    matched = []
    for p in rows:
        if symbol and str(p.get("symbol") or "") != str(symbol):
            continue
        if side and str(p.get("side") or "").upper() != str(side).upper():
            continue
        if exit_reason and str(p.get("exit_reason") or "") != str(exit_reason):
            continue
        if want_outcome and _outcome(p) != want_outcome:
            continue
        matched.append(p)
    matched.sort(key=_sort_key, reverse=True)
    try:
        limit = max(0, int(limit))
    except (TypeError, ValueError):
        limit = 5
    return {
        "available": bool(rows),
        "criteria": {
            "symbol": symbol, "side": side,
            "exit_reason": exit_reason, "outcome": want_outcome,
        },
        "total_matches": len(matched),
        "cases": [_case_dict(p) for p in matched[:limit]],
    }


def attach_similar_cases(posts: list[dict[str, Any]], limit: int = 3) -> None:
    """Mutates each postmortem dict adding ``similar_cases``: the
    newest other cases with the same symbol+side (cited). Pure
    over the posts list; deterministic for a fixed journal."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for p in posts:
        key = (str(p.get("symbol") or ""), str(p.get("side") or ""))
        groups.setdefault(key, []).append(p)
    for group in groups.values():
        group.sort(key=_sort_key, reverse=True)
    for p in posts:
        key = (str(p.get("symbol") or ""), str(p.get("side") or ""))
        group = groups.get(key) or []
        similar = [q for q in group if q is not p][:limit]
        p["similar_cases"] = [_case_dict(q) for q in similar]


def find_similar_cases(entries: Any, **kwargs: Any) -> dict[str, Any]:
    """Journal-level entry point: build postmortems, then query."""
    from s3ntinel.execution.reflection import build_postmortems
    posts = build_postmortems(entries) if isinstance(entries, (list, tuple)) else []
    return find_cases(posts, **kwargs)
