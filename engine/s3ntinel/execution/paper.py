from __future__ import annotations
from dataclasses import dataclass
import pandas as pd
from s3ntinel.brain.analyst import AnalystAgent
from s3ntinel.brain.reviewer import run_shadow_review
from s3ntinel.config import Settings, settings
from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.risk.manager import RiskManager
from s3ntinel.strategies.base import Strategy


@dataclass
class PaperPosition:
    strategy: str
    side: int  # 1 = Long, -1 = Short
    entry_price: float
    current_stop: float
    qty_usd: float
    initial_risk_usd: float
    entry_time: str
    highest_price: float
    lowest_price: float


class PaperEngine:
    def __init__(
        self,
        strategy: Strategy,
        analyst: AnalystAgent,
        risk: RiskManager | None = None,
        journal: ExecutionJournal | None = None,
        s: Settings | None = None,
    ):
        self.strategy = strategy
        self.analyst = analyst
        self.s = s or settings
        self.risk = risk or RiskManager(self.s)
        self.journal = journal or ExecutionJournal()

        self.equity = self.s.initial_equity
        self.position: PaperPosition | None = None
        self.last_exit_time: str = ""
        self.stats = {
            "proposed_signals": 0,
            "approved_by_brain": 0,
            "vetoed_by_brain": 0,
            "blocked_by_risk": 0,
            "executed_entries": 0,
            "closed_trades": 0,
        }

    def process_bar(self, row: pd.Series, prev_row: pd.Series, contradictions: list[dict] | None = None) -> None:
        dt_str = str(row.get("datetime", row.get("timestamp", "")))
        cal_day = row["datetime"].date() if "datetime" in row and hasattr(row["datetime"], "date") else None
        close_p = float(row["close"])
        atr_val = float(row.get("atr", close_p * 0.015))
        regime = str(row.get("regime", "range"))
        fee_rate = self.s.fee_pct / 100.0
        slip_rate = self.s.slippage_pct / 100.0

        # Mark to market daily circuit breaker check on every bar tick
        self.risk.on_bar_tick(cal_day, self.equity)

        # -------------------------------------------------------------
        # 1. Manage Active Position (Check Trailing Stop Breach)
        # -------------------------------------------------------------
        if self.position is not None:
            pos = self.position
            stopped_out = False
            exit_price = 0.0

            if pos.side > 0:  # Long
                pos.highest_price = max(pos.highest_price, float(row["high"]))
                if float(row["low"]) <= pos.current_stop:
                    stopped_out = True
                    exit_price = min(float(row["open"]), pos.current_stop) * (1.0 - slip_rate)
            else:  # Short (futures only)
                pos.lowest_price = min(pos.lowest_price, float(row["low"]))
                if float(row["high"]) >= pos.current_stop:
                    stopped_out = True
                    exit_price = max(float(row["open"]), pos.current_stop) * (1.0 + slip_rate)

            if stopped_out:
                entry_fee = pos.qty_usd * fee_rate
                exit_val = pos.qty_usd * (exit_price / pos.entry_price)
                exit_fee = exit_val * fee_rate
                gross_pnl = ((exit_price - pos.entry_price) / pos.entry_price * pos.qty_usd) if pos.side > 0 else ((pos.entry_price - exit_price) / pos.entry_price * pos.qty_usd)
                net_pnl_usd = gross_pnl - entry_fee - exit_fee
                pnl_r = net_pnl_usd / pos.initial_risk_usd if pos.initial_risk_usd > 0 else 0.0

                self.equity += net_pnl_usd
                self.stats["closed_trades"] += 1
                self.last_exit_time = dt_str

                self.journal.log("POSITION_CLOSED", {
                    "strategy": pos.strategy,
                    "side": "LONG" if pos.side > 0 else "SHORT",
                    "entry_price": pos.entry_price,
                    "exit_price": exit_price,
                    "exit_reason": "stop_loss" if pnl_r <= 0 else "trailing_stop",
                    "pnl_usd": round(net_pnl_usd, 2),
                    "pnl_r": round(pnl_r, 2),
                    "new_equity": round(self.equity, 2),
                    "exit_time": dt_str,
                })
                self.position = None
            else:
                # Update Trailing Stop
                old_stop = pos.current_stop
                pos.current_stop = self.risk.update_trailing_stop(
                    entry_price=pos.entry_price,
                    current_price=close_p,
                    current_stop=pos.current_stop,
                    atr=atr_val,
                    signal=pos.side,
                )
                if pos.current_stop != old_stop:
                    self.journal.log("TRAILING_STOP_RATCHET", {
                        "strategy": pos.strategy,
                        "old_stop": round(old_stop, 2),
                        "new_stop": round(pos.current_stop, 2),
                        "current_price": round(close_p, 2),
                        "time": dt_str,
                    })

        # -------------------------------------------------------------
        # 2. Check for New Signal (only if flat and not on same exit bar)
        # -------------------------------------------------------------
        if self.position is None and dt_str != self.last_exit_time:
            target_signal = int(row.get("signal", 0))

            # Enforce spot-only filter at engine level: ignore short requests on spot accounts
            if self.s.spot_only and target_signal < 0:
                target_signal = 0

            if target_signal != 0:
                self.stats["proposed_signals"] += 1
                candle_stats = {
                    "close": close_p,
                    "rsi": row.get("rsi", 50.0),
                    "zscore": row.get("zscore", 0.0),
                    "vol_spike": row.get("vol_spike", 1.0),
                }

                # Step 1: Brain Review (Analyst Gate)
                brain_dec = self.analyst.review(
                    strategy=self.strategy.name,
                    signal=target_signal,
                    regime=regime,
                    candle_stats=candle_stats,
                    contradictions=contradictions,
                )

                self.journal.log("BRAIN_REVIEW", brain_dec.to_dict())

                if brain_dec.decision == "APPROVE":
                    self.stats["approved_by_brain"] += 1

                    # S1 shadow Reviewer (vision §12): journaled
                    # evidence only; never gates this entry path.
                    try:
                        _shadow = run_shadow_review(
                            self.analyst.provider,
                            strategy=self.strategy.name,
                            signal=target_signal,
                            regime=regime,
                            candle_stats=candle_stats,
                            contradictions=contradictions,
                            fused_decision=brain_dec.decision,
                            fused_confidence=brain_dec.confidence,
                        )
                        if _shadow is not None:
                            self.journal.log("REVIEWER_SHADOW", _shadow)
                    except Exception:
                        pass

                    # Step 2: Risk Manager Gate
                    risk_dec = self.risk.check_entry(
                        equity=self.equity,
                        open_positions=0,
                        price=close_p,
                        atr=atr_val,
                        signal=target_signal,
                        calendar_day=cal_day,
                    )

                    if risk_dec.approved:
                        self.stats["executed_entries"] += 1
                        entry_p = close_p * (1.0 + slip_rate if target_signal > 0 else 1.0 - slip_rate)
                        initial_risk = abs(entry_p - risk_dec.stop_price) / entry_p * risk_dec.qty_usd

                        self.position = PaperPosition(
                            strategy=self.strategy.name,
                            side=target_signal,
                            entry_price=entry_p,
                            current_stop=risk_dec.stop_price,
                            qty_usd=risk_dec.qty_usd,
                            initial_risk_usd=initial_risk,
                            entry_time=dt_str,
                            highest_price=entry_p,
                            lowest_price=entry_p,
                        )

                        self.journal.log("POSITION_OPENED", {
                            "strategy": self.strategy.name,
                            "side": "LONG" if target_signal > 0 else "SHORT",
                            "entry_price": round(entry_p, 2),
                            "stop_price": round(risk_dec.stop_price, 2),
                            "qty_usd": round(risk_dec.qty_usd, 2),
                            "risk_reason": risk_dec.reason,
                            "time": dt_str,
                        })
                    else:
                        self.stats["blocked_by_risk"] += 1
                        self.journal.log("RISK_BLOCKED", {"reason": risk_dec.reason, "time": dt_str})
                else:
                    self.stats["vetoed_by_brain"] += 1
