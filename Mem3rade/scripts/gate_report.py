"""Gate report — S3ntinel gate.py law, instrumented for Mem3rade.

Reports whether the ledger is ELIGIBLE for a micro-live pilot:
  1. an epoch of honest accounting (set when the cost model changed —
     pre-epoch evidence is not like-for-like with post-costs fills),
  2. >= GATE_MIN_DAYS days of paper data in the epoch,
  3. GATE_TRADE_RANGE closed trades, positive expectancy AFTER the brutal
     cost stack, PF >= 1.15 trailing,
  4. separate WRITTEN owner approval (this tool NEVER enables anything —
     there is no live path here; instrumentation only).

Run:  python scripts/gate_report.py [--set-epoch] [--db PATH]
Env:  BOT_TRIAL_MODE=1 reports the TRIAL ledger (trial:-prefixed state).
"""
import os
import sys
import time
import statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config          # noqa: E402
from src.db import get_conn, get_risk, set_risk, active_mode   # noqa: E402
from src.stats import compute               # noqa: E402

GATE_MIN_DAYS = 14
GATE_TRADE_RANGE = (50, 100)
GATE_MIN_PF = 1.15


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
    mode = active_mode()
    conn = get_conn(None)
    label = "TRIAL ($100 ledger)" if mode == "trial" else "CONTROL ($1k paper)"

    epoch = get_risk(conn, "cost_epoch_ts", 0.0)
    if "--set-epoch" in sys.argv and not epoch:
        epoch = time.time()
        set_risk(conn, "cost_epoch_ts", epoch)
        print(f"epoch SET to now ({time.strftime('%Y-%m-%d %H:%M UTC',
              time.gmtime(epoch))}) — honest-accounting clock started")

    sells = rows(conn, """SELECT * FROM trades
                          WHERE side='sell' AND status='closed' AND mode=?
                          ORDER BY closed_at""", (mode,))
    if epoch:
        sells = [s for s in sells if (s.get("closed_at") or 0) >= epoch]

    print("=" * 62)
    print(f"GATE REPORT — {label} — {time.strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 62)
    if not epoch:
        print("epoch: NOT SET (whole-ledger evidence — set --set-epoch once "
              "the brutal cost stack is live)")
    else:
        days = (time.time() - epoch) / 86400
        print(f"epoch: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(epoch))} "
              f"({days:.1f} days — need >= {GATE_MIN_DAYS})")

    n = len(sells)
    pnls = [float(s.get("pnl_usd") or 0.0) for s in sells]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    gw, gl = sum(wins), abs(sum(losses))
    pf = (gw / gl) if gl > 0 else (float("inf") if gw > 0 else 0.0)
    expectancy = (sum(pnls) / n) if n else 0.0
    print(f"closed trades in epoch: {n} "
          f"(gate wants {GATE_TRADE_RANGE[0]}-{GATE_TRADE_RANGE[1]})")
    if n:
        print(f"win rate: {len(wins)/n*100:.0f}% | gross win ${gw:,.2f} vs "
              f"gross loss ${gl:,.2f} | PF {pf:.2f} (gate >= {GATE_MIN_PF})")
        print(f"expectancy AFTER costs: ${expectancy:+.2f}/trade "
              f"({'POSITIVE' if expectancy > 0 else 'NEGATIVE'})")
        t30 = pnls[-30:]
        w30 = [p for p in t30 if p > 0]
        l30 = [p for p in t30 if p < 0]
        pf30 = ((sum(w30) / abs(sum(l30))) if l30
                else (float("inf") if w30 else 0.0))
        print(f"trailing-30: {len(w30)}W/{len(l30)}L PF {pf30:.2f} "
              f"net ${sum(t30):+,.2f}")

    checks = {
        "epoch set": bool(epoch),
        "days in epoch": bool(epoch) and epoch is not None and
            (time.time() - epoch) / 86400 >= GATE_MIN_DAYS,
        "trade count": GATE_TRADE_RANGE[0] <= n <= GATE_TRADE_RANGE[1]
            if n >= GATE_TRADE_RANGE[0] else False,
        "expectancy > 0": expectancy > 0,
        "PF >= gate": pf >= GATE_MIN_PF,
    }
    print("-" * 62)
    for k, v in checks.items():
        print(f"  [{'x' if v else ' '}] {k}")
    eligible = all(checks.values())
    print("-" * 62)
    if eligible:
        print(f"VERDICT: {label} is NUMERICALLY ELIGIBLE for the micro-live "
              "pilot. Pilot stays BLOCKED until the owner gives separate "
              "written approval (gate law — this tool enables nothing).")
    else:
        print(f"VERDICT: micro-live pilot BLOCKED ({len(checks) - sum(checks.values())}"
              f"/{len(checks)} gate criteria unmet). Paper continues.")


if __name__ == "__main__":
    main()
