"""Evidence review: shadow/paper accumulations vs promotion gates.

Deterministic, read-only roll-up over journal rows (source of
truth) answering, per system: how much evidence exists, what it
says, and whether it is enough for the OWNER to decide on
promotion/enforcement. The report never promotes anything itself
(§2.10: only the owner adopts rule changes) — verdicts are
recommendations:

- INSUFFICIENT_EVIDENCE: below the section's sample gate.
- HOLD: enough samples, evidence does not support promotion.
- KILL_CANDIDATE: existing hard kill rules fire (research sleeves).
- DECISION_READY: sample gate met and expectancy supports it —
  the owner may decide; nothing changes automatically.

Thresholds reuse the owning systems' own constants where they
exist (meme gate 50 trades/14 days, sleeve graduate/kill rules);
sections without one use REVIEW_MIN_SAMPLES, labelled as a review
judgement, not a researched constant. Pairings (time-stop shadow
vs eventual moonbag exit; dev-sell advisory vs later governed
exit) match on token address + timestamp order and are labelled
approximate: they compare lifetime nets, not tick-by-tick paths.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

REVIEW_MIN_SAMPLES = 20

VERDICT_INSUFFICIENT = "INSUFFICIENT_EVIDENCE"
VERDICT_HOLD = "HOLD"
VERDICT_KILL = "KILL_CANDIDATE"
VERDICT_READY = "DECISION_READY"


def _num(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return out if math.isfinite(out) else None


def _parse_ts(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        v = _num(value)
        return v
    if not isinstance(value, str) or not value.strip():
        return None
    txt = value.strip()
    for candidate in (txt, txt.replace("Z", "+00:00")):
        try:
            dt = datetime.fromisoformat(candidate)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            continue
    for fmt in ("%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = datetime.strptime(txt, fmt).replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            continue
    return None


def _rows(entries: Any, event: str) -> list[dict]:
    out = []
    for e in entries or []:
        if isinstance(e, dict) and e.get("event") == event:
            out.append(e)
    return out


def _data(row: dict) -> dict:
    data = row.get("data")
    return data if isinstance(data, dict) else {}


def _dict_or_empty(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _verdict(samples: int, required: int, expectancy: float | None) -> str:
    if samples < required:
        return VERDICT_INSUFFICIENT
    if expectancy is not None and expectancy > 0:
        return VERDICT_READY
    return VERDICT_HOLD


def _section(system: str, verdict: str, samples: int, required: int,
             metrics: dict, note: str) -> dict:
    return {
        "system": system,
        "verdict": verdict,
        "samples": samples,
        "required_samples": required,
        "metrics": metrics,
        "note": note,
    }


# ------------------------------------------------------------------ #
# Meme gate (governed paper evidence clock)
# ------------------------------------------------------------------ #

def meme_gate_section(gate_report: Any) -> dict:
    if not isinstance(gate_report, dict):
        return _section("meme_gate", VERDICT_INSUFFICIENT, 0, 50, {},
                        "Gate report unavailable — no verdict claimed.")
    counters = _dict_or_empty(gate_report.get("counters"))
    expectancy = _dict_or_empty(gate_report.get("expectancy"))
    criteria = _dict_or_empty(gate_report.get("criteria"))
    samples = int(_num(counters.get("closes_with_pnl")) or 0)
    exp = _num(expectancy.get("expectancy_usd"))
    if criteria.get("all_met"):
        verdict = VERDICT_READY
    elif samples < 50 or not criteria.get("gate_days_ok"):
        verdict = VERDICT_INSUFFICIENT
    else:
        verdict = VERDICT_HOLD
    return _section(
        "meme_gate", verdict, samples, 50,
        {
            "phase": gate_report.get("phase"),
            "gate_days_elapsed": gate_report.get("gate_days_elapsed"),
            "expectancy_usd": exp,
            "total_pnl_usd": _num(expectancy.get("total_pnl_usd")),
            "all_criteria_met": bool(criteria.get("all_met")),
            "blockers": gate_report.get("blockers") or [],
        },
        "Governed paper evidence clock (50 closed trades + 14 gate "
        "days + positive expectancy). Shadow/research trades never count.",
    )


# ------------------------------------------------------------------ #
# Research shadow sleeves (Engine B detectors)
# ------------------------------------------------------------------ #

def sleeves_section(entries: Any, research_state: Any) -> list[dict]:
    from s3ntinel.execution.research import (
        evaluate_sleeve_health, is_graduate_candidate, sleeve_stats)

    sleeves: dict[str, Any] = {}
    if isinstance(research_state, dict):
        raw = research_state.get("sleeves")
        if isinstance(raw, dict):
            sleeves = {str(k): v for k, v in raw.items() if isinstance(v, dict)}
    detectors = set(sleeves)
    for e in entries or []:
        if isinstance(e, dict) and e.get("event") in ("SHADOW_ENTERED", "SHADOW_EXITED"):
            det = _data(e).get("shadow_sleeve") or _data(e).get("detector")
            if isinstance(det, str) and det:
                detectors.add(det)

    out = []
    for detector in sorted(detectors):
        sleeve = sleeves.get(detector) or {}
        prior = sleeve.get("stats_prior") if isinstance(sleeve.get("stats_prior"), dict) else None
        stats = sleeve_stats(entries, detector, prior=prior)
        samples = int(stats.get("closed_trades") or 0)
        exp = _num(stats.get("expectancy_usd"))
        status = str(sleeve.get("status") or "unknown")
        kill_reason = evaluate_sleeve_health(stats)
        if status == "killed":
            # Owner-killed sleeves stay kill candidates whatever
            # their stats say -- never present one as DECISION_READY.
            verdict = VERDICT_KILL
            kill_reason = kill_reason or str(
                sleeve.get("killed_reason") or "killed")
        elif kill_reason:
            verdict = VERDICT_KILL
        elif is_graduate_candidate(stats):
            verdict = VERDICT_READY
        elif samples < 20:
            verdict = VERDICT_INSUFFICIENT
        else:
            verdict = VERDICT_HOLD
        out.append(_section(
            f"research_sleeve:{detector}", verdict, samples, 50,
            {
                "detector": detector,
                "status": status,
                "expectancy_usd": exp,
                "total_pnl_usd": _num(stats.get("total_pnl_usd")),
                "equity_usd": _num(stats.get("equity_usd")),
                "max_drawdown_pct": _num(stats.get("max_drawdown_pct")),
                "kill_reason": kill_reason,
            },
            "Shadow sleeve on $1,000 virtual equity. DECISION_READY "
            "means the existing graduate rules pass — adoption is "
            "still the owner's explicit act, never automatic."
            if verdict == VERDICT_READY else
            "Shadow sleeve evidence vs the research kill/graduate rules.",
        ))
    return out


# ------------------------------------------------------------------ #
# Time-stop shadow (Phase 5) vs eventual governed exits
# ------------------------------------------------------------------ #

def time_stop_section(entries: Any) -> dict:
    # Dedupe exact shadow rows (legacy journal-before-save retries
    # could double-write a row): same token + timestamp + prices is
    # one firing, and must not pair twice against one eventual exit.
    shadows = []
    seen_keys: set = set()
    duplicates_skipped = 0
    for row in _rows(entries, "MOONBAG_TIME_STOP_SHADOW"):
        data = _data(row)
        key = (str(data.get("address") or ""), str(row.get("timestamp") or ""),
               _num(data.get("hypothetical_net_profit_usd")),
               _num(data.get("entry_price_usd")), _num(data.get("exit_price_usd")))
        if key in seen_keys:
            duplicates_skipped += 1
            continue
        seen_keys.add(key)
        shadows.append(row)
    exits = _rows(entries, "MOONBAG_EXITED")
    nets: list[float] = []
    tokens: set[str] = set()
    for row in shadows:
        data = _data(row)
        net = _num(data.get("hypothetical_net_profit_usd"))
        if net is not None:
            nets.append(net)
        addr = str(data.get("address") or "")
        if addr:
            tokens.add(addr)
    # Pair: first eventual exit for the same address at/after the
    # shadow row. Both nets are lifetime position nets (shadow:
    # recovered-to-date + remaining-at-shadow-price - stake;
    # exit: recovered + remaining-at-exit - stake), so the
    # difference estimates what enforcing the stop would have saved.
    diffs: list[float] = []
    paired = 0
    exit_by_addr: dict[str, list[tuple[float, float]]] = {}
    for row in exits:
        data = _data(row)
        addr = str(data.get("address") or "")
        ts = _parse_ts(row.get("timestamp"))
        net = _num(data.get("net_profit_usd"))
        if addr and ts is not None and net is not None:
            exit_by_addr.setdefault(addr, []).append((ts, net))
    for lst in exit_by_addr.values():
        lst.sort()
    for row in shadows:
        data = _data(row)
        addr = str(data.get("address") or "")
        ts = _parse_ts(row.get("timestamp"))
        hyp = _num(data.get("hypothetical_net_profit_usd"))
        if not addr or ts is None or hyp is None:
            continue
        for ets, enet in exit_by_addr.get(addr, []):
            if ets >= ts:
                diffs.append(round(hyp - enet, 4))
                paired += 1
                break
    mean_diff = round(sum(diffs) / len(diffs), 4) if diffs else None
    verdict = _verdict(paired, REVIEW_MIN_SAMPLES, mean_diff)
    return _section(
        "time_stop_shadow", verdict, paired, REVIEW_MIN_SAMPLES,
        {
            "shadow_fired": len(shadows),
            "duplicate_shadow_rows_skipped": duplicates_skipped,
            "tokens_affected": len(tokens),
            "hypothetical_net_sum_usd": round(sum(nets), 2) if nets else 0.0,
            "hypothetical_net_avg_usd": round(sum(nets) / len(nets), 4) if nets else None,
            "hypothetical_negative_share_pct": (
                round(sum(1 for n in nets if n < 0) / len(nets) * 100.0, 1) if nets else None),
            "paired_eventual_exits": paired,
            "mean_hypothetical_minus_eventual_usd": mean_diff,
        },
        "Hypothetical 4h time-stop exit vs eventual governed exit "
        "(first exit after the shadow, same token). Positive mean "
        "difference = enforcing would have beaten reality on this "
        "sample. REVIEW_MIN_SAMPLES is a review judgement.",
    )


# ------------------------------------------------------------------ #
# Dev-sell advisory (C4) observation period
# ------------------------------------------------------------------ #

def dev_sell_section(entries: Any) -> dict:
    from s3ntinel.modes.sniper.devwatch import advisory_stats

    stats = advisory_stats(entries)
    advisories = int(stats.get("advisories") or 0)
    first_by_addr: dict[str, float] = {}
    for row in _rows(entries, "DEV_SELL_ADVISORY"):
        addr = str(_data(row).get("address") or "")
        ts = _parse_ts(row.get("timestamp"))
        if addr and ts is not None and addr not in first_by_addr:
            first_by_addr[addr] = ts
    paired_nets: list[float] = []
    seen: set[str] = set()
    exits_sorted = sorted(
        _rows(entries, "MOONBAG_EXITED"),
        key=lambda r: _parse_ts(r.get("timestamp")) or 0.0)
    for row in exits_sorted:
        data = _data(row)
        addr = str(data.get("address") or "")
        ts = _parse_ts(row.get("timestamp"))
        net = _num(data.get("net_profit_usd"))
        if not addr or addr in seen or ts is None or net is None:
            continue
        if addr in first_by_addr and ts >= first_by_addr[addr]:
            paired_nets.append(net)
            seen.add(addr)
    verdict = (VERDICT_READY if advisories >= REVIEW_MIN_SAMPLES
               else VERDICT_INSUFFICIENT)
    return _section(
        "dev_sell_advisory", verdict, advisories, REVIEW_MIN_SAMPLES,
        {
            "advisories": advisories,
            "tokens_affected": stats.get("tokens_affected"),
            "first_at": stats.get("first_at"),
            "last_at": stats.get("last_at"),
            "paired_governed_exits": len(paired_nets),
            "paired_exit_net_sum_usd": round(sum(paired_nets), 2) if paired_nets else 0.0,
            "paired_exit_negative_share_pct": (
                round(sum(1 for n in paired_nets if n < 0) / len(paired_nets) * 100.0, 1)
                if paired_nets else None),
        },
        "C4 observation period: advisories are not enforcement. "
        "Paired exits are correlational (advised tokens may have "
        "been weak anyway) — DECISION_READY only means enough "
        "observation exists for the owner to decide.",
    )


# ------------------------------------------------------------------ #
# Futures paper (funding-costed)
# ------------------------------------------------------------------ #

def futures_section(entries: Any) -> dict:
    from s3ntinel.execution.futures import futures_evidence

    ev = futures_evidence(entries)
    samples = int(ev.get("closed_trades") or 0)
    exp = _num(ev.get("expectancy_usd"))
    verdict = _verdict(samples, REVIEW_MIN_SAMPLES, exp)
    return _section(
        "futures_paper", verdict, samples, REVIEW_MIN_SAMPLES,
        {
            "closed_trades": samples,
            "winning_trades": ev.get("winning_trades"),
            "expectancy_usd": exp,
            "total_net_pnl_usd": _num(ev.get("total_net_pnl_usd")),
            "total_fees_usd": _num(ev.get("total_fees_usd")),
            "total_funding_usd": _num(ev.get("total_funding_usd")),
            "liquidations": ev.get("liquidations"),
            "by_instrument": ev.get("by_instrument") or {},
        },
        "Paper futures after fees+funding. The basis/cash-and-carry "
        "candidate stays a separate owner decision (deferred until "
        "this evidence loop runs); governed futures remain locked.",
    )


# ------------------------------------------------------------------ #
# Agentic Reviewer shadow (S1 evaluation)
# ------------------------------------------------------------------ #

def reviewer_section(entries: Any) -> dict:
    from s3ntinel.brain.reviewer import (
        EVALUATION_MIN_PER_COHORT, evaluate_shadow_reviews,
        summarize_shadow_reviews)

    ev = evaluate_shadow_reviews(entries)
    summary = summarize_shadow_reviews(entries)
    # Samples = the smaller cohort: the gate needs BOTH cohorts at
    # the floor, so the count must not read 20/20 on a 19/1 split.
    cohorts = ev.get("cohorts") or {}
    samples = min(int((cohorts.get("approve") or {}).get("n") or 0),
                  int((cohorts.get("veto") or {}).get("n") or 0))
    required = EVALUATION_MIN_PER_COHORT
    signal = ev.get("signal")
    if signal == "vetoes_help":
        verdict = VERDICT_READY
    elif signal == "no_signal":
        verdict = VERDICT_HOLD
    else:
        verdict = VERDICT_INSUFFICIENT
    return _section(
        "reviewer_shadow", verdict, samples, required,
        {
            "expectancy_usd": None,  # cohorts carry the detail
            "evaluation_signal": signal,
            "joined_outcomes": ev.get("joined"),
            "cohorts": ev.get("cohorts") or {},
            "total_reviews": ev.get("total_reviews"),
            "unavailable": ev.get("unavailable"),
            "invalid_decisioned": ev.get("invalid_decisioned"),
            "agreement_rate_pct": summary.get("agreement_rate_pct"),
            "reviewer_vetoes": summary.get("reviewer_veto"),
        },
        "S1 shadow Reviewer judged against eventual trade outcomes "
        "(FIFO pairing, symbol/strategy-matched). DECISION_READY "
        "means the veto cohort lost more than the approve cohort at "
        f">= {EVALUATION_MIN_PER_COHORT} joined outcomes each — the "
        "owner may consider S2 advisory display; veto enforcement "
        "remains the separate S3 gate. Nothing enforces automatically.",
    )


# ------------------------------------------------------------------ #
# Wash sanity (F1) -- not yet journaled
# ------------------------------------------------------------------ #

def wash_section(entries: Any) -> dict:
    # The meme worker journals WASH_SUSPECT rows (once per token per
    # process) from the audit choke point, so incidence is durable
    # evidence. Distinct tokens are the sample unit; thresholds
    # remain unscored until incidence says they bite.
    rows = [e for e in (entries or []) if isinstance(e, dict)]
    flagged = [e for e in rows if _data(e).get("wash_suspect") is True]
    if not flagged:
        journaled_any = any(
            isinstance(_data(e).get("wash_suspect"), bool) for e in rows)
        if journaled_any:
            return _section("wash_suspect", VERDICT_INSUFFICIENT, 0,
                            REVIEW_MIN_SAMPLES, {"journaled": True},
                            "Wash flags appear in journal rows but none "
                            "are flagged suspect yet — thresholds still "
                            "unscored.")
        return _section(
            "wash_suspect", VERDICT_INSUFFICIENT, 0, REVIEW_MIN_SAMPLES,
            {"journaled": False},
            "No WASH_SUSPECT journal rows yet — incidence is not "
            "durable evidence until the worker flags a token in "
            "the wild.",
        )
    tokens = {str(_data(e).get("address") or "") for e in flagged} - {""}
    stamps = sorted(str(e.get("timestamp") or "") for e in flagged)
    metrics = {
        "journaled": True,
        "flagged_audits": len(flagged),
        "distinct_tokens": len(tokens),
        "first_at": stamps[0] or None,
        "last_at": stamps[-1] or None,
    }
    return _section(
        "wash_suspect", VERDICT_INSUFFICIENT, len(tokens),
        REVIEW_MIN_SAMPLES, metrics,
        "Wash-suspect incidence from journaled worker audits "
        "(distinct tokens). Thresholds deliberately unscored — "
        "incidence observation only until the owner decides.",
    )


# ------------------------------------------------------------------ #

def build_evidence_review(entries: Any,
                          research_state: Any = None,
                          gate_report: Any = None,
                          generated_at: str | None = None) -> dict:
    entries = list(entries) if isinstance(entries, (list, tuple)) else []
    sections: dict[str, Any] = {"meme_gate": meme_gate_section(gate_report)}
    for sec in sleeves_section(entries, research_state):
        sections[sec["system"]] = sec
    sections["time_stop_shadow"] = time_stop_section(entries)
    sections["dev_sell_advisory"] = dev_sell_section(entries)
    sections["futures_paper"] = futures_section(entries)
    sections["reviewer_shadow"] = reviewer_section(entries)
    sections["wash_suspect"] = wash_section(entries)

    ready = [name for name, s in sections.items()
             if s["verdict"] == VERDICT_READY]
    kills = [name for name, s in sections.items()
             if s["verdict"] == VERDICT_KILL]
    return {
        "generated_at": generated_at or datetime.now(timezone.utc).replace(
            microsecond=0).isoformat(),
        "review_min_samples": REVIEW_MIN_SAMPLES,
        "journal_rows_scanned": len(entries),
        "sections": sections,
        "decision_ready": ready,
        "kill_candidates": kills,
        "note": "Read-only recommendations for the owner. Nothing "
                "here promotes, enforces, or changes trading "
                "behaviour automatically.",
    }
