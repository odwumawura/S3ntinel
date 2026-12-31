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

# The API handler threads and the meme-worker thread share this
# process (single Render service), so one RLock serializes every
# load-modify-save cycle on the research state file. The worker
# never holds it across network scans — its mutations go through
# the short apply_* critical sections below.
_STATE_LOCK = threading.RLock()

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
        "note": ("Phase 4 (built): mirrors buys by candidate-tier "
                 "scored wallets (smartmoney.py — realized expectancy "
                 "after copy costs, dead bags as losses, >=20 closed "
                 "round trips) via the key-gated Helius polling "
                 "feed; inert without HELIUS_API_KEY. Shadow only — "
                 "governed use stays behind the §12 gates."),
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


def _clean_number(value, fallback: float) -> float:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return fallback
    return f if (math.isfinite(f) and f > 0) else fallback


def _normalize(state: dict[str, Any]) -> dict[str, Any]:
    """Shape-repair a loaded state dict. The state file is written by
    two threads in one process, but a hand-edited/corrupt file must
    never wedge the research pass or the API: non-dict entries drop,
    unknown statuses fall back to proposed (recoverable), sleeve
    money fields sanitize to defaults, positions must be a dict."""
    hypotheses: dict[str, Any] = {}
    for hid, hyp in (state.get("hypotheses") or {}).items():
        if not isinstance(hyp, dict):
            continue
        hyp = dict(hyp)
        hyp["id"] = str(hyp.get("id") or hid)
        if hyp.get("status") not in STATUSES:
            hyp["status"] = "proposed"
        if not isinstance(hyp.get("transitions"), list):
            hyp["transitions"] = []
        hypotheses[str(hid)] = hyp
    sleeves: dict[str, Any] = {}
    for detector, sleeve in (state.get("sleeves") or {}).items():
        if not isinstance(sleeve, dict):
            continue
        sleeve = dict(sleeve)
        sleeve["detector"] = str(sleeve.get("detector") or detector)
        if sleeve.get("status") not in ("active", "killed"):
            sleeve["status"] = "active"
        sleeve["budget_usd"] = _clean_number(sleeve.get("budget_usd"), SLEEVE_BUDGET_USD)
        sleeve["trade_usd"] = _clean_number(sleeve.get("trade_usd"), SHADOW_TRADE_USD)
        positions = sleeve.get("positions")
        sleeve["positions"] = (
            {a: p for a, p in positions.items() if isinstance(p, dict)}
            if isinstance(positions, dict) else {})
        prior = sleeve.get("stats_prior")
        if not isinstance(prior, dict):
            prior = {}
        sleeve["stats_prior"] = {
            "closed": max(0, int(_clean_number(prior.get("closed"), 0.0))),
            "total_pnl_usd": float(prior.get("total_pnl_usd") or 0.0)
                if isinstance(prior.get("total_pnl_usd"), (int, float))
                and math.isfinite(float(prior.get("total_pnl_usd"))) else 0.0,
            "peak_equity_usd": _clean_number(
                prior.get("peak_equity_usd"), sleeve["budget_usd"]),
        }
        sleeves[str(detector)] = sleeve
    return {"hypotheses": hypotheses, "sleeves": sleeves}


def _seeded(state: dict[str, Any]) -> dict[str, Any]:
    """Ledger view with seeds merged in (never overwrites owner-mutated
    hypotheses/sleeves). Read-time only; persisted on next write.
    Unpersisted seeds carry None timestamps — never fabricated."""
    out = _normalize(state)
    for seed in SEED_HYPOTHESES:
        if seed["id"] not in out["hypotheses"]:
            out["hypotheses"][seed["id"]] = {
                "id": seed["id"], "statement": seed["statement"],
                "detector": seed["detector"], "note": seed.get("note", ""),
                "status": "proposed", "created_at": None,
                "updated_at": None, "transitions": [],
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
    with _STATE_LOCK:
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
        # Cumulative accounting checkpointed at each exit (see
        # sleeve_stats): kill rules stay correct even after the
        # journal's rolling read window scrolls old exits away.
        "stats_prior": {"closed": 0, "total_pnl_usd": 0.0,
                        "peak_equity_usd": SLEEVE_BUDGET_USD},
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
    with _STATE_LOCK:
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
# Worker apply points — short locked critical sections. The worker
# decides lock-free from a snapshot (network scans are slow), then
# applies mutations here: each reloads fresh state under the lock
# (owner transitions made meanwhile are never lost), rechecks its
# invariants, persists, and only THEN does the worker journal —
# state first, journal second, so a crash can gap at most an
# informational ENTERED row, never duplicate an exit.
# ---------------------------------------------------------------------------

def apply_shadow_exits(exits, state_path=None) -> list[tuple[str, str]]:
    """Remove closed positions + checkpoint their PnL into the
    sleeve prior. `exits`: iterable of (detector, address, net).
    Returns the (detector, address) pairs actually applied —
    idempotent: an already-removed position is skipped, never
    double-counted."""
    applied: list[tuple[str, str]] = []
    with _STATE_LOCK:
        state = get_research_state(state_path)
        changed = False
        for detector, address, net in exits:
            sleeve = state["sleeves"].get(str(detector))
            if sleeve is None:
                continue
            positions = sleeve.get("positions") or {}
            if address not in positions:
                continue
            del positions[address]
            prior = sleeve.setdefault("stats_prior", {
                "closed": 0, "total_pnl_usd": 0.0,
                "peak_equity_usd": sleeve.get("budget_usd", SLEEVE_BUDGET_USD)})
            prior["closed"] = int(prior.get("closed") or 0) + 1
            prior["total_pnl_usd"] = float(prior.get("total_pnl_usd") or 0.0) + float(net)
            equity = float(sleeve.get("budget_usd", SLEEVE_BUDGET_USD)) \
                + prior["total_pnl_usd"]
            prior["peak_equity_usd"] = max(
                float(prior.get("peak_equity_usd") or 0.0), equity)
            applied.append((str(detector), address))
            changed = True
        if changed:
            save_research_state(state, state_path)
    return applied


def try_apply_shadow_entry(detector: str, address: str, pos: dict[str, Any],
                           state_path=None) -> bool:
    """Persist a new shadow position iff the sleeve is still active,
    its hypothesis still shadow_active, the token is not already
    open, and the open cap allows — all rechecked under the lock."""
    with _STATE_LOCK:
        state = get_research_state(state_path)
        sleeve = state["sleeves"].get(str(detector))
        if sleeve is None or sleeve.get("status") != "active":
            return False
        hyp = state["hypotheses"].get(sleeve.get("hypothesis_id") or "")
        if hyp is None or hyp.get("status") != "shadow_active":
            return False
        positions = sleeve.setdefault("positions", {})
        if address in positions or len(positions) >= MAX_OPEN_PER_SLEEVE:
            return False
        positions[address] = pos
        save_research_state(state, state_path)
        return True


def apply_auto_kill(detector: str, reason: str, state_path=None) -> bool:
    """Latch a sleeve (+ its hypothesis) killed iff still active.
    Returns True when this call applied the kill (caller journals)."""
    with _STATE_LOCK:
        state = get_research_state(state_path)
        sleeve = state["sleeves"].get(str(detector))
        if sleeve is None or sleeve.get("status") == "killed":
            return False
        hyp = state["hypotheses"].get(sleeve.get("hypothesis_id") or "")
        if hyp is not None:
            auto_kill_sleeve(state, hyp, sleeve, reason)
        else:
            sleeve["status"] = "killed"
            sleeve["killed_reason"] = reason
        save_research_state(state, state_path)
        return True


def apply_graduate_candidate(detector: str, reason: str, state_path=None) -> bool:
    """Mark the sleeve's hypothesis a graduate candidate iff it is
    still shadow_active. Returns True when applied (caller journals)."""
    with _STATE_LOCK:
        state = get_research_state(state_path)
        sleeve = state["sleeves"].get(str(detector))
        if sleeve is None:
            return False
        hyp = state["hypotheses"].get(sleeve.get("hypothesis_id") or "")
        if hyp is None:
            return False
        before = hyp.get("status")
        mark_graduate_candidate(state, hyp, reason)
        if hyp.get("status") == before:
            return False
        save_research_state(state, state_path)
        return True


# ---------------------------------------------------------------------------
# Sleeve accounting — pure over journal rows (source of truth).
# ---------------------------------------------------------------------------

def sleeve_stats(entries: list[dict[str, Any]] | None,
                 detector: str,
                 prior: dict[str, Any] | None = None) -> dict[str, Any]:
    """Expectancy/count/drawdown for one sleeve from SHADOW_EXITED
    rows. Equity starts at the sleeve budget; drawdown is measured
    peak-to-trough on the equity curve (percent of peak).

    `prior` is the sleeve's checkpointed accumulator (closed count,
    cumulative PnL, peak equity as of the last applied exit). The
    journal is append-only, so rows beyond prior.closed are the
    un-checkpointed tail; when the rolling read window has scrolled
    older rows away (prior.closed >= visible rows), the aggregates
    stand on the checkpoint alone. Either way the kill rules in
    evaluate_sleeve_health see the sleeve's full history."""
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
    prior_closed = 0
    prior_total = 0.0
    equity = peak = SLEEVE_BUDGET_USD
    if isinstance(prior, dict):
        try:
            prior_closed = max(0, int(prior.get("closed") or 0))
            prior_total = float(prior.get("total_pnl_usd") or 0.0)
            if not math.isfinite(prior_total):
                prior_total = 0.0
            prior_peak = float(prior.get("peak_equity_usd") or SLEEVE_BUDGET_USD)
            if math.isfinite(prior_peak) and prior_peak > 0:
                peak = prior_peak
        except (TypeError, ValueError):
            prior_closed, prior_total = 0, 0.0
    equity = SLEEVE_BUDGET_USD + prior_total
    peak = max(peak, equity)
    tail = pnls[prior_closed:] if prior_closed < len(pnls) else []
    max_dd_usd = 0.0
    max_dd_pct = 0.0
    # Historical drawdown lower bound from the checkpointed peak.
    if peak > 0 and equity < peak:
        max_dd_usd = peak - equity
        max_dd_pct = max_dd_usd / peak * 100.0
    total_pnl = prior_total
    for pnl in tail:
        equity += pnl
        total_pnl += pnl
        peak = max(peak, equity)
        dd = peak - equity
        max_dd_usd = max(max_dd_usd, dd)
        if peak > 0:
            max_dd_pct = max(max_dd_pct, dd / peak * 100.0)
    # Untruncated: visible rows are the whole history. Truncated:
    # the checkpoint count is the history; tail rows are absorbed.
    total = prior_closed if prior_closed >= len(pnls) else len(pnls)
    expectancy = (total_pnl / total) if total else 0.0
    return {
        "detector": detector,
        "closed_trades": total,
        "expectancy_usd": round(expectancy, 4),
        "total_pnl_usd": round(total_pnl, 2),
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
        stats = sleeve_stats(entries, detector, prior=sleeve.get("stats_prior"))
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
