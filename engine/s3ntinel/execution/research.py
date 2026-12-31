"""Research Plane state: hypothesis ledger + Explorer shadow
sleeves (Phase C3 — vision §13.3/§9/§14).

Two engines (§9), one file:

- **Engine A — Governed proposal queue.** Hypotheses are ledger
  entries (statement, detector, status, transition changelog).
  The owner adopts/rejects from the dashboard; adoption is an
  explicit owner decision recorded here — it NEVER changes code,
  settings, or governed lanes (no-self-apply law, test-pinned).
  Graduation path stays B discovers → A re-tests → owner promotes.
- **Engine B — Explorer shadow sleeves.** Detector-backed
  hypotheses (bonding_curve, migration — `detectors.py`) run
  virtual sleeves on real data with realistic CPMM costs. Shadow
  entries need no approvals (§9 decision 1) but keep every hard
  safety floor: scanner-verified non-toxic tokens only, unknown
  price ⇒ no entry, hard budget kills below.

Separation of concerns (mirrors the Training Season pattern):
shadow journal rows carry a `shadow_sleeve` stamp; the journal
hoists it top-level and wallet/gate/Reflection summaries exclude
shadow rows exactly like season rows. Sleeve performance stats
are computed from journal SHADOW_EXITED rows (source of truth);
this module's state file holds the ledger + open positions for
exit management. Fail-closed: an unreadable state file reads as
the seeded ledger, never as invented sleeves.

Kill rules (set in this slice per §9 decision 2 — "exact drawdown
thresholds set in its slice PR"): a sleeve auto-dies on
- peak-to-trough equity drawdown >= 25%, or
- absolute loss >= $250 of its $1,000 virtual budget, or
- >= 20 closed trades with expectancy <= 0 after costs.
Killed hypotheses stay in the ledger permanently (quality gate:
all variants counted). Graduate-candidate: >= 50 closed trades
with expectancy > 0 — surfaced to the owner, never auto-promoted.
"""
from __future__ import annotations

import json
import math
import os
import threading
from pathlib import Path
from typing import Any

from s3ntinel.config import settings
from s3ntinel.core.evidence import now_iso
from s3ntinel.modes.sniper.detectors import detector_available
from s3ntinel.modes.sniper.probes import estimate_slippage_pct

STATE_FILENAME = "research_state.json"  # beside season_state.json

# Sleeve constants (slice decisions, §9 decision 2).
SLEEVE_BUDGET_USD = 1000.0     # virtual equity per sleeve
SHADOW_TRADE_USD = 10.0        # fixed shadow position size
MAX_OPEN_PER_SLEEVE = 3
TAKE_PROFIT_PCT = 100.0        # exit at +100% over effective entry
STOP_LOSS_PCT = -30.0          # exit at -30% under effective entry
MAX_HOLD_SECONDS = 4 * 3600    # time exit
SHADOW_FEE_PCT = 1.0           # CPMM-path fee both ways (donor parity)
KILL_DRAWDOWN_PCT = 25.0
KILL_LOSS_USD = 250.0
KILL_MIN_TRADES = 20
GRADUATE_MIN_TRADES = 50

# Seeded ledger. momentum/copy_trade are ASSESSMENTS (§13.3: assessed
# against existing signals before any port) — they are recorded
# hypotheses with start_shadow unavailable, not runnable sleeves.
SEED_HYPOTHESES: list[dict[str, str]] = [
    {
        "id": "bonding-curve-solana",
        "statement": ("Very young Solana tokens on bonding-curve/graduated "
                      "venues with rising 5m buy pressure outperform after costs."),
        "detector": "bonding_curve",
        "note": "",
    },
    {
        "id": "graduation-migration-solana",
        "statement": ("Tokens in the first minutes after graduating to a "
                      "real DEX pool (settled, liquid, rising 5m volume) "
                      "outperform after costs."),
        "detector": "migration",
        "note": "",
    },
    {
        "id": "momentum-trending",
        "statement": "Trending/boosted tokens with 1h momentum continue after costs.",
        "detector": "momentum",
        "note": ("ASSESSMENT (C3): not ported — worker discovery already "
                 "hunts trending/boosted DexScreener tokens through the "
                 "same scanner gates; a momentum sleeve would re-enter "
                 "the same candidates with no independent edge. Revisit "
                 "only if sleeve data shows a distinct momentum residue."),
    },
    {
        "id": "copy-trade-smart-money",
        "statement": "Mirroring tracked smart-money wallet buys outperforms after costs.",
        "detector": "copy_trade",
        "note": ("ASSESSMENT (C3): blocked — requires a wallet-activity "
                 "feed (Helius/GMGN keyed webhooks); none verified in "
                 "S3ntinel. Probe-gated under Phase E. Not ported."),
    },
]

STATUSES = ("proposed", "shadow_active", "paused",
            "graduate_candidate", "adopted", "rejected", "killed")
_TERMINAL = ("rejected", "killed")

# action -> (allowed from-statuses, to-status)
_TRANSITIONS: dict[str, tuple[tuple[str, ...], str]] = {
    "start_shadow": (("proposed", "paused"), "shadow_active"),
    "pause": (("shadow_active",), "paused"),
    "adopt": (("graduate_candidate", "shadow_active"), "adopted"),
    "reject": (("proposed", "paused", "graduate_candidate", "adopted"), "rejected"),
    "kill": (("proposed", "shadow_active", "paused",
               "graduate_candidate", "adopted"), "killed"),
}


def _state_path(state_path: str | Path | None = None) -> Path:
    return Path(state_path) if state_path is not None else settings.state_dir / STATE_FILENAME


def _read_state(state_path: str | Path | None = None) -> dict[str, Any]:
    try:
        loaded = json.loads(_state_path(state_path).read_text(encoding="utf-8"))
    except Exception:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _write_state(payload: dict[str, Any], state_path: str | Path | None = None) -> None:
    path = _state_path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(path)


def _seeded(state: dict[str, Any]) -> dict[str, Any]:
    """Ledger view with seeds merged in (never overwrites owner-mutated
    hypotheses/sleeves). Read-time only; persisted on next write."""
    out = {
        "hypotheses": dict(state.get("hypotheses") or {}),
        "sleeves": dict(state.get("sleeves") or {}),
    }
    for seed in SEED_HYPOTHESES:
        if seed["id"] not in out["hypotheses"]:
            out["hypotheses"][seed["id"]] = {
                "id": seed["id"], "statement": seed["statement"],
                "detector": seed["detector"], "note": seed.get("note", ""),
                "status": "proposed", "created_at": now_iso(),
                "updated_at": now_iso(), "transitions": [],
            }
    return out


def get_research_state(state_path: str | Path | None = None) -> dict[str, Any]:
    """Ledger + sleeves, seeded. Missing/corrupt file reads as the
    seeded ledger with no sleeves — fail-closed, never invented."""
    return _seeded(_read_state(state_path))


def save_research_state(state: dict[str, Any],
                        state_path: str | Path | None = None) -> None:
    _write_state(state, state_path)


def _journal(entry_type: str, data: dict[str, Any]) -> None:
    try:
        from s3ntinel.execution.journal import ExecutionJournal
        ExecutionJournal().log(entry_type, data)
    except Exception:
        pass  # journal is evidence, never a single point of failure


def create_hypothesis(statement: str, detector: str = "",
                      state_path: str | Path | None = None,
                      actor: str = "owner") -> dict[str, Any]:
    """Owner adds a hypothesis to the ledger (status: proposed).
    Raises ValueError on an empty statement. Detector-backed or not,
    creation is always allowed — only start_shadow is gated."""
    statement = str(statement or "").strip()
    if not statement:
        raise ValueError("empty_statement")
    state = get_research_state(state_path)
    n = 0
    while f"hyp-{n:03d}" in state["hypotheses"]:
        n += 1
    hyp = {
        "id": f"hyp-{n:03d}", "statement": statement[:500],
        "detector": str(detector or "")[:64], "note": "",
        "status": "proposed", "created_at": now_iso(),
        "updated_at": now_iso(), "transitions": [],
    }
    state["hypotheses"][hyp["id"]] = hyp
    save_research_state(state, state_path)
    _journal("RESEARCH_HYPOTHESIS_TRANSITIONED", {
        "hypothesis_id": hyp["id"], "detector": hyp["detector"],
        "from_status": None, "to_status": "proposed",
        "action": "create", "actor": actor,
    })
    return hyp


def _apply_transition(state: dict[str, Any], hyp: dict[str, Any],
                      to_status: str, actor: str, reason: str = "",
                      action: str = "") -> None:
    """Record a status change in the hypothesis + its changelog.
    Pure state mutation — the caller persists and journals."""
    hyp["transitions"].append({
        "at": now_iso(), "from": hyp["status"], "to": to_status,
        "actor": actor, "action": action, "reason": reason,
    })
    hyp["status"] = to_status
    hyp["updated_at"] = now_iso()


def _new_sleeve(detector: str, hypothesis_id: str) -> dict[str, Any]:
    return {
        "detector": detector, "hypothesis_id": hypothesis_id,
        "status": "active", "budget_usd": SLEEVE_BUDGET_USD,
        "trade_usd": SHADOW_TRADE_USD, "killed_reason": None,
        "positions": {},
    }


def transition_hypothesis(hypothesis_id: str, action: str,
                          state_path: str | Path | None = None,
                          actor: str = "owner") -> dict[str, Any]:
    """Owner-driven ledger transition (M8 proposal queue).

    start_shadow binds a sleeve for detector-backed hypotheses
    (momentum/copy_trade: ValueError('detector_not_available')).
    kill latches the sleeve dead. Adoption NEVER touches governed
    lanes — it only records the owner's queue decision here.
    Raises ValueError with a machine-readable reason on refusal.
    """
    spec = _TRANSITIONS.get(str(action or ""))
    if spec is None:
        raise ValueError(f"unknown_action:{action}")
    allowed_from, to_status = spec
    state = get_research_state(state_path)
    hyp = state["hypotheses"].get(str(hypothesis_id or ""))
    if hyp is None:
        raise ValueError("unknown_hypothesis")
    if hyp["status"] not in allowed_from:
        raise ValueError(f"invalid_transition:{hyp['status']}->{action}")
    detector = str(hyp.get("detector") or "")
    sleeve = state["sleeves"].get(detector) if detector else None
    if action == "start_shadow":
        if not detector_available(detector):
            raise ValueError("detector_not_available")
        for other in state["hypotheses"].values():
            if (other["id"] != hyp["id"] and other.get("detector") == detector
                    and other.get("status") == "shadow_active"):
                raise ValueError("detector_sleeve_busy")
        if sleeve is None:
            sleeve = _new_sleeve(detector, hyp["id"])
            state["sleeves"][detector] = sleeve
        elif sleeve.get("status") == "killed":
            raise ValueError("sleeve_killed")
        else:
            sleeve["hypothesis_id"] = hyp["id"]
            sleeve["status"] = "active"
    if action == "kill" and sleeve is not None:
        sleeve["status"] = "killed"
        sleeve["killed_reason"] = "owner_kill"
    _apply_transition(state, hyp, to_status, actor, action=action)
    save_research_state(state, state_path)
    _journal("RESEARCH_HYPOTHESIS_TRANSITIONED", {
        "hypothesis_id": hyp["id"], "detector": detector,
        "from_status": hyp["transitions"][-1]["from"], "to_status": to_status,
        "action": action, "actor": actor,
        **({"shadow_sleeve": detector} if detector and sleeve is not None else {}),
    })
    return hyp


def auto_kill_sleeve(state: dict[str, Any], hyp: dict[str, Any],
                     sleeve: dict[str, Any], reason: str) -> None:
    """System kill (drawdown/loss/expectancy rules fired). Mutates
    state in memory — caller persists + journals the exit pass;
    journals RESEARCH_SLEEVE_KILLED here (best-effort)."""
    sleeve["status"] = "killed"
    sleeve["killed_reason"] = reason
    if hyp.get("status") not in _TERMINAL:
        _apply_transition(state, hyp, "killed", actor="system",
                          reason=reason, action="auto_kill")


def mark_graduate_candidate(state: dict[str, Any], hyp: dict[str, Any],
                            reason: str) -> None:
    if hyp.get("status") == "shadow_active":
        _apply_transition(state, hyp, "graduate_candidate",
                          actor="system", reason=reason,
                          action="graduate_candidate")


# ---------------------------------------------------------------------------
# Sleeve accounting — pure over journal rows (source of truth).
# ---------------------------------------------------------------------------

def sleeve_stats(entries: list[dict[str, Any]] | None,
                 detector: str) -> dict[str, Any]:
    """Expectancy/count/drawdown for one sleeve from SHADOW_EXITED
    rows. Equity starts at the sleeve budget; drawdown is measured
    peak-to-trough on the equity curve (percent of peak)."""
    pnls: list[float] = []
    for e in entries or []:
        if not isinstance(e, dict) or e.get("event") != "SHADOW_EXITED":
            continue
        data = e.get("data") or {}
        if data.get("shadow_sleeve") != detector:
            continue
        pnl = data.get("net_profit_usd")
        if isinstance(pnl, (int, float)) and math.isfinite(float(pnl)):
            pnls.append(float(pnl))
    equity = peak = SLEEVE_BUDGET_USD
    max_dd_usd = 0.0
    max_dd_pct = 0.0
    for pnl in pnls:
        equity += pnl
        peak = max(peak, equity)
        dd = peak - equity
        max_dd_usd = max(max_dd_usd, dd)
        if peak > 0:
            max_dd_pct = max(max_dd_pct, dd / peak * 100.0)
    total = len(pnls)
    expectancy = (sum(pnls) / total) if total else 0.0
    return {
        "detector": detector,
        "closed_trades": total,
        "expectancy_usd": round(expectancy, 4),
        "total_pnl_usd": round(sum(pnls), 2),
        "equity_usd": round(equity, 2),
        "peak_equity_usd": round(peak, 2),
        "max_drawdown_usd": round(max_dd_usd, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
    }


def evaluate_sleeve_health(stats: dict[str, Any]) -> str | None:
    """Kill reason when a hard rule fires, else None."""
    if stats["equity_usd"] <= SLEEVE_BUDGET_USD - KILL_LOSS_USD:
        return "loss_limit"
    if stats["max_drawdown_pct"] >= KILL_DRAWDOWN_PCT:
        return "drawdown_limit"
    if (stats["closed_trades"] >= KILL_MIN_TRADES
            and stats["expectancy_usd"] <= 0):
        return "negative_expectancy"
    return None


def is_graduate_candidate(stats: dict[str, Any]) -> bool:
    return (stats["closed_trades"] >= GRADUATE_MIN_TRADES
            and stats["expectancy_usd"] > 0)


def research_status(entries: list[dict[str, Any]] | None = None,
                    state_path: str | Path | None = None) -> dict[str, Any]:
    """Full Research Plane view for the dashboard/API: ledger with
    per-sleeve stats + open position counts. Read-only, fail-soft."""
    state = get_research_state(state_path)
    hypotheses: list[dict[str, Any]] = []
    sleeves: list[dict[str, Any]] = []
    for detector, sleeve in sorted((state.get("sleeves") or {}).items()):
        stats = sleeve_stats(entries, detector)
        sleeves.append({
            "detector": detector,
            "hypothesis_id": sleeve.get("hypothesis_id"),
            "status": sleeve.get("status"),
            "killed_reason": sleeve.get("killed_reason"),
            "budget_usd": sleeve.get("budget_usd", SLEEVE_BUDGET_USD),
            "trade_usd": sleeve.get("trade_usd", SHADOW_TRADE_USD),
            "open_positions": len(sleeve.get("positions") or {}),
            **stats,
        })
    by_detector = {s["detector"]: s for s in sleeves}
    for hyp in state["hypotheses"].values():
        view = {
            "id": hyp["id"], "statement": hyp.get("statement", ""),
            "detector": hyp.get("detector", ""), "note": hyp.get("note", ""),
            "status": hyp.get("status", "proposed"),
            "created_at": hyp.get("created_at"), "updated_at": hyp.get("updated_at"),
            "transitions": hyp.get("transitions") or [],
            "detector_available": detector_available(hyp.get("detector", "")),
            "sleeve": by_detector.get(hyp.get("detector", "")),
        }
        hypotheses.append(view)
    return {
        "hypotheses": hypotheses,
        "sleeves": sleeves,
        "available_detectors": sorted(
            {s["detector"] for s in SEED_HYPOTHESES if detector_available(s["detector"])}),
        "rules": {
            "budget_usd": SLEEVE_BUDGET_USD, "trade_usd": SHADOW_TRADE_USD,
            "max_open_per_sleeve": MAX_OPEN_PER_SLEEVE,
            "take_profit_pct": TAKE_PROFIT_PCT, "stop_loss_pct": STOP_LOSS_PCT,
            "max_hold_seconds": MAX_HOLD_SECONDS,
            "kill_drawdown_pct": KILL_DRAWDOWN_PCT, "kill_loss_usd": KILL_LOSS_USD,
            "kill_min_trades": KILL_MIN_TRADES,
            "graduate_min_trades": GRADUATE_MIN_TRADES,
        },
    }


# ---------------------------------------------------------------------------
# Shadow position math (pure). Costs: CPMM estimate both ways via
# the C2 estimator, fee SHADOW_FEE_PCT — deterministic in the
# research tick (no live quote calls), same model family as the
# governed lane's fallback path.
# ---------------------------------------------------------------------------

def shadow_entry_costs(size_usd: float, liquidity_usd: float | None) -> tuple[float, float]:
    """(slippage_pct, fee_pct) for a shadow entry fill."""
    slip = estimate_slippage_pct(size_usd, liquidity_usd or 0.0)
    return slip, SHADOW_FEE_PCT


def shadow_exit_decision(pos: dict[str, Any], price_usd: float,
                         now_ts: float) -> tuple[bool, str]:
    """Moonbag-independent sleeve exit law: TP +100% / SL −30% /
    4h max-hold, measured off the effective entry price."""
    try:
        entry = float(pos.get("entry_price_usd") or 0)
        opened = float(pos.get("opened_ts") or 0)
    except (TypeError, ValueError):
        return True, "invalid_position"
    if entry <= 0 or not math.isfinite(entry) or not math.isfinite(price_usd):
        return True, "invalid_price"
    if price_usd >= entry * (1.0 + TAKE_PROFIT_PCT / 100.0):
        return True, "take_profit"
    if price_usd <= entry * (1.0 + STOP_LOSS_PCT / 100.0):
        return True, "stop_loss"
    if opened > 0 and (now_ts - opened) >= MAX_HOLD_SECONDS:
        return True, "max_hold"
    return False, ""


def shadow_exit_proceeds(pos: dict[str, Any], price_usd: float,
                         liquidity_usd: float | None) -> tuple[float, float]:
    """(proceeds_usd, slippage_pct) for selling the full remaining
    position at price_usd, CPMM-estimated on the exit value."""
    tokens = float(pos.get("tokens") or 0)
    value = tokens * price_usd
    slip = estimate_slippage_pct(value, liquidity_usd or 0.0)
    proceeds = value * (1.0 - slip / 100.0) * (1.0 - SHADOW_FEE_PCT / 100.0)
    return proceeds, slip
