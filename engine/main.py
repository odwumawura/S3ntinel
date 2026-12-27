from __future__ import annotations
import argparse
import sys
from pathlib import Path

# Add package root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from s3ntinel.alerts.dispatcher import AlertDispatcher
from s3ntinel.brain.analyst import AnalystAgent
from s3ntinel.brain.provider import get_llm_provider
from s3ntinel.config import settings
from s3ntinel.core.collectors import collect_all_evidence
from s3ntinel.core.market_data import MarketDataUnavailable, get_market_candles
from s3ntinel.core.radar import classify_regime, compute_signals, find_contradictions, format_briefing
from s3ntinel.execution.backtester import EventBacktester
from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.execution.paper import PaperEngine
from s3ntinel.risk.manager import RiskManager
from s3ntinel.strategies.breakout import MomentumBreakout
from s3ntinel.strategies.trend import TrendFollowing


def run_radar() -> tuple[dict, list, list, dict]:
    print("\n[radar] Ingesting 18 multi-dimensional market sources...")
    evidence = collect_all_evidence()

    print("[radar] Computing structural levels, volatility & base rates...")
    sig = compute_signals(evidence)

    print("[radar] Classifying regime & evaluating contradictions...")
    regime = classify_regime(sig)
    contradictions = find_contradictions(evidence, sig)

    briefing_text = format_briefing(sig, evidence, contradictions, regime)
    print("\n" + briefing_text)

    # Check alert rules
    print("\n[alerts] Evaluating threshold crossings & hysteresis...")
    dispatcher = AlertDispatcher()
    metrics = {
        "price": sig.get("price"),
        "above_200dma_pct": sig.get("above_200dma_pct"),
        "drawdown_pct": sig.get("drawdown_pct"),
    }
    # Inject funding & sentiment if available
    for e in evidence:
        if e.key == "derivative.funding" and isinstance(e.value, (int, float)):
            metrics["funding_pct"] = e.value
        elif e.key == "sentiment.fng" and isinstance(e.value, (int, float)):
            metrics["fng"] = e.value
        elif e.key == "macro.ust10y" and isinstance(e.value, (int, float)):
            metrics["ust10y"] = e.value

    fired = dispatcher.evaluate(metrics)
    if fired:
        print(f"\n⚠️  {len(fired)} ALERT(S) TRIGGERED:")
        for a in fired:
            print(f"   [{a['severity'].upper()}] {a['title']}: {a['message']}")
            if settings.telegram_bot_token and settings.telegram_chat_id:
                msg = f"<b>S3NTINEL ALERT [{a['severity'].upper()}]</b>\n<b>{a['title']}</b>\n{a['message']}"
                dispatcher.send_telegram(msg)
    else:
        print("   [status] All metrics inside normal bands or cooled down. No alerts fired.")

    return sig, evidence, contradictions, regime


def run_backtest(symbol: str = "BTCUSDT", timeframe: str = "1h", limit: int = 500) -> None:
    print(f"\n[backtest] Loading candles for {symbol} ({timeframe}, limit={limit})...")
    try:
        df = get_market_candles(symbol=symbol, timeframe=timeframe, limit=limit)
    except MarketDataUnavailable as e:
        print(f"[backtest] {e}")
        return
    print(f"[backtest] Loaded {len(df)} validated bars. Date range: {df['datetime'].iloc[0]} -> {df['datetime'].iloc[-1]}")

    strategies = [
        MomentumBreakout(lookback=20, volume_threshold=1.2),
        TrendFollowing(),
    ]

    backtester = EventBacktester(settings)
    results = []

    settings.output_dir.mkdir(parents=True, exist_ok=True)
    report_lines = [
        "# S3ntinel Strategy Lab — Backtest Report Card",
        f"**Symbol:** {symbol} | **Timeframe:** {timeframe} | **Candles:** {len(df)}",
        f"**Execution Convention:** Next-bar open | **Fees:** {settings.fee_pct}% | **Slippage:** {settings.slippage_pct}% (stress scenario: 2x costs)",
        "**Evaluation:** Out-of-sample only — trades execute on the final chronological test slice (train bars are warmup/selection only). In-sample evaluation is disabled (M3).",
        f"**Sizing:** 1% Risk Rule (sized by 2x ATR stop) | **Trailing Stop:** Breakeven @ +1.5R, 2.5x ATR trailing band",
        "",
        "| Strategy | Expectancy ($) | Expectancy (R) | Net Return | Trades | Win Rate | Profit Factor | Max DD | Sharpe |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    for strat in strategies:
        res = backtester.run(df, strat)
        results.append(res)
        report_lines.append(
            f"| **{res.strategy_name}** | ${res.expectancy_usd:+.2f} | {res.expectancy_r:+.2f}R | "
            f"{res.net_return_pct:+.2f}% | {res.total_trades} | {res.win_rate_pct:.1f}% ({res.winning_trades}/{res.total_trades}) | "
            f"{res.profit_factor:.2f} | {res.max_drawdown_pct:.2f}% | {res.sharpe_ratio:.2f} |"
        )

        # Export CSV of trades
        csv_path = settings.output_dir / f"trades_{res.strategy_name}.csv"
        trades_df = pd.DataFrame([t.to_dict() for t in res.trades])
        trades_df.to_csv(csv_path, index=False)

    for _res in results:
        _stress = (_res.cost_scenarios or {}).get("stress_2x_costs") if _res.cost_scenarios else None
        if _stress:
            report_lines.append(
                f"- {_res.strategy_name} stress (2x fees/slippage): expectancy ${_stress['expectancy_usd']:+.2f}/trade, net {_stress['net_return_pct']:+.2f}% over {_stress['total_trades']} OOS trades"
            )

    report_text = "\n".join(report_lines)
    report_path = settings.output_dir / "report.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report_text)

    print("\n" + report_text)
    print(f"\n[backtest] Report saved to: {report_path}")


def run_paper(symbol: str = "BTCUSDT", timeframe: str = "1h", limit: int = 500, contradictions: list[dict] | None = None) -> None:
    print(f"\n[paper] Running bar-by-bar paper engine for {symbol} ({timeframe})...")
    try:
        df = get_market_candles(symbol=symbol, timeframe=timeframe, limit=limit)
    except MarketDataUnavailable as e:
        print(f"[paper] {e}")
        return

    strategy = MomentumBreakout(lookback=20, volume_threshold=1.2)
    provider = get_llm_provider(settings)
    analyst = AnalystAgent(provider)
    journal = ExecutionJournal()
    engine = PaperEngine(strategy=strategy, analyst=analyst, journal=journal, s=settings)

    # Pre-generate strategy signals column
    df["signal"] = strategy.generate_signals(df)

    for i in range(1, len(df)):
        row = df.iloc[i]
        prev_row = df.iloc[i - 1]
        engine.process_bar(row, prev_row, contradictions=contradictions)

    print("\n" + "=" * 60)
    print("S3NTINEL PAPER RUN STATS")
    print("=" * 60)
    print(f"  Initial Equity:     ${settings.initial_equity:.2f}")
    print(f"  Final Equity:       ${engine.equity:.2f} ({(engine.equity/settings.initial_equity - 1)*100:+.2f}%)")
    for k, v in engine.stats.items():
        print(f"  {k:<20}: {v}")
    print(f"  Open Position:      {engine.position is not None}")
    print(f"  Journal Log:        {journal.path}")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="S3ntinel: Autonomous Multi-Source Trading Engine & Intelligence Desk")
    parser.add_argument("--mode", choices=["radar", "backtest", "paper", "serve", "all"], default="all",
                        help="Execution mode (default: all)")
    parser.add_argument("--symbol", default="BTCUSDT", help="Trading pair symbol (default: BTCUSDT)")
    parser.add_argument("--timeframe", default="1h", help="Candle timeframe (default: 1h)")
    parser.add_argument("--limit", type=int, default=500, help="Number of candles (default: 500)")
    args = parser.parse_args()

    if args.mode == "serve":
        from s3ntinel.api import start_api_server
        start_api_server()
        return

    contradictions = []
    if args.mode in ("radar", "all"):
        _, _, contradictions, _ = run_radar()

    if args.mode in ("backtest", "all"):
        run_backtest(symbol=args.symbol, timeframe=args.timeframe, limit=args.limit)

    if args.mode in ("paper", "all"):
        run_paper(symbol=args.symbol, timeframe=args.timeframe, limit=args.limit, contradictions=contradictions)


if __name__ == "__main__":
    import pandas as pd
    main()
