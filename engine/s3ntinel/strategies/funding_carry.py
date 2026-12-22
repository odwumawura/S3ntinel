from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any
from s3ntinel.config import Settings, settings
from s3ntinel.execution.journal import ExecutionJournal

journal = ExecutionJournal()


@dataclass
class CarryPosition:
    symbol: str
    entry_spot_price: float
    entry_perp_price: float
    spot_qty_usd: float
    perp_qty_usd: float
    annualized_yield_pct: float
    eight_hour_rate_pct: float
    collected_yield_usd: float
    payout_count: int
    entry_time: str
    status: str  # ACTIVE | CLOSED

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class FundingRateCarryHarvester:
    """
    Delta-Neutral Cash & Carry Arbitrage Engine.
    Collects 8-hour perpetual funding payments from over-leveraged longs.
    Net directional price risk is strictly ZERO ($0.00).
    """

    def __init__(self, s: Settings | None = None, min_annualized_yield_pct: float = 12.0):
        self.s = s or settings
        self.min_annualized_yield_pct = min_annualized_yield_pct

    def evaluate_opportunity(self, current_funding_8h_pct: float, spot_price: float, equity: float) -> dict[str, Any]:
        """
        Evaluates whether the 8-hour funding rate justifies opening a paired carry trade.
        Annualized % = funding_8h * 3 * 365
        """
        ann_yield_pct = current_funding_8h_pct * 3.0 * 365.0

        # Cap allocated size to the 20% system-wide ceiling
        max_capital = equity * (self.s.max_system_exposure_pct / 100.0)
        # Split 50% spot, 50% 1x short perp
        leg_size_usd = round(max_capital / 2.0, 2)

        is_attractive = ann_yield_pct >= self.min_annualized_yield_pct
        projected_30d_usd = (max_capital * (ann_yield_pct / 100.0)) * (30.0 / 365.0)

        return {
            "eligible": is_attractive,
            "current_funding_8h_pct": round(current_funding_8h_pct, 4),
            "annualized_yield_pct": round(ann_yield_pct, 2),
            "threshold_pct": self.min_annualized_yield_pct,
            "total_capital_usd": max_capital,
            "spot_leg_usd": leg_size_usd,
            "perp_short_leg_usd": leg_size_usd,
            "projected_30d_yield_usd": round(projected_30d_usd, 2),
            "directional_price_risk": "$0.00 (Delta-Neutral)",
            "status": "OPPORTUNITY_OPEN" if is_attractive else "YIELD_TOO_LOW_TO_ENGAGE",
        }

    def open_carry_position(self, eval_res: dict[str, Any], spot_price: float, perp_price: float) -> CarryPosition:
        if not eval_res.get("eligible", False):
            raise ValueError("Funding yield does not meet the minimum threshold.")

        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        pos = CarryPosition(
            symbol=self.s.symbol,
            entry_spot_price=spot_price,
            entry_perp_price=perp_price,
            spot_qty_usd=eval_res["spot_leg_usd"],
            perp_qty_usd=eval_res["perp_short_leg_usd"],
            annualized_yield_pct=eval_res["annualized_yield_pct"],
            eight_hour_rate_pct=eval_res["current_funding_8h_pct"],
            collected_yield_usd=0.0,
            payout_count=0,
            entry_time=now_str,
            status="ACTIVE",
        )

        journal.log("FUNDING_CARRY_OPENED", {
            "symbol": pos.symbol,
            "capital_deployed": pos.spot_qty_usd + pos.perp_qty_usd,
            "annualized_rate": f"{pos.annualized_yield_pct}%",
            "time": now_str,
        })
        return pos

    def accrue_settlement(self, pos: CarryPosition, funding_rate_8h_pct: float) -> tuple[CarryPosition, float]:
        """
        Simulates an 8-hour funding settlement event (00:00, 08:00, 16:00 UTC).
        Short perps collect payments when funding is positive.
        """
        payout_usd = pos.perp_qty_usd * (funding_rate_8h_pct / 100.0)
        pos.collected_yield_usd += payout_usd
        pos.payout_count += 1

        journal.log("FUNDING_PAYMENT_COLLECTED", {
            "symbol": pos.symbol,
            "payout_usd": round(payout_usd, 4),
            "total_collected_usd": round(pos.collected_yield_usd, 4),
            "payout_number": pos.payout_count,
        })
        return pos, payout_usd
