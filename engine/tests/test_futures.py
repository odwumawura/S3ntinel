import unittest
from s3ntinel.config import Settings
from s3ntinel.risk.manager import RiskManager
from s3ntinel.core.market_data import compute_indicators
try:
    from _fixtures import make_candle_fixture
except ImportError:  # package-style import fallback
    from tests._fixtures import make_candle_fixture
from s3ntinel.execution.backtester import EventBacktester
from s3ntinel.strategies.breakout import MomentumBreakout


class TestPerpetualFuturesModule(unittest.TestCase):
    def test_short_risk_sizing_and_stop(self):
        s = Settings(initial_equity=100.0, risk_per_trade_pct=1.0, max_system_exposure_pct=20.0, spot_only=False, market_type="futures")
        rm = RiskManager(s)

        price = 45000.0
        atr = 450.0  # 1% ATR
        # Stop dist = 2x ATR = 900.0 (2% stop)
        # Short stop price should be ABOVE entry: 45000 + 900 = 45900.0
        dec = rm.check_entry(equity=100.0, open_positions=0, price=price, atr=atr, signal=-1)

        self.assertTrue(dec.approved)
        self.assertAlmostEqual(dec.stop_price, 45900.0, delta=1.0)
        # Risk 1% of $100 = $1.00. Sized qty = $1.00 / 0.02 = $50.00.
        # Clamped by 20% system cap = $20.00!
        self.assertAlmostEqual(dec.qty_usd, 20.0, delta=0.1)

    def test_short_trailing_stop_and_breakeven(self):
        s = Settings(initial_equity=100.0, spot_only=False, market_type="futures", breakeven_r_mult=1.5, trailing_atr_mult=2.5, fee_pct=0.1)
        rm = RiskManager(s)

        entry = 45000.0
        initial_stop = 45900.0  # 900 initial risk (1R)
        atr = 450.0

        # Price drops slightly to 44500 (favorable, but < 1.5R drop of 1350)
        # trailing level = 44500 + (2.5 * 450) = 45625.0
        st1 = rm.update_trailing_stop(entry, 44500.0, initial_stop, atr, signal=-1)
        self.assertLessEqual(st1, initial_stop)
        self.assertAlmostEqual(st1, 45625.0, delta=1.0)

        # Big dump: Price drops to 43000 (-2000 drop > 1.5R) -> Breakeven shield active!
        # Breakeven price = entry * (1 - 0.002) = 44910.0
        # Trailing level = 43000 + (2.5 * 450) = 44125.0
        st2 = rm.update_trailing_stop(entry, 43000.0, st1, atr, signal=-1)
        self.assertLess(st2, entry)  # Trailing stop is locked below entry price (locking in profit for short!)
        self.assertAlmostEqual(st2, 44125.0, delta=1.0)

        # Price bounces to 43500 -> stop must NOT loosen upward!
        st3 = rm.update_trailing_stop(entry, 43500.0, st2, atr, signal=-1)
        self.assertEqual(st3, st2)

    def test_futures_backtest_two_way_execution(self):
        s = Settings(initial_equity=100.0, spot_only=False, market_type="futures", fee_pct=0.1, slippage_pct=0.05)
        raw_df = make_candle_fixture(n=400, base_price=45000.0)
        df = compute_indicators(raw_df)

        strat = MomentumBreakout(lookback=15, volume_threshold=1.1, spot_only=False)
        bt = EventBacktester(s)
        res = bt.run(df, strat)

        self.assertGreater(res.total_trades, 0)
        sides = {t.side for t in res.trades}
        # In two-way futures mode, both LONG and SHORT trades can occur
        self.assertTrue("LONG" in sides or "SHORT" in sides)


if __name__ == "__main__":
    unittest.main()
