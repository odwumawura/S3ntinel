"""Agentic S1: shadow Reviewer (fresh-context skeptic, §12 step 3).

The split Reviewer runs alongside the fused brain on the same
signals the fused brain APPROVES, receives only the evidence
bundle + the claim (never the fused brain's reasoning or verdict
inputs beyond the claim itself), and its verdict is journaled as
``REVIEWER_SHADOW``. Zero behaviour change: nothing reads these
rows to allow, block, or size anything. Enforcement (S2/S3) is
earned later by judging these rows against outcomes — agreement
rate, and whether reviewer vetoes catch approved trades that go
on to lose (see :func:`summarize_shadow_reviews`).

Contracts honored here (S0 inventory):
- MockProvider abstains entirely (mirrors the meme re-brain
  precedent): mock verdicts would mimic the fused mock and poison
  the evidence, so run_shadow_review returns None and callers log
  nothing. The reviewer role can also be kill-switched off via
  S3NTINEL_DISABLE_ROLES (brain/safety.py) — same abstention.
- Every failure mode degrades to a recorded UNAVAILABLE verdict,
  never an exception into the caller's tick.
- Deterministic validation: cited evidence ids must exist in the
  bundle, confidence must be a finite number in [0, 1]; violations
  set ``validator_ok=False`` with the offending citations listed.
  (In shadow we still record the verdict for later judgement;
  S2+ enforcement voids invalid outputs instead.)
"""
from __future__ import annotations

import json
import math
from typing import Any

from s3ntinel.brain.provider import MockProvider
from s3ntinel.brain.safety import role_disabled, sanitize_untrusted

REVIEWER_SYSTEM_PROMPT = """You are the independent Reviewer of the S3ntinel trading system.
A Researcher has proposed a trade thesis. You receive ONLY the claim and the evidence records — no reasoning from the proposer — and your job is to attack the thesis: find contradictions, manipulation tells, regime mismatches, and reasons this specific trade fails.
Be skeptical: most proposed breakouts in crypto are false. VETO unless the evidence genuinely supports the claim against its contradictions. Never invent numbers: cite evidence ids from the bundle for every factual claim you make.
Reply with ONLY valid JSON in this exact schema:
{"decision": "APPROVE" | "VETO", "confidence": 0.0-1.0, "rationale": "one concise sentence", "cited_evidence_ids": ["<id>", ...]}"""

_CANDLE_FIELDS = ("close", "rsi", "zscore", "vol_spike")

# Prompt-size guard: radar produces a handful of contradictions;
# the cap keeps a pathological caller from blowing up one prompt.
MAX_CONTRADICTION_RECORDS = 50


def _signal_int(value: Any) -> int:
    """Coerce a signal to int; garbage degrades to 0 (FLAT), never raises."""
    if isinstance(value, bool):
        return int(value)
    f = _finite_float(value)
    return int(f) if f is not None else 0


def _finite_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def build_evidence_bundle(
    strategy: str,
    signal: int,
    regime: str,
    candle_stats: dict | None,
    contradictions: list | None,
) -> dict[str, Any]:
    """Deterministic evidence bundle with stable record ids.

    Numeric candle fields become records only when finite (a
    missing/NaN stat is absent evidence, never a zero). Contradictions
    keep their radar dict shape reduced to pair + conflict text;
    plain strings are accepted too.
    """
    records: list[dict[str, Any]] = [
        {"id": "regime", "kind": "regime", "value": str(regime)},
    ]
    stats = candle_stats if isinstance(candle_stats, dict) else {}
    for field in _CANDLE_FIELDS:
        value = _finite_float(stats.get(field))
        if value is not None:
            records.append({"id": field, "kind": "candle_stat", "value": value})
    items = contradictions if isinstance(contradictions, (list, tuple)) else []
    for i, item in enumerate(items[:MAX_CONTRADICTION_RECORDS]):
        if isinstance(item, dict):
            # Radar conflict strings are untrusted text (§12 #10):
            # sanitised before they ever reach a prompt.
            text = sanitize_untrusted(item.get("conflict") or "", 500)
            pair = item.get("pair")
        else:
            text = sanitize_untrusted(item, 500)
            pair = None
        records.append({
            "id": f"contradiction:{i}",
            "kind": "contradiction",
            "value": text,
            "pair": str(pair) if pair else None,
        })
    sig = _signal_int(signal)
    return {
        "claim": {
            "strategy": str(strategy),
            "signal": sig,
            "signal_side": ("BUY_LONG" if sig > 0
                            else "SELL_SHORT" if sig < 0 else "FLAT"),
        },
        "evidence": records,
        "evidence_ids": [r["id"] for r in records],
    }


class ShadowReviewer:
    """Prompt+validator wrapper around a provider (S1 shadow only)."""

    def __init__(self, provider: Any):
        self.provider = provider

    def review(self, bundle: dict[str, Any]) -> dict[str, Any]:
        """One shadow verdict over an evidence bundle. Never raises."""
        base: dict[str, Any] = {
            "reviewer_decision": "UNAVAILABLE",
            "reviewer_confidence": None,
            "reviewer_rationale": "",
            "cited_evidence_ids": [],
            "invalid_citations": [],
            "validator_ok": False,
            "error_type": None,
        }
        try:
            payload = {
                "claim": bundle.get("claim") or {},
                "evidence": bundle.get("evidence") or [],
            }
            out = self.provider.complete_json(
                REVIEWER_SYSTEM_PROMPT, json.dumps(payload))
            if not isinstance(out, dict):
                base["error_type"] = "BadPayload"
                return base
            decision = str(out.get("decision", "")).upper()
            conf = _finite_float(out.get("confidence"))
            cited_raw = out.get("cited_evidence_ids")
            # Malformed citation shapes (bare string, non-string
            # entries) are validation failures, not silently
            # dropped: a reviewer that cannot cite properly has
            # not earned validator_ok.
            cited_shape_ok = isinstance(cited_raw, list) and all(
                isinstance(c, str) for c in cited_raw)
            cited = [c for c in cited_raw if isinstance(c, str)] if cited_shape_ok else []
            known = set(bundle.get("evidence_ids") or [])
            invalid = [c for c in cited if c not in known]
            validator_ok = (
                cited_shape_ok
                and decision in ("APPROVE", "VETO")
                and conf is not None and 0.0 <= conf <= 1.0
                and not invalid
            )
            base.update({
                "reviewer_decision": decision if decision in ("APPROVE", "VETO") else "UNAVAILABLE",
                "reviewer_confidence": conf if (conf is not None and 0.0 <= conf <= 1.0) else None,
                "reviewer_rationale": str(out.get("rationale", ""))[:300],
                "cited_evidence_ids": cited,
                "invalid_citations": invalid,
                "validator_ok": validator_ok,
            })
            if decision not in ("APPROVE", "VETO"):
                base["error_type"] = "BadDecision"
            return base
        except Exception as e:  # shadow path: record, never raise
            base["error_type"] = type(e).__name__
            return base


def run_shadow_review(
    provider: Any,
    *,
    strategy: str,
    signal: int,
    regime: str,
    candle_stats: dict | None,
    contradictions: list | None,
    fused_decision: str,
    fused_confidence: float | None = None,
) -> dict[str, Any] | None:
    """Shadow-review one fused-APPROVE signal; None = abstain (Mock).

    Returns the REVIEWER_SHADOW journal row payload. Callers gate
    on fused APPROVE (cost guard, §12) and log the row inside
    their own fail-soft try. The reviewer's prompt payload never
    contains the fused decision, confidence, or rationale.
    """
    if role_disabled("reviewer"):
        return None  # kill-switched (§12 #10): abstains like Mock
    if isinstance(provider, MockProvider) or getattr(provider, "name", "") == "mock":
        return None
    bundle = build_evidence_bundle(strategy, signal, regime, candle_stats, contradictions)
    verdict = ShadowReviewer(provider).review(bundle)
    reviewer_decision = verdict["reviewer_decision"]
    agreement = None
    if reviewer_decision in ("APPROVE", "VETO"):
        agreement = reviewer_decision == str(fused_decision).upper()
    return {
        "strategy": str(strategy),
        "signal": _signal_int(signal),
        "signal_side": bundle["claim"]["signal_side"],
        "regime": str(regime),
        "fused_decision": str(fused_decision),
        "fused_confidence": _finite_float(fused_confidence),
        "reviewer_decision": reviewer_decision,
        "reviewer_confidence": verdict["reviewer_confidence"],
        "reviewer_rationale": verdict["reviewer_rationale"],
        "cited_evidence_ids": verdict["cited_evidence_ids"],
        "invalid_citations": verdict["invalid_citations"],
        "validator_ok": verdict["validator_ok"],
        "agreement": agreement,
        "provider": str(getattr(provider, "name", "") or "unknown"),
        "evidence_ids": bundle["evidence_ids"],
        "error_type": verdict["error_type"],
    }


EVALUATION_MIN_PER_COHORT = 10  # labelled review judgement (§12 S1 eval gate)


def _parse_ts(value: Any) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        from datetime import datetime
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def evaluate_shadow_reviews(entries: Any) -> dict[str, Any]:
    """S1 outcome evaluation: shadow verdicts vs eventual trade PnL.

    Pairing (documented approximation, same spirit as the evidence
    review's time-stop pairing): each decisioned, validator-ok
    REVIEWER_SHADOW row pairs FIFO with the first later
    POSITION_CLOSED sharing its join key — ``symbol`` for daemon
    rows, ``strategy`` for paper-engine rows (the two close shapes
    are disjoint, so lanes cannot cross-pair). Each close is
    consumed once. Season/shadow/futures-stamped closes and
    non-finite PnL are excluded, mirroring journal stats discipline.
    Only validator-ok verdicts enter cohorts (the behaviour S2
    enforcement would have); invalid decisioned rows are counted
    separately and never pair. UNAVAILABLE rows never pair.

    Signal: ``vetoes_help`` when both cohorts have >=
    EVALUATION_MIN_PER_COHORT joined outcomes, the veto cohort's
    expectancy is negative, and it underperforms the approve
    cohort — i.e. vetoed-but-executed trades actually lost more.
    Otherwise ``no_signal``; below the cohort floor,
    ``insufficient_evidence``.
    """
    result = {
        "total_reviews": 0,
        "unavailable": 0,
        "invalid_decisioned": 0,
        "joined": 0,
        "signal": "insufficient_evidence",
        "cohorts": {
            "approve": {"n": 0, "expectancy_usd": None,
                        "total_pnl_usd": 0.0, "win_rate_pct": None},
            "veto": {"n": 0, "expectancy_usd": None,
                     "total_pnl_usd": 0.0, "win_rate_pct": None},
        },
        "min_per_cohort": EVALUATION_MIN_PER_COHORT,
    }
    if not isinstance(entries, (list, tuple)):
        return result
    pending: dict[tuple[str, str], list[tuple[float, str]]] = {}
    pnls: dict[str, list[float]] = {"APPROVE": [], "VETO": []}
    for e in entries:
        if not isinstance(e, dict):
            continue
        event = e.get("event")
        d = e.get("data")
        if not isinstance(d, dict):
            continue
        if event == "REVIEWER_SHADOW":
            result["total_reviews"] += 1
            dec = str(d.get("reviewer_decision") or "").upper()
            if dec not in ("APPROVE", "VETO"):
                result["unavailable"] += 1
                continue
            if d.get("validator_ok") is not True:
                result["invalid_decisioned"] += 1
                continue
            ts = _parse_ts(e.get("timestamp"))
            if ts is None:
                continue  # unorderable: counted, never paired
            symbol = d.get("symbol")
            key = (("sym", str(symbol)) if symbol
                   else ("strat", str(d.get("strategy") or "")))
            pending.setdefault(key, []).append((ts, dec))
        elif event == "POSITION_CLOSED":
            if e.get("season") or e.get("shadow_sleeve") or e.get("futures_paper"):
                continue
            # Strict numeric only (journal.py stats discipline):
            # a string PnL is a corrupt row, never coerced.
            _raw_pnl = d.get("pnl_usd")
            pnl = (float(_raw_pnl)
                   if isinstance(_raw_pnl, (int, float))
                   and not isinstance(_raw_pnl, bool)
                   and math.isfinite(float(_raw_pnl)) else None)
            ts = _parse_ts(e.get("timestamp"))
            if pnl is None or ts is None:
                continue
            symbol = d.get("symbol")
            key = (("sym", str(symbol)) if symbol
                   else ("strat", str(d.get("strategy") or "")))
            queue = pending.get(key)
            if not queue:
                continue
            shadow_ts, dec = queue[0]
            if shadow_ts > ts:
                continue  # close predates the shadow: cannot pair
            queue.pop(0)
            pnls[dec].append(pnl)
    for dec, name in (("APPROVE", "approve"), ("VETO", "veto")):
        values = pnls[dec]
        cohort = result["cohorts"][name]
        cohort["n"] = len(values)
        if values:
            cohort["expectancy_usd"] = round(sum(values) / len(values), 2)
            cohort["total_pnl_usd"] = round(sum(values), 2)
            wins = sum(1 for v in values if v > 0)
            cohort["win_rate_pct"] = round(wins / len(values) * 100.0, 1)
    result["joined"] = len(pnls["APPROVE"]) + len(pnls["VETO"])
    approve_exp = result["cohorts"]["approve"]["expectancy_usd"]
    veto_exp = result["cohorts"]["veto"]["expectancy_usd"]
    if (len(pnls["APPROVE"]) >= EVALUATION_MIN_PER_COHORT
            and len(pnls["VETO"]) >= EVALUATION_MIN_PER_COHORT):
        if veto_exp is not None and veto_exp < 0 and (
                approve_exp is None or veto_exp < approve_exp):
            result["signal"] = "vetoes_help"
        else:
            result["signal"] = "no_signal"
    return result


def summarize_shadow_reviews(entries: Any) -> dict[str, Any]:
    """Outcome-free summary so far: agreement/veto counts over rows.

    Judging vetoes against *trade outcomes* joins REVIEWER_SHADOW
    rows to later closes by strategy/signal/time — that analysis
    belongs to the S1 evaluation step (and the evidence review),
    not here. Corrupt rows are skipped, never crash.
    """
    counts = {"total": 0, "reviewer_approve": 0, "reviewer_veto": 0,
              "unavailable": 0, "agreements": 0, "disagreements": 0,
              "invalid_outputs": 0}
    if not isinstance(entries, (list, tuple)):
        return {**counts, "agreement_rate_pct": None}
    for e in entries:
        if not isinstance(e, dict) or e.get("event") != "REVIEWER_SHADOW":
            continue
        d = e.get("data")
        if not isinstance(d, dict):
            continue
        counts["total"] += 1
        dec = str(d.get("reviewer_decision") or "").upper()
        if dec == "APPROVE":
            counts["reviewer_approve"] += 1
        elif dec == "VETO":
            counts["reviewer_veto"] += 1
        else:
            counts["unavailable"] += 1
        if d.get("agreement") is True:
            counts["agreements"] += 1
        elif d.get("agreement") is False:
            counts["disagreements"] += 1
        if d.get("validator_ok") is False:
            counts["invalid_outputs"] += 1
    denom = counts["agreements"] + counts["disagreements"]
    rate = round(counts["agreements"] / denom * 100.0, 1) if denom else None
    return {**counts, "agreement_rate_pct": rate}
