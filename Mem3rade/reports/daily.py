#!/usr/bin/env python3
"""Paper-performance report — the "paper-week digest".

Usage:
  python reports/daily.py                 # last 1 day + all-time, printed
  python reports/daily.py --days 7        # last 7 days window
  python reports/daily.py --send          # also push to Telegram (if set up)

Reads only the bot DB (never calls exchanges). Safe to run while the bot
loop is live (WAL sqlite).
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config  # noqa: E402
from src.db import get_conn, get_risk  # noqa: E402
from src.log import logger  # noqa: E402
from src.stats import compute  # noqa: E402


def fmt_money(x: float) -> str:
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.2f}"


def build_text(cfg, all_stats: dict, win_stats: dict, risk_lines: list) -> str:
    w = win_stats
    a = all_stats
    lines = ["PAPER PERFORMANCE REPORT", "=" * 52]

    lines.append(f"\n[window: last {w['window_days']} day(s)]")
    if w["closed_trades"]:
        lines.append(
            f"trades {w['closed_trades']}  wins {w['wins']}  losses {w['losses']}"
            f"  win rate {w['win_rate']*100:.0f}%"
            f"  pnl {fmt_money(w['realized_pnl'])}")
        lines.append(f"expectancy/trade {fmt_money(w['expectancy_usd'])}"
                     f"  best {fmt_money(w['best_trade_usd'])}"
                     f"  worst {fmt_money(w['worst_trade_usd'])}")
    else:
        lines.append("no closed trades in this window")

    lines.append("\n[all-time]")
    if a["closed_trades"]:
        pf = a["profit_factor"]
        pf_s = "inf" if pf == float("inf") else f"{pf:.2f}"
        lines.append(
            f"trades {a['closed_trades']}  win rate {a['win_rate']*100:.0f}%"
            f"  profit factor {pf_s}")
        lines.append(
            f"realized {fmt_money(a['realized_pnl'])}"
            f"  unrealized {fmt_money(a['unrealized_pnl'])}"
            f"  expectancy {fmt_money(a['expectancy_usd'])}/trade")
        lines.append(
            f"avg win {fmt_money(a['avg_win_usd'])}"
            f"  avg loss {fmt_money(a['avg_loss_usd'])}"
            f"  max drawdown {a['max_drawdown_pct']:.1f}%")
        lines.append(
            f"bankroll: {fmt_money(a['starting_bankroll'])} -> "
            f"{fmt_money(a['starting_bankroll'] + a['realized_pnl'])}")
    else:
        lines.append("no closed trades yet")
    lines.append(f"open positions: {a['open_positions']}")

    if a["by_strategy"]:
        lines.append("\n[by strategy]")
        lines.append(f"{'strategy':<16}{'trades':>7}{'win%':>7}{'pnl':>12}")
        for s in a["by_strategy"]:
            lines.append(f"{s['strategy']:<16}{s['trades']:>7}"
                         f"{s['win_rate']*100:>6.0f}%"
                         f"{fmt_money(s['pnl']):>12}")

    if a["by_day"]:
        lines.append("\n[pnl by day]")
        for d in a["by_day"][-7:]:
            lines.append(f"  {d['day']}  {fmt_money(d['pnl'])}")

    if risk_lines:
        lines.append("\n[risk state]")
        lines += [f"  {x}" for x in risk_lines]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="paper performance report")
    ap.add_argument("--days", type=int, default=1,
                    help="window size in days (default 1)")
    ap.add_argument("--send", action="store_true",
                    help="also send to Telegram if configured")
    ap.add_argument("--db", default=None, help="override DB path")
    args = ap.parse_args()

    cfg = load_config()
    conn = get_conn(args.db) if args.db else get_conn()
    starting = float(cfg.get("risk", "starting_bankroll_usd", default=1000))

    all_stats = compute(conn, starting)
    win_stats = compute(conn, starting, days=args.days)

    streak = int(get_risk(conn, "loss_streak", 0))
    cooldown = get_risk(conn, "cooldown_until", 0.0)
    kill = get_risk(conn, "kill_switch_tripped", 0.0)
    import time as _t
    risk_lines = [
        f"loss streak: {streak}",
        "cooldown: active" if cooldown > _t.time() else "cooldown: none",
        f"kill switch: {'TRIPPED' if kill > 0.5 else 'clear'}",
    ]

    text = build_text(cfg, all_stats, win_stats, risk_lines)
    print(text)

    if args.send:
        from src.notify.telegram import Notifier
        n = Notifier(cfg)
        if n.enabled:
            n.send("<pre>" + text.replace("&", "&amp;")
                   .replace("<", "&lt;").replace(">", "&gt;") + "</pre>")
            logger.info("report sent to Telegram")
        else:
            logger.warning("--send requested but Telegram not configured")


if __name__ == "__main__":
    main()
