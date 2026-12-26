from __future__ import annotations
import numpy as np
import pandas as pd
from .config import Settings
from .strategies import Strategy


def run_backtest(df: pd.DataFrame, strategy: Strategy, s: Settings) -> dict:
    """Event-style backtest: enter/exit on signal change, executed at next bar open,
    with fees + slippage on both sides. Long/short (futures-style PnL on notional)."""
    d = df.reset_index(drop=True).copy()
    d["signal"] = strategy.signals(d).fillna(0).astype(int)
    equity = s.starting_equity
    curve, trades = [equity], []
    pos, entry_px, entry_i, qty_usd = 0, 0.0, 0, 0.0

    def exec_price(px, side):  # side: +1 buy, -1 sell; slippage always hurts
        return px * (1 + side * s.slippage_pct / 100)

    for i in range(1, len(d)):
        target = int(d["signal"].iloc[i - 1])  # decide on prev bar, execute at this open (no lookahead)
        px_open = float(d["open"].iloc[i])
        if pos != 0 and target != pos:  # close
            exit_px = exec_price(px_open, -pos)
            gross = pos * (exit_px - entry_px) / entry_px * qty_usd
            fees = qty_usd * s.fee_pct / 100 * 2
            pnl = gross - fees
            equity += pnl
            trades.append({"strategy": strategy.name, "dir": pos, "entry": entry_px,
                           "exit": exit_px, "bars": i - entry_i, "pnl": round(pnl, 2),
                           "win": pnl > 0})
            pos = 0
        if pos == 0 and target != 0:  # open, size by 1%-risk rule w/ 2*ATR stop
            atr = float(d["atr"].iloc[i - 1])
            risk_usd = equity * s.risk_per_trade_pct / 100
            stop_dist = max(2 * atr, px_open * 0.002)
            qty_usd = min(risk_usd / (stop_dist / px_open), equity * 0.95)
            if qty_usd >= 10:
                pos, entry_i = target, i
                entry_px = exec_price(px_open, target)
        # mark-to-market
        if pos != 0:
            curve.append(equity + pos * (float(d["close"].iloc[i]) - entry_px) / entry_px * qty_usd)
        else:
            curve.append(equity)

    curve = pd.Series(curve[: len(d)])
    dd = (curve / curve.cummax() - 1).min() * 100
    rets = curve.pct_change().dropna()
    sharpe = (rets.mean() / rets.std() * np.sqrt(24 * 365)) if rets.std() > 0 else 0.0
    wins = [t for t in trades if t["win"]]
    losses = [t for t in trades if not t["win"]]
    expectancy = (np.mean([t["pnl"] for t in trades]) if trades else 0.0)
    fees_total = sum(t["pnl"] for t in trades)  # pnl already net; keep trades count for fee awareness in report
    return {"strategy": strategy.name, "description": strategy.description,
            "final_equity": round(float(curve.iloc[-1]), 2),
            "total_return_pct": round((curve.iloc[-1] / s.starting_equity - 1) * 100, 2),
            "trades": len(trades), "win_rate_pct": round(len(wins) / len(trades) * 100, 1) if trades else 0.0,
            "expectancy_usd": round(float(expectancy), 2),
            "avg_win": round(float(np.mean([t['pnl'] for t in wins])), 2) if wins else 0.0,
            "avg_loss": round(float(np.mean([t['pnl'] for t in losses])), 2) if losses else 0.0,
            "max_drawdown_pct": round(float(dd), 2), "sharpe": round(float(sharpe), 2),
            "trades_detail": trades, "curve": curve}
