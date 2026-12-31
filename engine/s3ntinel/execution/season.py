"""Training Season engine-owned state (Phase B2 — vision §3/§11/§14).

A Training Season is a time-boxed evidence run over a virtual
$1,000 sleeve, separate from the trading wallet:

- Majors run Autonomous inside the sleeve (risk *percentages*
  unchanged, so behaviour scales); listings already run automatically.
- Meme paper entries auto-fire as tagged ``season-evidence``
  (owner DECIDED 2026-12-31) — they never count toward the
  human-approved meme gate.
- Alerting is digest-only: season trades send no per-trade cards;
  the digest is computed on read (``season_digest``).
- Day-30 verdicts per strategy: expectancy after costs, trade
  count, worst drawdown. Winners graduate, losers are killed in
  writing (``build_season_verdicts``).

Separation of concerns: this module owns the season *state file*
and pure journal math. The journal stamps every row with
``season``/``season_day`` while a season is active, and the main
summaries (majors expectancy, meme gate, Reflection) exclude
season-stamped rows — season evidence never pollutes trading-wallet
or gate accounting. Fail-closed throughout: an unreadable state
file reads as "no season", never as an invented one.

Attribution semantics (deliberate): the stamp is temporal and a
trade belongs to the season iff its CLOSE row is stamped — the
sleeve and every exclusion surface use the same close-time rule,
so each trade is counted exactly once across season + wallet
stats. Two consequences to know: (1) a position opened before the
season and closed during it counts as season evidence (strategy
resolved from its open row); (2) ANY trade executed while a season
runs — including a human-approved one — is stamped and lands in
the season bucket, excluded from wallet stats. Seasons are for
evidence gathering; keep the trading wallet quiet during one, or
accept the season-bucket attribution.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from s3ntinel.config import settings
from s3ntinel.core.evidence import now_iso

SEASON_SLEEVE_USD = 1000.0
SEASON_LENGTH_DAYS = 30
VERDICT_MIN_TRADES = 20
STATE_FILENAME = "season_state.json"  # beside engine_state.json

MEME_STRATEGY_LABEL = "MoonbagSniper"


def _state_path(state_path: str | Path | None = None) -> Path:
    return Path(state_path) if state_path is not None else settings.state_dir / STATE_FILENAME


def _coerce_now(now: datetime | None) -> datetime:
    return now if now is not None else datetime.now(timezone.utc)


def _parse_iso(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        ts = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return ts if ts.tzinfo is not None else ts.replace(tzinfo=timezone.utc)


def _read_state(state_path: str | Path | None = None) -> dict[str, Any]:
    try:
        loaded = json.loads(_state_path(state_path).read_text(encoding="utf-8"))
    except Exception:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _write_state(payload: dict[str, Any], state_path: str | Path | None = None) -> None:
    path = _state_path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Unique tmp per write: concurrent handler threads must never
    # share one temp path (interleaved write/replace would 500).
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(path)


def season_day_at(started_at: datetime, now: datetime) -> int:
    """1-based season day (Day 1 = first 24h after start)."""
    delta = (now - started_at).total_seconds()
    return max(1, int(delta // 86400) + 1)


def get_season_state(state_path: str | Path | None = None,
                     now: datetime | None = None) -> dict[str, Any]:
    """Current season state with computed day counters.

    Missing/unreadable/corrupt state reads as never-started —
    fail-closed, never an invented season.
    """
    raw = _read_state(state_path)
    started = _parse_iso(raw.get("started_at"))
    ended = _parse_iso(raw.get("ended_at"))
    active = bool(raw.get("active")) and started is not None and ended is None
    ref = _coerce_now(now)
    day: int | None = None
    days_remaining: int | None = None
    if started is not None:
        if active:
            day = season_day_at(started, ref)
        elif ended is not None:
            day = season_day_at(started, ended)
        if day is not None:
            days_remaining = max(0, SEASON_LENGTH_DAYS - day + 1)
    try:
        sleeve = float(raw.get("sleeve_usd") or SEASON_SLEEVE_USD)
    except (TypeError, ValueError):
        sleeve = SEASON_SLEEVE_USD
    return {
        "active": active,
        "started_at": raw.get("started_at") if started is not None else None,
        "ended_at": raw.get("ended_at") if ended is not None else None,
        "sleeve_usd": sleeve,
        "day": day,
        "days_remaining": days_remaining,
        "season_length_days": SEASON_LENGTH_DAYS,
        "verdicts": raw.get("verdicts") if isinstance(raw.get("verdicts"), dict) else None,
    }


def season_stamp(state_path: str | Path | None = None,
                 now: datetime | None = None) -> dict[str, Any]:
    """Journal stamp for one row: season flag + day (or inactive)."""
    state = get_season_state(state_path, now=now)
    return {"season": bool(state["active"]),
            "season_day": state["day"] if state["active"] else None}


def start_season(state_path: str | Path | None = None,
                 now: datetime | None = None) -> dict[str, Any]:
    """Begin a season. Raises ValueError if one is already active."""
    if get_season_state(state_path, now=now)["active"]:
        raise ValueError("season_already_active")
    started = _coerce_now(now)
    payload = {
        "active": True,
        "started_at": started.astimezone(timezone.utc).isoformat(),
        "ended_at": None,
        "sleeve_usd": SEASON_SLEEVE_USD,
        "verdicts": None,
    }
    _write_state(payload, state_path)
    return get_season_state(state_path, now=started)


def end_season(state_path: str | Path | None = None,
               now: datetime | None = None,
               verdicts: dict[str, Any] | None = None) -> dict[str, Any]:
    """End the active season, optionally storing computed verdicts.
    Raises ValueError when no season is active."""
    current = get_season_state(state_path, now=now)
    if not current["active"]:
        raise ValueError("season_not_active")
    ended = _coerce_now(now)
    payload = {
        "active": False,
        "started_at": current["started_at"],
        "ended_at": ended.astimezone(timezone.utc).isoformat(),
        "sleeve_usd": current["sleeve_usd"],
        "verdicts": verdicts,
    }
    _write_state(payload, state_path)
    return get_season_state(state_path, now=ended)


def _season_pairs(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Season closed trades from journal rows, FIFO-paired
    opens->closes for majors (strategy lives on the open row);
    meme exits are one bucket. Attribution is by the CLOSE row's
    season stamp (see module docstring); ALL opens are queued —
    season or not — so a position opened before the season and
    closed during it still resolves its strategy instead of
    landing in "unknown". Each pair: {strategy, kind, symbol,
    pnl_usd|None}."""
    pairs: list[dict[str, Any]] = []
    open_queues: dict[str, list[dict[str, Any]]] = {}
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        ev = e.get("event")
        if ev == "POSITION_OPENED":
            open_queues.setdefault(str(data.get("symbol") or ""), []).append(data)
            continue
        if ev == "POSITION_CLOSED":
            # Every close pops its FIFO open (keeps the queue honest
            # across the season boundary); counted only if stamped.
            queue = open_queues.get(str(data.get("symbol") or ""))
            opened = queue.pop(0) if queue else {}
            if not e.get("season"):
                continue
            pnl = data.get("pnl_usd")
            pairs.append({
                "strategy": str(opened.get("strategy") or "unknown"),
                "kind": "majors",
                "symbol": data.get("symbol"),
                "pnl_usd": float(pnl) if isinstance(pnl, (int, float)) else None,
            })
        if not e.get("season"):
            continue  # attribution by close stamp (module docstring)
        if ev == "MOONBAG_EXITED":
            pnl = data.get("net_profit_usd")
            pairs.append({
                "strategy": MEME_STRATEGY_LABEL,
                "kind": "meme",
                "symbol": None,
                "pnl_usd": float(pnl) if isinstance(pnl, (int, float)) else None,
            })
    return pairs


def season_sleeve_summary(entries: list[dict[str, Any]],
                          sleeve_usd: float = SEASON_SLEEVE_USD) -> dict[str, Any]:
    """Virtual-sleeve accounting over season-tagged closes only."""
    pairs = _season_pairs(entries)
    pnls = [p["pnl_usd"] for p in pairs if p["pnl_usd"] is not None]
    cum = peak = max_dd = 0.0
    for pnl in pnls:
        cum += pnl
        peak = max(peak, cum)
        max_dd = max(max_dd, peak - cum)
    by_strategy: dict[str, int] = {}
    for p in pairs:
        by_strategy[p["strategy"]] = by_strategy.get(p["strategy"], 0) + 1
    return {
        "sleeve_usd": round(float(sleeve_usd), 2),
        "season_pnl_usd": round(sum(pnls), 2),
        "sleeve_equity_usd": round(float(sleeve_usd) + sum(pnls), 2),
        "closed_trades": len(pairs),
        "expectancy_usd": round(sum(pnls) / len(pnls), 2) if pnls else None,
        "max_drawdown_usd": round(max_dd, 2),
        "by_strategy": by_strategy,
    }


def build_season_verdicts(entries: list[dict[str, Any]],
                          min_trades: int = VERDICT_MIN_TRADES) -> dict[str, Any]:
    """Day-30 verdicts per strategy over season-tagged pairs:
    expectancy after costs (journal net PnL), trade count, and the
    label — graduate (enough evidence, positive expectancy), kill
    (enough evidence, negative), flat (exactly zero), or
    insufficient_evidence. ``generated_at`` uses the evidence clock."""
    pairs = _season_pairs(entries)
    grouped: dict[str, list[float | None]] = {}
    for p in pairs:
        grouped.setdefault(p["strategy"], []).append(p["pnl_usd"])
    verdicts: dict[str, Any] = {}
    for strategy, pnls in sorted(grouped.items()):
        known = [x for x in pnls if x is not None]
        expectancy = round(sum(known) / len(known), 2) if known else None
        if len(pnls) < int(min_trades):
            label = "insufficient_evidence"
        elif expectancy is None or expectancy == 0.0:
            label = "flat"
        elif expectancy > 0:
            label = "graduate"
        else:
            label = "kill"
        verdicts[strategy] = {
            "trades": len(pnls),
            "expectancy_usd": expectancy,
            "total_pnl_usd": round(sum(known), 2) if known else None,
            "verdict": label,
        }
    return {
        "generated_at": now_iso(),
        "min_trades": int(min_trades),
        "strategies": verdicts,
        "sleeve": season_sleeve_summary(entries),
    }


def season_digest(entries: list[dict[str, Any]], state: dict[str, Any]) -> dict[str, Any]:
    """Digest-only alerting payload (computed on read): where the
    season stands today — no per-trade pings are ever sent for
    season trades."""
    summary = season_sleeve_summary(entries, sleeve_usd=state.get("sleeve_usd", SEASON_SLEEVE_USD))
    return {
        "active": bool(state.get("active")),
        "day": state.get("day"),
        "days_remaining": state.get("days_remaining"),
        "sleeve_equity_usd": summary["sleeve_equity_usd"],
        "season_pnl_usd": summary["season_pnl_usd"],
        "closed_trades": summary["closed_trades"],
        "expectancy_usd": summary["expectancy_usd"],
        "max_drawdown_usd": summary["max_drawdown_usd"],
        "by_strategy": summary["by_strategy"],
        "verdicts_ready": state.get("verdicts") is not None,
    }
