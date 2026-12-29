"""The 4 trading strategies. Each evaluates a safety-passed candidate against
its own gates from config and reports eligibility + reasoning.

1. momentum       - trending tokens with volume + buy pressure confirmation
2. bonding_curve  - pump.fun-style early entry on the bonding curve (Solana)
3. migration      - just graduated from bonding curve to a real DEX pool
4. copy_trade     - follow tracked smart-money wallets (opt-in)
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from ..config import Config
from ..log import logger
from ..models import Chain, TokenCandidate


class Strategy:
    name = "base"

    def __init__(self, config: Config):
        self.config = config
        self.cfg = config.get("strategies", self.name, default={}) or {}

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.get("enabled", False))

    def evaluate(self, c: TokenCandidate) -> Tuple[bool, List[str], float]:
        """Returns (eligible, reasons, strategy_fit 0..1)."""
        raise NotImplementedError


class MomentumStrategy(Strategy):
    name = "momentum"

    def evaluate(self, c: TokenCandidate) -> Tuple[bool, List[str], float]:
        r: List[str] = []
        if c.market_cap < self.cfg.get("min_market_cap_usd", 100_000):
            r.append(f"mcap ${c.market_cap:,.0f} < min")
        if c.market_cap > self.cfg.get("max_market_cap_usd", 6_000_000):
            r.append(f"mcap ${c.market_cap:,.0f} > max (too late)")
        if c.liquidity_usd < self.cfg.get("min_liquidity_usd", 20_000):
            r.append(f"liq ${c.liquidity_usd:,.0f} < min")
        if c.age_seconds < self.cfg.get("min_age_seconds", 7200):
            r.append(f"age {c.age_seconds/3600:.1f}h < min")
        buys, sells = c.buys_5m or 0, c.sells_5m or 1
        if buys / max(sells, 1) < self.cfg.get("min_buy_sell_ratio_5m", 1.2):
            r.append(f"buy/sell {buys}:{sells} < ratio min")
        if c.volume_5m < self.cfg.get("min_volume_5m_usd", 2_000):
            r.append(f"5m vol ${c.volume_5m:,.0f} < min")
        if c.price_change_1h_pct < self.cfg.get("min_price_change_1h_pct", 3):
            r.append(f"1h change {c.price_change_1h_pct:+.1f}% < min")
        fit = min(1.0, max(0.0,
                (c.price_change_1h_pct / 20.0) * 0.4
                + (buys / max(buys + sells, 1)) * 0.3
                + min(c.volume_5m / 10_000, 1.0) * 0.3))
        return (len(r) == 0, r, fit)


class BondingCurveStrategy(Strategy):
    """Early pump.fun-style entries. Since bonding-curve data needs a keyed
    PumpPortal/GMGN feed (optional), this runs in 'degraded' mode using
    DexScreener signals: very young Solana tokens with rising 5m volume."""
    name = "bonding_curve"

    def evaluate(self, c: TokenCandidate) -> Tuple[bool, List[str], float]:
        r: List[str] = []
        if c.chain != Chain.SOLANA:
            return False, ["not a Solana token"], 0.0
        if c.dex not in ("pumpfun", "pump.fun", "pumpswap", "raydium", "meteora"):
            r.append(f"dex {c.dex} not a bonding-curve/graduated venue")
        if c.market_cap and c.market_cap < self.cfg.get("min_market_cap_usd", 50000):
            r.append(f"mcap ${c.market_cap:,.0f} < min (dust)")
        # falling-knife guard: never "buy early" something in freefall
        floor = float(self.cfg.get("max_1h_drawdown_pct", -15))
        if c.price_change_1h_pct < floor:
            r.append(f"1h {c.price_change_1h_pct:+.1f}% below {floor:.0f}% "
                     f"(falling knife)")
        if c.buys_5m < self.cfg.get("min_buyers_5m", 15):
            r.append(f"only {c.buys_5m} buyers/5m < min")
        if c.volume_5m < self.cfg.get("min_volume_5m_usd", 1000):
            r.append(f"5m vol ${c.volume_5m:,.0f} < min")
        # dev-sell check happens via RugCheck insider/bundle flags upstream
        # AND live via the Helius watch-wallet exit after entry
        fit = min(1.0, (c.buys_5m / 40.0) * 0.5 + min(c.volume_5m / 5_000, 1.0) * 0.5)
        return (len(r) == 0, r, fit)


class MigrationStrategy(Strategy):
    """Token just graduated to a real DEX pool (the classic pump.fun entry)."""
    name = "migration"

    def evaluate(self, c: TokenCandidate) -> Tuple[bool, List[str], float]:
        r: List[str] = []
        if c.chain != Chain.SOLANA:
            return False, ["not a Solana token"], 0.0
        if c.dex not in ("raydium", "meteora", "pumpswap", "orca"):
            return False, [f"dex {c.dex} is not a graduated pool"], 0.0
        age = c.age_seconds
        lo = self.cfg.get("min_age_after_grad_seconds", 180)
        hi = self.cfg.get("max_age_after_grad_seconds", 1800)
        if age < lo:
            r.append(f"graduated {age:.0f}s ago (< {lo}s settle window)")
        if age > hi:
            r.append(f"graduated {age/60:.0f}m ago (> {hi/60:.0f}m, too late)")
        if c.liquidity_usd < self.cfg.get("min_liquidity_usd", 20_000):
            r.append(f"liq ${c.liquidity_usd:,.0f} < min")
        floor = float(self.cfg.get("max_1h_drawdown_pct", -15))
        if c.price_change_1h_pct < floor:
            r.append(f"1h {c.price_change_1h_pct:+.1f}% below {floor:.0f}% "
                     f"(falling knife)")
        if c.volume_5m < self.cfg.get("min_volume_5m_usd", 5_000):
            r.append(f"5m vol ${c.volume_5m:,.0f} < min")
        buys, sells = c.buys_5m or 0, c.sells_5m or 1
        if buys / max(sells, 1) < self.cfg.get("min_buy_sell_ratio_5m", 1.2):
            r.append(f"buy/sell {buys}:{sells} < ratio min")
        fit = min(1.0, max(0.0,
                min(c.volume_5m / 10_000, 1.0) * 0.5
                + (buys / max(buys + sells, 1)) * 0.5))
        return (len(r) == 0, r, fit)


class CopyTradeStrategy(Strategy):
    """Mirror tracked smart-money wallets. Requires `tracked_wallets` in config
    plus a wallet-activity feed (Helius webhooks / GMGN). Kept opt-in."""
    name = "copy_trade"

    def evaluate(self, c: TokenCandidate) -> Tuple[bool, List[str], float]:
        wallets = self.cfg.get("tracked_wallets") or []
        if not wallets:
            return False, ["no tracked_wallets configured"], 0.0
        # Actual wallet-watching requires a websocket/webhook feed; the engine
        # calls this strategy with candidates flagged by extra["smart_buy_usd"].
        smart_usd = float((c.extra.get("smart_buy_usd") or 0))
        if smart_usd < self.cfg.get("min_smart_buy_usd", 500):
            return False, [f"smart buy ${smart_usd:,.0f} < min"], 0.0
        return True, [f"smart-money buy ${smart_usd:,.0f}"], min(smart_usd / 5_000, 1.0)


ALL_STRATEGIES = [MomentumStrategy, BondingCurveStrategy,
                  MigrationStrategy, CopyTradeStrategy]


def build_strategies(config: Config) -> List[Strategy]:
    return [cls(config) for cls in ALL_STRATEGIES]
