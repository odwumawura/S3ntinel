"""Performance statistics computed from the bot DB.

Shared by the daily report CLI (reports/daily.py) and the dashboard
/api/stats endpoint — one source of truth for win rate, expectancy,
profit factor and drawdown, so reports and dashboard always agree.

All figures are REALIZED (from closed sell trades); unrealized is reported
separately using each position's last-marked current_price.
"""
from __future__ import annotations

import time
from typing import Dict, List, Optional


def compute(conn, starting_bankroll: float, days: Optional[int] = None) -> Dict:
    """Aggregate performance over all time, or the last `days` days.
    When a run epoch exists (risk_state.run_epoch_ts, set at a fresh start),
    only trades CLOSED after it count — the previous run's history stays in
    the table for comparison but does not blend into the current run's stats."""
    rows = conn.execute(
        "SELECT * FROM trades WHERE side='sell' AND pnl_usd IS NOT NULL "
        "ORDER BY closed_at ASC").fetchall()
    sells = [dict(r) for r in rows]
    from .db import get_risk
    epoch = get_risk(conn, "run_epoch_ts", 0.0)
    if epoch:
        sells = [s for s in sells if (s.get("closed_at") or 0) >= epoch]
    if days is not None:
        cutoff = time.time() - days * 86400
        sells = [s for s in sells if (s.get("closed_at") or 0) >= cutoff]

    pnls: List[float] = [s.get("pnl_usd") or 0.0 for s in sells]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    n = len(pnls)
    win_rate = (len(wins) / n) if n else None
    avg_win = (sum(wins) / len(wins)) if wins else 0.0
    avg_loss = (abs(sum(losses) / len(losses))) if losses else 0.0
    expectancy = (win_rate * avg_win - (1 - win_rate) * avg_loss) if n else 0.0
    gross_win, gross_loss = sum(wins), abs(sum(losses))
    if gross_loss > 0:
        profit_factor = gross_win / gross_loss
    else:
        profit_factor = float("inf") if gross_win > 0 else 0.0

    # equity curve from realized pnl -> max drawdown
    equity, peak, max_dd = starting_bankroll, starting_bankroll, 0.0
    for p in pnls:
        equity += p
        peak = max(peak, equity)
        if peak > 0:
            max_dd = max(max_dd, (peak - equity) / peak * 100.0)

    by_day: Dict[str, float] = {}
    for s in sells:
        d = time.strftime("%Y-%m-%d", time.gmtime(s.get("closed_at") or 0))
        by_day[d] = by_day.get(d, 0.0) + (s.get("pnl_usd") or 0.0)

    by_strategy: Dict[str, Dict] = {}
    for s in sells:
        k = s.get("strategy") or "-"
        e = by_strategy.setdefault(k, {"trades": 0, "wins": 0, "pnl": 0.0})
        e["trades"] += 1
        e["pnl"] += s.get("pnl_usd") or 0.0
        if (s.get("pnl_usd") or 0) > 0:
            e["wins"] += 1
    for e in by_strategy.values():
        e["win_rate"] = (e["wins"] / e["trades"]) if e["trades"] else 0.0

    open_n = conn.execute(
        "SELECT COUNT(*) FROM positions WHERE closed=0").fetchone()[0]
    unrealized = 0.0
    for r in conn.execute(
            "SELECT size_usd, entry_price, current_price, sold_fraction, "
            "realized_pnl FROM positions WHERE closed=0").fetchall():
        p = dict(r)
        entry = p.get("entry_price") or 0
        cur = p.get("current_price") or entry
        remaining = (p.get("size_usd") or 0) * (1 - (p.get("sold_fraction") or 0))
        if entry > 0:
            unrealized += p.get("realized_pnl") or 0.0
            unrealized += remaining * (cur / entry - 1)

    return {
        "starting_bankroll": starting_bankroll,
        "window_days": days,
        "closed_trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": win_rate,
        "avg_win_usd": avg_win,
        "avg_loss_usd": avg_loss,
        "expectancy_usd": expectancy,
        "profit_factor": profit_factor,
        "gross_win_usd": gross_win,
        "gross_loss_usd": gross_loss,
        "realized_pnl": sum(pnls),
        "unrealized_pnl": unrealized,
        "max_drawdown_pct": max_dd,
        "best_trade_usd": max(pnls) if pnls else 0.0,
        "worst_trade_usd": min(pnls) if pnls else 0.0,
        "open_positions": open_n,
        "by_day": [{"day": d, "pnl": p} for d, p in sorted(by_day.items())],
        "by_strategy": [{"strategy": k, **v} for k, v in by_strategy.items()],
    }
