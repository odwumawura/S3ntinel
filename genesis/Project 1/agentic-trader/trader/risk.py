from __future__ import annotations
from dataclasses import dataclass
from .config import Settings


@dataclass
class RiskDecision:
    approved: bool
    qty_usd: float
    reason: str


class RiskManager:
    """THE LAW. Hard rules checked on every order. The AI brain cannot override this class."""

    def __init__(self, settings: Settings):
        self.s = settings
        self.day_start_equity: float | None = None
        self.kill_switch = False
        self.current_day = None

    def check(self, equity: float, open_positions: int, price: float, atr: float,
              day=None) -> RiskDecision:
        # New calendar day -> fresh daily-loss budget, kill-switch resets.
        if day is not None and day != self.current_day:
            self.current_day = day
            self.day_start_equity = equity
            self.kill_switch = False
        if self.kill_switch:
            return RiskDecision(False, 0.0, "kill-switch active (daily loss limit hit earlier)")
        if self.day_start_equity is None:
            self.day_start_equity = equity
        daily_dd = (self.day_start_equity - equity) / self.day_start_equity * 100
        if daily_dd >= self.s.max_daily_loss_pct:
            self.kill_switch = True
            return RiskDecision(False, 0.0, f"daily loss limit hit ({daily_dd:.2f}%) — kill-switch ON")
        if open_positions >= self.s.max_open_positions:
            return RiskDecision(False, 0.0, f"max open positions ({self.s.max_open_positions}) reached")
        # Position sizing: risk risk_per_trade_pct% of equity, stop = 2x ATR away.
        risk_usd = equity * self.s.risk_per_trade_pct / 100.0
        stop_distance = max(2.0 * atr, price * 0.002)
        qty_usd = risk_usd / (stop_distance / price)
        qty_usd = min(qty_usd, equity * 0.95)  # never deploy >95% of equity in one position (spot-like cap)
        if qty_usd < 10:
            return RiskDecision(False, 0.0, f"position too small (${qty_usd:.2f}) — fees would eat it")
        return RiskDecision(True, float(qty_usd),
                            f"risk ${risk_usd:.2f} (1% rule), stop {stop_distance/price*100:.2f}% away, size ${qty_usd:.0f}")
