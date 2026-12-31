"""Phase 2 entry eligibility (meme upgrade, owner decisions 2026-12-31).

Research basis (docs/MEME_EDGE_RESEARCH_AND_PLAN.md): profitable
wallets are ruthlessly selective, prefer smaller/earlier-stage
coins over crowded large-caps, and refuse insider-concentrated
supplies. Owner decisions recorded 2026-12-31: phase order
2→3→4→5 · autonomous market-cap ceiling $2M · top-10 holder
concentration >30% refuses · governed lane warns (human decides),
autonomous lane blocks · PR #39 approval split unchanged (the
auto lane is already no-wait inside its hard caps; widening it
is revisited only with shadow evidence).

Pure assessment over a scan report (TokenAuditReport or its dict
form). Unknown inputs FAIL eligibility — fail-closed, the same
ethos as the detectors; the governed lane surfaces the same
reasons as warnings via prepare_snipe. Thresholds are PROVISIONAL
starting points, tuned only by paper/shadow evidence.
"""
from __future__ import annotations

import math
from typing import Any

MC_CEILING_USD = 2_000_000.0
TOP10_HOLDER_MAX_PCT = 30.0
MOMENTUM_MIN = 0.0


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def _positive(v: Any) -> float | None:
    # Hardening: zero/negative market caps are payload garbage, not
    # "tiny caps" — treat as absent so the FDV fallback (or the
    # unknown reason) engages instead of passing the ceiling.
    f = _num(v)
    return f if (f is not None and f > 0) else None


def _get(report: Any, name: str) -> Any:
    if isinstance(report, dict):
        return report.get(name)
    return getattr(report, name, None)


def assess_eligibility(report: Any) -> dict[str, Any]:
    """{eligible, reasons, checks, policy} for one scan report.

    Market cap falls back to FDV (detector convention) when the
    pair payload carried no marketCap. Boundary values pass
    (exactly $2M / exactly 30% / exactly 0.0 momentum are eligible).
    """
    reasons: list[str] = []
    mcap = _positive(_get(report, "market_cap_usd"))
    if mcap is None:
        mcap = _positive(_get(report, "fdv_usd"))
    if mcap is None:
        reasons.append("Market cap unknown — upside room can't be verified")
    elif mcap > MC_CEILING_USD:
        reasons.append(
            f"Market cap ${mcap:,.0f} over the $2M ceiling — a 10x needs $20M+")
    top10 = _num(_get(report, "top10_holder_pct"))
    if top10 is not None and not (0.0 <= top10 <= 100.0):
        # Outside the physically possible range = payload garbage,
        # i.e. unknown (a negative % must never "pass" the gate).
        top10 = None
    if top10 is None:
        reasons.append("Holder concentration unknown")
    elif top10 > TOP10_HOLDER_MAX_PCT:
        reasons.append(
            f"Top 10 holders own {top10:.0f}% (limit 30%) — insider-dump risk")
    momentum = _num(_get(report, "momentum_score"))
    if momentum is None:
        reasons.append("Momentum unknown — can't confirm it isn't dumping")
    elif momentum < MOMENTUM_MIN:
        reasons.append(f"Momentum {momentum:+.0f} — token is dumping, not moving")
    return {
        "eligible": not reasons,
        "reasons": reasons,
        "checks": {
            "market_cap_usd": mcap,
            "top10_holder_pct": top10,
            "momentum_score": momentum,
        },
        "policy": {
            "mc_ceiling_usd": MC_CEILING_USD,
            "top10_holder_max_pct": TOP10_HOLDER_MAX_PCT,
            "momentum_min": MOMENTUM_MIN,
        },
    }
