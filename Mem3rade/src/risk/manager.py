"""Risk manager — the discipline that makes a low win rate profitable.

Every entry must pass `can_enter()`; every closed trade must flow through
`record_close()` so the loss-streak / daily-loss / kill-switch state stays
honest. Position sizing derives from the stop-loss distance so each trade
risks exactly `risk_per_trade_pct` of bankroll:

    size = (bankroll * risk%) / (stop distance %)
    then capped by max_position_pct.

State (daily pnl, peak bankroll, streaks, cooldowns) persists in SQLite.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ..config import Config
from ..db import get_conn, get_open_positions, get_risk, set_risk
from ..log import logger


@dataclass
class RiskDecision:
    allowed: bool
    reason: str = ""
    details: Dict = field(default_factory=dict)


class RiskManager:
    def __init__(self, config: Config, conn):
        self.config = config
        self.conn = conn
        r = config.get("risk", default={})
        self.risk_per_trade = float(r.get("risk_per_trade_pct", 1.5))
        self.max_open = int(r.get("max_open_positions", 6))
        self.max_position_pct = float(r.get("max_position_pct", 5.0))
        self.daily_loss_limit = float(r.get("daily_loss_limit_pct", 8.0))
        self.kill_switch = float(r.get("kill_switch_drawdown_pct", 25.0))
        self.loss_streak_n = int(r.get("loss_streak_cooldown", 5))
        self.loss_streak_minutes = float(r.get("loss_streak_cooldown_minutes", 120))
        self.reentry_hours = float(r.get("token_reentry_cooldown_hours", 24))
        self.fee_reserve_pct = float(r.get("fee_reserve_pct", 5.0))
        self.max_roundtrip_cost = float(r.get("max_roundtrip_cost_pct", 14.0))

    # ---------------- state helpers ---------------- #
    def _get(self, key: str, default: float = 0.0) -> float:
        return get_risk(self.conn, key, default)

    def _set(self, key: str, value: float) -> None:
        set_risk(self.conn, key, value)

    def bankroll(self, starting: float) -> float:
        """Current bankroll = starting + realized pnl (open positions excluded)."""
        return starting + self._get("realized_pnl", 0.0)

    def peak_bankroll(self, starting: float) -> float:
        return max(self._get("peak_bankroll", starting), self.bankroll(starting))

    def drawdown_pct(self, starting: float) -> float:
        peak = self.peak_bankroll(starting)
        if peak <= 0:
            return 0.0
        return max(0.0, (peak - self.bankroll(starting)) / peak * 100.0)

    def _today_key(self) -> str:
        return time.strftime("%Y%m%d", time.gmtime())

    def _daily_pnl(self) -> float:
        """Return today's pnl, rolling counters at UTC midnight."""
        day_i = int(self._today_key())
        if int(self._get("daily_day", 0)) != day_i:
            self._set("daily_day", day_i)
            self._set("daily_pnl", 0.0)
            self._set("daily_trades", 0.0)
        return self._get("daily_pnl", 0.0)

    # ---------------- position sizing ---------------- #
    def position_size(self, bankroll: float, stop_loss_pct: float) -> float:
        """Dollar size so that hitting the stop loses exactly risk_per_trade%."""
        risk_amount = bankroll * self.risk_per_trade / 100.0
        distance = abs(stop_loss_pct) / 100.0
        if distance <= 0:
            distance = 0.30
        size = risk_amount / distance
        cap = bankroll * self.max_position_pct / 100.0
        return round(min(size, cap), 2)

    # ---------------- entry gates ---------------- #
    def can_enter(self, starting_bankroll: float, open_count: int,
                  token_key: str = "") -> RiskDecision:
        bankroll = self.bankroll(starting_bankroll)
        peak = self.peak_bankroll(starting_bankroll)

        # 1. kill switch: total drawdown from peak
        dd = self.drawdown_pct(starting_bankroll)
        if dd >= self.kill_switch:
            self._set("kill_switch_tripped", 1.0)
            return RiskDecision(False, f"KILL SWITCH: drawdown {dd:.1f}% >= "
                                       f"{self.kill_switch:.0f}% — all trading halted")
        if self._get("kill_switch_tripped", 0.0):
            self._set("kill_switch_tripped", 0.0)   # recovered below threshold

        # 2. daily loss limit
        daily_pnl = self._daily_pnl()
        daily_limit_usd = bankroll * self.daily_loss_limit / 100.0
        if daily_pnl <= -daily_limit_usd:
            return RiskDecision(False, f"daily loss {daily_pnl:,.2f} hit limit "
                                       f"(-{daily_limit_usd:,.2f}) — no new entries today")

        # 3. loss-streak cooldown
        cooldown_until = self._get("cooldown_until", 0.0)
        if time.time() < cooldown_until:
            mins = (cooldown_until - time.time()) / 60
            return RiskDecision(False, f"loss-streak cooldown active "
                                       f"({mins:.0f}m remaining)")

        # 4. max concurrent positions
        if open_count >= self.max_open:
            return RiskDecision(False, f"max open positions ({self.max_open}) reached")

        # 5. bankroll floor (respect fee reserve)
        usable = bankroll * (1 - self.fee_reserve_pct / 100.0)
        if usable <= bankroll * 0.05:
            return RiskDecision(False, "bankroll too small after fee reserve")

        return RiskDecision(True, "ok", {
            "bankroll": bankroll, "drawdown_pct": dd,
            "daily_pnl": daily_pnl, "open_positions": open_count,
        })

    # ---------------- closing trades ---------------- #
    def record_close(self, starting_bankroll: float, pnl_usd: float) -> Dict:
        """Update streaks / daily pnl / kill-switch state after a close."""
        bankroll = self.bankroll(starting_bankroll)
        self._set("realized_pnl", self._get("realized_pnl", 0.0) + pnl_usd)
        new_bank = self.bankroll(starting_bankroll)
        self._set("peak_bankroll", max(self.peak_bankroll(starting_bankroll), new_bank))

        self._daily_pnl()
        self._set("daily_pnl", self._get("daily_pnl", 0.0) + pnl_usd)
        self._set("daily_trades", self._get("daily_trades", 0) + 1)

        events: List[str] = []
        if pnl_usd < 0:
            streak = self._get("loss_streak", 0) + 1
            self._set("loss_streak", streak)
            if streak >= self.loss_streak_n:
                until = time.time() + self.loss_streak_minutes * 60
                self._set("cooldown_until", until)
                events.append(f"LOSS STREAK {streak} → cooldown "
                              f"{self.loss_streak_minutes:.0f}min")
                logger.warning("risk: loss streak %d → cooldown until %s",
                               streak, time.strftime("%H:%M", time.localtime(until)))
        else:
            if self._get("loss_streak", 0) >= self.loss_streak_n:
                events.append("loss streak broken")
            self._set("loss_streak", 0)

        dd = self.drawdown_pct(starting_bankroll)
        self._set("kill_switch_tripped", 1.0 if dd >= self.kill_switch else 0.0)
        if dd >= self.kill_switch:
            events.append(f"KILL SWITCH TRIPPED at {dd:.1f}% drawdown")
            logger.critical("risk: KILL SWITCH — drawdown %.1f%%", dd)
        daily_pnl = self._get("daily_pnl", 0.0)
        if daily_pnl <= -new_bank * self.daily_loss_limit / 100.0:
            events.append(f"DAILY LOSS LIMIT hit ({daily_pnl:,.2f})")
        return {"bankroll": new_bank, "drawdown_pct": dd,
                "daily_pnl": daily_pnl, "events": events}

    # ---------------- round-trip cost guard ---------------- #
    def roundtrip_ok(self, est_roundtrip_cost_pct: float) -> bool:
        return est_roundtrip_cost_pct <= self.max_roundtrip_cost
