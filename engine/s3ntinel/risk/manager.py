from __future__ import annotations
import math
from dataclasses import dataclass
from datetime import date
from s3ntinel.config import Settings, settings


@dataclass
class RiskDecision:
    approved: bool
    qty_usd: float
    stop_price: float
    reason: str


class RiskManager:
    """
    THE LAW. Deterministic risk rules evaluated before any simulated or live order.
    The AI Brain cannot override this class.
    """

    def __init__(self, s: Settings | None = None):
        self.s = s or settings
        self.day_start_equity: float | None = None
        self.kill_switch: bool = False
        self.current_day: date | None = None

    def on_bar_tick(self, calendar_day: date | None, current_equity: float) -> bool:
        """
        Track start-of-day equity across multi-day holdings and enforce daily circuit breaker.
        Resets automatically at 00:00 UTC on a new calendar day.
        """
        if calendar_day is not None and calendar_day != self.current_day:
            self.current_day = calendar_day
            self.day_start_equity = current_equity
            self.kill_switch = False

        if self.day_start_equity is None:
            self.day_start_equity = current_equity

        # Daily loss limit check
        daily_dd_pct = (self.day_start_equity - current_equity) / self.day_start_equity * 100.0
        if daily_dd_pct >= self.s.max_daily_loss_pct:
            self.kill_switch = True

        return self.kill_switch

    def check_entry(
        self,
        equity: float,
        open_positions: int,
        price: float,
        atr: float,
        signal: int,
        calendar_day: date | None = None,
        custom_risk_pct: float | None = None,
        current_exposure_usd: float = 0.0,
    ) -> RiskDecision:
        # Enforce daily circuit breaker check
        self.on_bar_tick(calendar_day, equity)

        if self.kill_switch:
            return RiskDecision(False, 0.0, 0.0, "kill-switch active (daily loss limit hit earlier)")

        # Enforce spot-only check (no unbacked shorting)
        if self.s.spot_only and signal < 0:
            return RiskDecision(False, 0.0, 0.0, "shorting rejected (spot-only mode active: capital preserved in USDT)")

        # Check maximum open position slot
        if open_positions >= self.s.max_open_positions:
            return RiskDecision(False, 0.0, 0.0, f"max open positions reached ({open_positions}/{self.s.max_open_positions})")

        # Multi-Asset Exposure Ceiling: Sum of all open trades cannot exceed max_system_exposure_pct (e.g. 20%)
        max_system_exposure_usd = equity * (self.s.max_system_exposure_pct / 100.0)
        remaining_exposure_usd = max(0.0, max_system_exposure_usd - current_exposure_usd)

        if remaining_exposure_usd < self.s.min_notional_usd:
            return RiskDecision(False, 0.0, 0.0, f"portfolio exposure ceiling reached (deployed: ${current_exposure_usd:.2f}, limit: ${max_system_exposure_usd:.2f})")

        # NaN Sanitization for ATR
        if atr is None or math.isnan(atr) or atr <= 0:
            atr = price * 0.015  # 1.5% fallback ATR proxy

        # Sizing by trader-chosen risk percentage (e.g. 0.5% to 2.0%)
        user_risk_pct = custom_risk_pct if custom_risk_pct is not None else self.s.risk_per_trade_pct
        risk_usd = equity * (user_risk_pct / 100.0)
        stop_dist = max(self.s.initial_stop_atr_mult * atr, price * 0.002)

        stop_price = price - stop_dist if signal > 0 else price + stop_dist
        pct_distance = stop_dist / price
        qty_usd = risk_usd / pct_distance

        # Clamped to remaining exposure budget across active basket
        qty_usd = min(qty_usd, remaining_exposure_usd)

        # Min notional check (e.g. $5 minimum order on Binance/Bitget)
        if qty_usd < self.s.min_notional_usd:
            return RiskDecision(False, 0.0, 0.0, f"position too small (${qty_usd:.2f} < ${self.s.min_notional_usd}) — fee drag would dominate")

        return RiskDecision(
            approved=True,
            qty_usd=float(qty_usd),
            stop_price=float(stop_price),
            reason=f"trader risk {user_risk_pct:.1f}% (${risk_usd:.2f}), stop at ${stop_price:,.2f} ({pct_distance*100:.2f}% away), size ${qty_usd:.1f} (basket budget: ${remaining_exposure_usd:.1f} remaining of ${max_system_exposure_usd:.1f})"
        )

    def update_trailing_stop(
        self,
        entry_price: float,
        current_price: float,
        current_stop: float,
        atr: float,
        signal: int,
    ) -> float:
        """
        Dynamic asymmetric trailing stop logic:
        1. If price moves in favor by >= breakeven_r_mult * initial_risk, lock stop to breakeven + fees.
        2. Ratchet stop upward with trailing_atr_mult * ATR band.
        Stop price can never loosen against the position.
        """
        if atr is None or math.isnan(atr) or atr <= 0:
            atr = current_price * 0.015

        initial_risk = abs(entry_price - current_stop)
        if signal > 0:  # Long
            # Breakeven Shield
            if current_price >= entry_price + (self.s.breakeven_r_mult * initial_risk):
                be_price = entry_price * (1.0 + (self.s.fee_pct * 2.0 / 100.0))  # entry + round-trip fee
                current_stop = max(current_stop, be_price)

            # Volatility Trailing Ratchet
            trailing_level = current_price - (self.s.trailing_atr_mult * atr)
            return max(current_stop, trailing_level)
        else:  # Short (for futures mode if enabled)
            if current_price <= entry_price - (self.s.breakeven_r_mult * initial_risk):
                be_price = entry_price * (1.0 - (self.s.fee_pct * 2.0 / 100.0))
                current_stop = min(current_stop, be_price)

            trailing_level = current_price + (self.s.trailing_atr_mult * atr)
            return min(current_stop, trailing_level)
