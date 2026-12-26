#!/usr/bin/env python3
"""Agentic Trader — Phase 1 demo: Edge Lab backtests + AI-brain paper trading + scanner.

Usage:
  python3 main.py            # full demo run (real Binance data if reachable, else synthetic)
  LLM_PROVIDER=deepseek LLM_API_KEY=... python3 main.py   # with the real DeepSeek brain
"""
import os
import pandas as pd

from trader.config import Settings
from trader.data import fetch_binance, add_indicators
from trader.strategies import ALL_STRATEGIES
from trader.backtester import run_backtest
from trader.brain.provider import make_provider
from trader.brain.agent import AnalystAgent
from trader.paper import run_paper
from trader.scanner import scan_opportunities

OUT = os.path.join(os.path.dirname(__file__), "outputs")
os.makedirs(OUT, exist_ok=True)


def main():
    s = Settings.from_env()
    print(f"=== AGENTIC TRADER v0.1 | {s.symbol} {s.interval} | equity ${s.starting_equity} "
          f"| risk/trade {s.risk_per_trade_pct}% ===")

    df = add_indicators(fetch_binance(s.symbol, s.interval, limit=1000))
    print(f"[data] {len(df)} indicator-ready candles, {df['time'].iloc[0]} -> {df['time'].iloc[-1]}")

    # ---------- 1) EDGE LAB: backtest every strategy ----------
    print("\n--- STRATEGY REPORT CARD (backtest, fees+slippage included) ---")
    rows = []
    for strat in ALL_STRATEGIES:
        r = run_backtest(df, strat, s)
        rows.append({k: r[k] for k in ["strategy", "total_return_pct", "trades", "win_rate_pct",
                                       "expectancy_usd", "avg_win", "avg_loss", "max_drawdown_pct", "sharpe"]})
        pd.DataFrame(r["trades_detail"]).to_csv(os.path.join(OUT, f"trades_{strat.name}.csv"), index=False)
    report = pd.DataFrame(rows)
    print(report.to_string(index=False))
    print("\nRead it like a pro: expectancy > 0 after fees is the ONLY green light that matters.")

    # ---------- 2) AGENTIC PAPER TRADING: brain + risk law ----------
    print("\n--- AGENTIC PAPER TRADING (strategies propose -> AI reviews -> risk law decides) ---")
    agent = AnalystAgent(make_provider(s))
    allowed = {r["strategy"] for _, r in report.iterrows() if r["expectancy_usd"] > 0}
    print(f"[gate] strategies allowed into paper trading (expectancy > 0): {sorted(allowed) or 'NONE'}")
    paper = run_paper(df, agent, s, os.path.join(OUT, "journal.jsonl"), allowed_strategies=allowed)
    print(paper)

    # ---------- 3) SCANNER ----------
    print("\n--- TOP OPPORTUNITY BARS (scanner v1) ---")
    print(scan_opportunities(df).to_string(index=False))

    # ---------- Save summary ----------
    with open(os.path.join(OUT, "report.md"), "w") as f:
        f.write(f"# Agentic Trader — Run Report\n\nSymbol {s.symbol} {s.interval}, "
                f"{len(df)} candles, brain={s.llm_provider}/{s.llm_model}\n\n")
        cols = list(report.columns)
        md = "| " + " | ".join(cols) + " |\n| " + " | ".join("---" for _ in cols) + " |\n"
        md += "\n".join("| " + " | ".join(str(v) for v in row) + " |"
                        for row in report.itertuples(index=False))
        f.write("## Strategy Report Card\n\n" + md + "\n\n")
        f.write(f"## Paper Trading (agentic)\n\n```\n{paper}\n```\n")
    print(f"\n[done] trades + journal + report.md written to {OUT}/")


if __name__ == "__main__":
    main()
