from __future__ import annotations
from dataclasses import dataclass, asdict
import json
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from s3ntinel.config import Settings, settings
from s3ntinel.risk.manager import RiskManager
from s3ntinel.strategies.base import Strategy


@dataclass
class BacktestTrade:
    entry_time: str
    exit_time: str
    side: str
    entry_price: float
    exit_price: float
    qty_usd: float
    pnl_usd: float
    pnl_pct: float
    pnl_r: float
    exit_reason: str
    duration_bars: int

    def to_dict(self):
        return asdict(self)


@dataclass
class BacktestResult:
    strategy_name: str
    initial_equity: float
    final_equity: float
    net_return_pct: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate_pct: float
    expectancy_usd: float
    expectancy_r: float
    profit_factor: float
    max_drawdown_pct: float
    sharpe_ratio: float
    trades: list[BacktestTrade]
    # M3 honesty metadata (defaults keep older constructions valid)
    cost_scenarios: dict | None = None
    out_of_sample: bool = True
    train_bars: int = 0
    test_bars: int = 0

    def to_dict(self):
        d = asdict(self)
        d["trades"] = [t.to_dict() for t in self.trades]
        return d


class EventBacktester:
    def __init__(self, s: Settings | None = None, risk: RiskManager | None = None):
        self.s = s or settings
        self.risk = risk or RiskManager(self.s)

    def run(self, df: pd.DataFrame, strategy: Strategy, split_ratio: float | None = None, test_fraction: float = 0.3) -> BacktestResult:
        """Out-of-sample only backtest (M3 honesty).

        Trades execute exclusively on the final chronological test slice.
        Strategy indicators are causal (rolling/shift), so signals are
        generated on the full frame and then sliced — no future data
        enters the test period, and the train period never trades.
        `split_ratio>=1.0` (pure in-sample) is rejected: full-sample
        results are selection bias, not evidence. Also attaches base vs
        2x-cost stress scenarios and appends a variant-log entry.
        """
        if split_ratio is not None:
            if split_ratio >= 1.0:
                raise ValueError(
                    "In-sample evaluation (split_ratio>=1.0) is disabled (M3): "
                    "use the default out-of-sample slice or split_ratio<1.0."
                )
            test_fraction = 1.0 - split_ratio
        if not (0.05 <= test_fraction <= 0.9):
            raise ValueError(f"test_fraction must be in [0.05, 0.9], got {test_fraction}")
        full = df.reset_index(drop=True)
        if len(full) < 50:
            raise ValueError(f"Need >= 50 bars for an honest out-of-sample test, got {len(full)}")
        split_idx = int(len(full) * (1.0 - test_fraction))
        signals_full = strategy.generate_signals(full)
        data = full.iloc[split_idx:].reset_index(drop=True)
        signals = signals_full.iloc[split_idx:].reset_index(drop=True)

        def _scenario(res: BacktestResult, fee: float, slip: float) -> dict:
            return {
                "fee_pct": round(fee, 4),
                "slippage_pct": round(slip, 4),
                "net_return_pct": res.net_return_pct,
                "expectancy_usd": res.expectancy_usd,
                "expectancy_r": res.expectancy_r,
                "total_trades": res.total_trades,
                "max_drawdown_pct": res.max_drawdown_pct,
            }

        base = self._simulate(data, signals, strategy.name, self.s.fee_pct, self.s.slippage_pct)
        stress = self._simulate(data, signals, strategy.name, self.s.fee_pct * 2.0, self.s.slippage_pct * 2.0)
        base.cost_scenarios = {
            "base": _scenario(base, self.s.fee_pct, self.s.slippage_pct),
            "stress_2x_costs": _scenario(stress, self.s.fee_pct * 2.0, self.s.slippage_pct * 2.0),
        }
        base.train_bars = split_idx
        base.test_bars = len(data)
        base.out_of_sample = True
        self._log_variant(strategy, test_fraction, base)
        return base

    def _log_variant(self, strategy: Strategy, test_fraction: float, result: BacktestResult) -> None:
        """Append one line per evaluated variant (selection-bias audit trail)."""
        try:
            self.s.output_dir.mkdir(parents=True, exist_ok=True)
            params = {
                k: v for k, v in vars(strategy).items()
                if v is None or isinstance(v, (str, int, float, bool))
            }
            entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "strategy": result.strategy_name,
                "params": params,
                "test_fraction": test_fraction,
                "fee_pct": self.s.fee_pct,
                "slippage_pct": self.s.slippage_pct,
                "out_of_sample": True,
                "train_bars": result.train_bars,
                "test_bars": result.test_bars,
                "total_trades": result.total_trades,
                "expectancy_usd": result.expectancy_usd,
                "expectancy_r": result.expectancy_r,
                "net_return_pct": result.net_return_pct,
            }
            with open(self.s.output_dir / "variant_log.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            print(f"[backtester] variant log skipped: {e}")

    def _simulate(self, data: pd.DataFrame, signals, strategy_name: str, fee_pct: float, slip_pct: float) -> BacktestResult:
        risk = RiskManager(self.s)
        trades: list[BacktestTrade] = []

        equity = self.s.initial_equity
        peak_equity = equity
        max_drawdown_pct = 0.0

        in_pos = False
        pos_side = 0
        entry_price = 0.0
        current_stop = 0.0
        qty_usd = 0.0
        initial_risk_usd = 0.0
        entry_bar = 0
        entry_time_str = ""

        fee_rate = fee_pct / 100.0
        slip_rate = slip_pct / 100.0

        # Cooldown guard: tracks the bar index when a trade exited to prevent instant re-entry churn
        last_exit_bar = -999

        for i in range(1, len(data)):
            row = data.iloc[i]
            prev_row = data.iloc[i - 1]
            dt_str = str(row.get("datetime", row.get("timestamp", i)))
            cal_day = row["datetime"].date() if "datetime" in row and hasattr(row["datetime"], "date") else None

            # Mark to market calendar day tracking for daily circuit breaker
            risk.on_bar_tick(cal_day, equity)

            # -------------------------------------------------------------
            # 1. Active Position Management: Check Trailing Stop & Exits
            # -------------------------------------------------------------
            if in_pos:
                stopped_out = False
                exit_price = 0.0

                if pos_side > 0:  # Long
                    if row["low"] <= current_stop:
                        stopped_out = True
                        # If gapped below stop on open, fill at open; otherwise fill at stop price
                        exit_price = min(row["open"], current_stop) * (1.0 - slip_rate)
                else:  # Short
                    if row["high"] >= current_stop:
                        stopped_out = True
                        exit_price = max(row["open"], current_stop) * (1.0 + slip_rate)

                if stopped_out:
                    # Exact Fee Accounting
                    entry_fee = qty_usd * fee_rate
                    exit_val = qty_usd * (exit_price / entry_price)
                    exit_fee = exit_val * fee_rate
                    gross_pnl = ((exit_price - entry_price) / entry_price * qty_usd) if pos_side > 0 else ((entry_price - exit_price) / entry_price * qty_usd)
                    net_pnl_usd = gross_pnl - entry_fee - exit_fee
                    net_pnl_pct = net_pnl_usd / qty_usd

                    pnl_r = net_pnl_usd / initial_risk_usd if initial_risk_usd > 0 else 0.0
                    equity += net_pnl_usd

                    trades.append(BacktestTrade(
                        entry_time=entry_time_str,
                        exit_time=dt_str,
                        side="LONG" if pos_side > 0 else "SHORT",
                        entry_price=round(entry_price, 2),
                        exit_price=round(exit_price, 2),
                        qty_usd=round(qty_usd, 2),
                        pnl_usd=round(net_pnl_usd, 2),
                        pnl_pct=round(net_pnl_pct * 100.0, 2),
                        pnl_r=round(pnl_r, 2),
                        exit_reason="stop_loss" if pnl_r <= 0 else "trailing_stop",
                        duration_bars=i - entry_bar,
                    ))
                    in_pos = False
                    last_exit_bar = i  # Mark exit bar to enforce cooldown

                else:
                    # Check Strategy Signal Exit
                    target_sig = signals.iloc[i - 1]
                    if target_sig != pos_side:
                        exit_price = row["open"] * (1.0 - slip_rate if pos_side > 0 else 1.0 + slip_rate)
                        entry_fee = qty_usd * fee_rate
                        exit_val = qty_usd * (exit_price / entry_price)
                        exit_fee = exit_val * fee_rate
                        gross_pnl = ((exit_price - entry_price) / entry_price * qty_usd) if pos_side > 0 else ((entry_price - exit_price) / entry_price * qty_usd)
                        net_pnl_usd = gross_pnl - entry_fee - exit_fee
                        net_pnl_pct = net_pnl_usd / qty_usd

                        pnl_r = net_pnl_usd / initial_risk_usd if initial_risk_usd > 0 else 0.0
                        equity += net_pnl_usd

                        trades.append(BacktestTrade(
                            entry_time=entry_time_str,
                            exit_time=dt_str,
                            side="LONG" if pos_side > 0 else "SHORT",
                            entry_price=round(entry_price, 2),
                            exit_price=round(exit_price, 2),
                            qty_usd=round(qty_usd, 2),
                            pnl_usd=round(net_pnl_usd, 2),
                            pnl_pct=round(net_pnl_pct * 100.0, 2),
                            pnl_r=round(pnl_r, 2),
                            exit_reason="signal_exit",
                            duration_bars=i - entry_bar,
                        ))
                        in_pos = False
                        last_exit_bar = i
                    else:
                        # Position survives: update dynamic trailing stop
                        current_stop = risk.update_trailing_stop(
                            entry_price=entry_price,
                            current_price=row["close"],
                            current_stop=current_stop,
                            atr=row["atr"],
                            signal=pos_side,
                        )

            # -------------------------------------------------------------
            # 2. Check New Trade Entry (executed at open of bar i)
            # -------------------------------------------------------------
            # Guard: Must not enter on the same bar that just exited
            target_signal = signals.iloc[i - 1]
            prev_sig = signals.iloc[i - 2] if i >= 2 else 0

            # Fresh signal trigger: requires signal != 0 AND (fresh transition or outside cooldown)
            is_fresh_trigger = (target_signal != 0) and (i > last_exit_bar + 1) and (target_signal != prev_sig or not in_pos)

            if not in_pos and target_signal != 0 and i > last_exit_bar and is_fresh_trigger:
                current_price = row["open"] * (1.0 + slip_rate if target_signal > 0 else 1.0 - slip_rate)
                atr_val = prev_row["atr"]

                decision = risk.check_entry(
                    equity=equity,
                    open_positions=0,
                    price=current_price,
                    atr=atr_val,
                    signal=target_signal,
                    calendar_day=cal_day,
                )

                if decision.approved:
                    in_pos = True
                    pos_side = target_signal
                    entry_price = current_price
                    current_stop = decision.stop_price
                    qty_usd = decision.qty_usd
                    initial_risk_usd = abs(entry_price - current_stop) / entry_price * qty_usd
                    entry_bar = i
                    entry_time_str = dt_str

                    # Check entry-bar stop loss breach (if intra-bar wick breached stop on entry bar)
                    entry_stopped = False
                    if pos_side > 0 and row["low"] <= current_stop:
                        entry_stopped = True
                        exit_price = current_stop * (1.0 - slip_rate)
                    elif pos_side < 0 and row["high"] >= current_stop:
                        entry_stopped = True
                        exit_price = current_stop * (1.0 + slip_rate)

                    if entry_stopped:
                        entry_fee = qty_usd * fee_rate
                        exit_val = qty_usd * (exit_price / entry_price)
                        exit_fee = exit_val * fee_rate
                        gross_pnl = ((exit_price - entry_price) / entry_price * qty_usd) if pos_side > 0 else ((entry_price - exit_price) / entry_price * qty_usd)
                        net_pnl_usd = gross_pnl - entry_fee - exit_fee
                        net_pnl_pct = net_pnl_usd / qty_usd
                        pnl_r = net_pnl_usd / initial_risk_usd if initial_risk_usd > 0 else 0.0
                        equity += net_pnl_usd

                        trades.append(BacktestTrade(
                            entry_time=entry_time_str,
                            exit_time=dt_str,
                            side="LONG" if pos_side > 0 else "SHORT",
                            entry_price=round(entry_price, 2),
                            exit_price=round(exit_price, 2),
                            qty_usd=round(qty_usd, 2),
                            pnl_usd=round(net_pnl_usd, 2),
                            pnl_pct=round(net_pnl_pct * 100.0, 2),
                            pnl_r=round(pnl_r, 2),
                            exit_reason="entry_bar_stop",
                            duration_bars=1,
                        ))
                        in_pos = False
                        last_exit_bar = i

            # Track peak equity & drawdown
            peak_equity = max(peak_equity, equity)
            dd = (peak_equity - equity) / peak_equity * 100.0
            max_drawdown_pct = max(max_drawdown_pct, dd)

        # Performance summary metrics
        total_trades = len(trades)
        wins = [t for t in trades if t.pnl_usd > 0]
        losses = [t for t in trades if t.pnl_usd <= 0]
        winning_trades = len(wins)
        losing_trades = len(losses)
        win_rate = (winning_trades / total_trades * 100.0) if total_trades > 0 else 0.0

        net_return_pct = (equity / self.s.initial_equity - 1.0) * 100.0
        expectancy_usd = (sum(t.pnl_usd for t in trades) / total_trades) if total_trades > 0 else 0.0
        expectancy_r = (sum(t.pnl_r for t in trades) / total_trades) if total_trades > 0 else 0.0

        gross_win_usd = sum(t.pnl_usd for t in wins)
        gross_loss_usd = abs(sum(t.pnl_usd for t in losses))
        profit_factor = (gross_win_usd / gross_loss_usd) if gross_loss_usd > 0 else (99.0 if gross_win_usd > 0 else 0.0)

        # Sharpe ratio estimate from trade returns
        trade_returns = [t.pnl_pct for t in trades]
        if len(trade_returns) > 1 and np.std(trade_returns) > 0:
            sharpe = float(np.mean(trade_returns) / np.std(trade_returns) * np.sqrt(len(trade_returns)))
        else:
            sharpe = 0.0

        return BacktestResult(
            strategy_name=strategy_name,
            initial_equity=round(self.s.initial_equity, 2),
            final_equity=round(equity, 2),
            net_return_pct=round(net_return_pct, 2),
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate_pct=round(win_rate, 1),
            expectancy_usd=round(expectancy_usd, 2),
            expectancy_r=round(expectancy_r, 2),
            profit_factor=round(profit_factor, 2),
            max_drawdown_pct=round(max_drawdown_pct, 2),
            sharpe_ratio=round(sharpe, 2),
            trades=trades,
        )
