"""Agentic S4: Reflector narration over deterministic journal facts (§12 step 5).

The A2 reflection layer (:mod:`s3ntinel.execution.reflection`) is
pure deterministic math — postmortems, expectancy, digest — with an
explicit law: "No LLM lives in this layer: any future narration
must be labelled commentary over these facts". This module is that
narration layer, kept strictly separate:

- Input is ONLY the A2 report payload (condensed to a facts dict).
  The narrator never sees the raw journal and cannot compute or
  invent its own numbers.
- Numbers are PINNED: every numeric token in the narration must
  match a number present in the facts (within display-rounding
  tolerance, sign-insensitive for "lost $X" phrasing). Any unpinned
  number voids the narration (``validator_ok=False``) and it is
  WITHHELD — the endpoint returns the deterministic report with
  ``narration.available=False`` instead of prose. Fail-closed.
- Narration is labelled commentary, advisory only: it can change
  no signal, size, or execution path (nothing reads it to trade).
- MockProvider abstains entirely (mirrors the S1 shadow-Reviewer
  precedent — mock prose would merely mimic the digest lines).
- Low-frequency by construction: successes are memoized by a hash
  of the facts, so repeat dashboard loads cost zero LLM calls
  until the journal facts actually change.
- Never raises: every failure degrades to an unavailable narration
  with a machine-readable ``reason``.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from typing import Any

from s3ntinel.brain.provider import MockProvider, get_llm_provider
from s3ntinel.brain.safety import role_disabled

NARRATION_LABEL = (
    "AI commentary (S4 Reflector) — narration over deterministic "
    "journal facts; every number is pinned to the facts and "
    "machine-validated. Not evidence, not advice: it changes nothing."
)

REFLECTOR_SYSTEM_PROMPT = """You are the Reflector narrator of S3ntinel, a paper-trading research system.
You receive ONLY deterministic facts computed from the trading journal (expectancy, postmortems, exit reasons). You never see raw market data.
Write a short plain-language narration (at most ~120 words) plus up to 3 takeaways, grounded ONLY in these facts.
CRITICAL RULES:
- Every number you write MUST be copied from the facts exactly as given. Never invent, estimate, or silently recompute a number. Normal display rounding (e.g. 2 decimals) is fine.
- Refer to the weekly window as "this week" — do not write day counts.
- Do NOT give trading instructions, sizing advice, or predictions. Describe what happened and which patterns the facts show.
- If the facts are thin, say so plainly instead of embellishing.
Reply with ONLY valid JSON in this exact schema:
{"narration": "...", "takeaways": ["...", "..."]}"""

# Framing constants the prompt itself introduces (weekly window length).
_FRAMING_NUMBERS = {7.0}

_DATE_PARTS_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")

_MAX_POSTMORTEMS = 5
_MAX_TAKEAWAYS = 3
_MAX_TEXT_CHARS = 2000

# facts-hash -> successful narration dict. Bounded implicitly by
# journal growth (one entry per distinct facts state); failures are
# never cached so a transient outage retries on the next load.
_CACHE: dict[str, dict[str, Any]] = {}
_CACHE_LOCK = threading.Lock()


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    return f if math.isfinite(f) else None


def build_narration_facts(report: dict[str, Any]) -> dict[str, Any]:
    """Condense an A2 report into the only input the narrator may use."""
    summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
    weekly = report.get("weekly_digest") if isinstance(report.get("weekly_digest"), dict) else {}
    posts = report.get("postmortems") if isinstance(report.get("postmortems"), list) else []
    recent = []
    for p in posts[:_MAX_POSTMORTEMS]:
        if not isinstance(p, dict):
            continue
        recent.append({
            "symbol": p.get("symbol"),
            "side": p.get("side"),
            "pnl_usd": _finite(p.get("pnl_usd")),
            "pnl_r": _finite(p.get("pnl_r")),
            "exit_reason": p.get("exit_reason"),
            "hold_seconds": p.get("hold_seconds"),
            "closed_at": p.get("closed_at"),
        })
    by_exit = report.get("by_exit_reason") if isinstance(report.get("by_exit_reason"), list) else []
    by_symbol = report.get("by_symbol") if isinstance(report.get("by_symbol"), list) else []
    return {
        "summary": {k: v for k, v in summary.items() if _finite(v) is not None or v is None},
        "weekly_digest": {k: v for k, v in weekly.items() if _finite(v) is not None or v is None or isinstance(v, str)},
        "by_exit_reason": by_exit[:5],
        "by_symbol": by_symbol[:5],
        "best_trade": report.get("best_trade"),
        "worst_trade": report.get("worst_trade"),
        "recent_postmortems": recent,
    }


def collect_allowed_numbers(facts: dict[str, Any]) -> set[float]:
    """Every number the narration is allowed to state: all finite
    numbers in the facts, calendar parts of ISO dates in fact
    strings, and the prompt's framing constant (7-day week)."""
    allowed: set[float] = set(_FRAMING_NUMBERS)

    def walk(node: Any) -> None:
        if isinstance(node, bool):
            return
        if isinstance(node, (int, float)):
            f = _finite(node)
            if f is not None:
                allowed.add(f)
        elif isinstance(node, str):
            for year, month, day in _DATE_PARTS_RE.findall(node):
                allowed.update({float(year), float(month), float(day)})
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, (list, tuple)):
            for v in node:
                walk(v)

    walk(facts)
    return allowed


def _iter_number_tokens(text: str):
    """Yield numeric values from prose via a manual scan.

    A regex with a trailing-letter lookahead backtracks badly
    ("1.5R" would match as "1"), so scan explicitly: a token starts
    at a digit (or '-' + digit) not preceded by a letter/digit/_,
    consumes digits/commas and one optional decimal part. A single
    letter glued after the number is a unit suffix ("1.5R", "5x")
    and the number still counts; a longer glued letter run means a
    symbol/word ("1000PEPE") and the token is skipped entirely.
    """
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        prev = text[i - 1] if i > 0 else ""
        starts = ch.isdigit() or (
            ch == "-" and i + 1 < n and text[i + 1].isdigit())
        if not starts or (prev and (prev.isalnum() or prev == "_")):
            i += 1
            continue
        j = i + 1 if ch == "-" else i
        while j < n and (text[j].isdigit() or text[j] == ","):
            j += 1
        if j < n and text[j] == "." and j + 1 < n and text[j + 1].isdigit():
            j += 1
            while j < n and (text[j].isdigit() or text[j] == ","):
                j += 1
        token = text[i:j].replace(",", "").rstrip(".")
        # Glued letter run after the number?
        k = j
        while k < n and text[k].isalpha():
            k += 1
        glued = text[j:k]
        i = k if glued else j
        if len(glued) > 1:
            continue  # symbol/word like 1000PEPE — not a stated number
        try:
            value = float(token)
        except ValueError:
            continue
        if math.isfinite(value):
            yield value


def find_unpinned_numbers(texts: list[str], allowed: set[float]) -> list[float]:
    """Numeric tokens in ``texts`` that match no allowed number.

    Display-rounding tolerance: a token matches when it is within
    max(0.01, 0.5% of the fact) of a fact value OR of its absolute
    value (so "lost $12.30" may render a -$12.30 fact). Digits
    glued to words (symbols like 1000PEPE) are not numbers.
    """
    invalid: list[float] = []
    for text in texts:
        cleaned = text.replace("\u2212", "-").replace("\u2013", "-")
        for value in _iter_number_tokens(cleaned):
            if not _number_is_pinned(value, allowed):
                invalid.append(value)
    return invalid


def _number_is_pinned(value: float, allowed: set[float]) -> bool:
    mag = abs(value)
    for fact in allowed:
        for candidate in (fact, abs(fact)):
            if abs(mag - candidate) <= max(0.01, abs(candidate) * 0.005):
                return True
    return False


def _unavailable(reason: str, provider_name: str, facts_hash: str,
                 error_type: str | None = None) -> dict[str, Any]:
    return {
        "available": False,
        "reason": reason,
        "label": NARRATION_LABEL,
        "narration": None,
        "takeaways": [],
        "validator_ok": False,
        "invalid_numbers": [],
        "provider": provider_name,
        "error_type": error_type,
        "cached": False,
        "facts_hash": facts_hash,
    }


def narrate_reflection(report: dict[str, Any], provider: Any = None) -> dict[str, Any]:
    """S4 narration over an A2 report. Never raises.

    Returns a dict with ``available``/``reason``; when available,
    ``narration`` + ``takeaways`` prose whose numbers all validate
    against the facts. ``provider`` defaults to the env-configured
    LLM provider; MockProvider (or any provider named "mock")
    abstains with reason ``no_llm_provider``.
    """
    provider_name = "unknown"
    facts_hash = ""
    try:
        if not isinstance(report, dict):
            return _unavailable("bad_report", provider_name, facts_hash)
        facts = build_narration_facts(report)
        facts_hash = hashlib.sha256(
            json.dumps(facts, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        summary = facts.get("summary") or {}
        if not summary.get("closed_trades"):
            return _unavailable("no_closed_trades", provider_name, facts_hash)

        prov = provider if provider is not None else get_llm_provider()
        provider_name = str(getattr(prov, "name", "") or "unknown")
        if role_disabled("reflector"):
            return _unavailable("role_disabled", provider_name, facts_hash)
        if isinstance(prov, MockProvider) or provider_name == "mock":
            return _unavailable("no_llm_provider", provider_name, facts_hash)

        with _CACHE_LOCK:
            hit = _CACHE.get(facts_hash)
        if hit is not None:
            cached = dict(hit)
            cached["cached"] = True
            return cached

        try:
            out = prov.complete_json(
                REFLECTOR_SYSTEM_PROMPT, json.dumps(facts, default=str))
        except Exception as e:
            return _unavailable("provider_error", provider_name, facts_hash,
                                error_type=type(e).__name__)
        if not isinstance(out, dict):
            return _unavailable("bad_payload", provider_name, facts_hash)

        narration = out.get("narration")
        takeaways_raw = out.get("takeaways")
        if not isinstance(narration, str) or not narration.strip():
            return _unavailable("bad_payload", provider_name, facts_hash)
        takeaways = (
            [str(t)[:500] for t in takeaways_raw if isinstance(t, str) and t.strip()]
            if isinstance(takeaways_raw, list) else []
        )[:_MAX_TAKEAWAYS]
        narration = narration.strip()[:_MAX_TEXT_CHARS]

        allowed = collect_allowed_numbers(facts)
        invalid = find_unpinned_numbers([narration, *takeaways], allowed)
        if invalid:
            result = _unavailable("validator_failed", provider_name, facts_hash)
            result["invalid_numbers"] = sorted(set(invalid))
            return result

        result = {
            "available": True,
            "reason": None,
            "label": NARRATION_LABEL,
            "narration": narration,
            "takeaways": takeaways,
            "validator_ok": True,
            "invalid_numbers": [],
            "provider": provider_name,
            "error_type": None,
            "cached": False,
            "facts_hash": facts_hash,
        }
        with _CACHE_LOCK:
            _CACHE[facts_hash] = dict(result)
        return result
    except Exception as e:  # narrator must never break the report
        return _unavailable("internal_error", provider_name, facts_hash,
                            error_type=type(e).__name__)
