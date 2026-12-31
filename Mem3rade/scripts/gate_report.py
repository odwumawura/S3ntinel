"""Gate report — S3ntinel gate.py law, instrumented for Mem3rade.

Reports whether the current run (since risk_state.run_epoch_ts, the fresh
start) is ELIGIBLE for a micro-live pilot:
  1. >= GATE_MIN_DAYS days of paper data in the run,
  2. GATE_TRADE_RANGE closed trades,
  3. positive expectancy AFTER the brutal cost stack, PF >= GATE_MIN_PF,
  4. separate WRITTEN owner approval (this tool NEVER enables anything —
     there is no live path here; instrumentation only).

Run:  python scripts/gate_report.py [--set-epoch] [--db PATH]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config          # noqa: E402
from src.db import get_conn, get_risk, set_risk   # noqa: E402

GATE_MIN_DAYS = 14
GATE_TRADE_RANGE = (50, 100)
GATE_MIN_PF = 1.15
VERDICT_MIN_TRADES = 30       # below this, day-14 = "keep running", not pass/fail


def rows(conn, sql, args=()):
    out = []
    for r in conn.execute(sql, args).fetchall():
        if isinstance(r, dict):
            if r and all(isinstance(v, str) and v == k for k, v in r.items()):
                continue                     # Turso header artifact
            out.append(r)
    return out


def main() -> None:
    load_config()
    conn = get_conn(None)

    epoch = get_risk(conn, "run_epoch_ts", 0.0)
    if "--set-epoch" in sys.argv and not epoch:
        epoch = time.time()
        set_risk(conn, "run_epoch_ts", epoch)
        print(f"run epoch SET to now ({time.strftime('%Y-%m-%d %H:%M UTC',
              time.gmtime(epoch))}) — the 14-day clock started")

    sells = rows(conn, """SELECT * FROM trades
                          WHERE side='sell' AND status='closed'
                          ORDER BY closed_at""")
    if epoch:
        sells = [s for s in sells if (s.get("closed_at") or 0) >= epoch]

    print("=" * 62)
    print(f"GATE REPORT — {time.strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 62)
    if not epoch:
        print("run epoch: NOT SET (whole-history evidence — set --set-epoch "
              "at a fresh start)")
    else:
        days = (time.time() - epoch) / 86400
        print(f"run epoch: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(epoch))} "
              f"({days:.1f} days — need >= {GATE_MIN_DAYS})")

    n = len(sells)
    pnls = [float(s.get("pnl_usd") or 0.0) for s in sells]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    gw, gl = sum(wins), abs(sum(losses))
    pf = (gw / gl) if gl > 0 else (float("inf") if gw > 0 else 0.0)
    expectancy = (sum(pnls) / n) if n else 0.0
    print(f"closed trades in run: {n} "
          f"(gate wants {GATE_TRADE_RANGE[0]}-{GATE_TRADE_RANGE[1]}, "
          f"verdict needs >= {VERDICT_MIN_TRADES})")
    if n:
        print(f"win rate: {len(wins)/n*100:.0f}% | gross win ${gw:,.2f} vs "
              f"gross loss ${gl:,.2f} | PF {pf:.2f} (gate >= {GATE_MIN_PF})")
        print(f"expectancy AFTER costs: ${expectancy:+.2f}/trade "
              f"({'POSITIVE' if expectancy > 0 else 'NEGATIVE'})")

    checks = {
        "epoch set": bool(epoch),
        "days in run": bool(epoch) and (time.time() - epoch) / 86400 >= GATE_MIN_DAYS,
        "trade count": n >= GATE_TRADE_RANGE[0],
        "expectancy > 0": n >= VERDICT_MIN_TRADES and expectancy > 0,
        "PF >= gate": n >= VERDICT_MIN_TRADES and pf >= GATE_MIN_PF,
    }
    print("-" * 62)
    for k, v in checks.items():
        print(f"  [{'x' if v else ' '}] {k}")
    eligible = all(checks.values())
    print("-" * 62)
    if eligible:
        print("VERDICT: the run is NUMERICALLY ELIGIBLE for the micro-live "
              "pilot. Pilot stays BLOCKED until the owner gives separate "
              "written approval (gate law — this tool enables nothing).")
    else:
        print(f"VERDICT: micro-live pilot BLOCKED "
              f"({len(checks) - sum(checks.values())}/{len(checks)} gate "
              f"criteria unmet). Paper continues.")


if __name__ == "__main__":
    main()
