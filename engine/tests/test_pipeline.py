import unittest
from s3ntinel.config import Settings
from s3ntinel.core.market_data import compute_indicators
try:
    from _fixtures import make_candle_fixture
except ImportError:  # package-style import fallback
    from tests._fixtures import make_candle_fixture
from s3ntinel.execution.backtester import EventBacktester
from s3ntinel.strategies.breakout import MomentumBreakout
from s3ntinel.strategies.trend import TrendFollowing


class TestPipeline(unittest.TestCase):
    def test_backtester_end_to_end(self):
        s = Settings(initial_equity=100.0, fee_pct=0.1, slippage_pct=0.05)
        raw_df = make_candle_fixture(n=300)
        df = compute_indicators(raw_df)

        bt = EventBacktester(s)
        strat = MomentumBreakout(lookback=15, volume_threshold=1.1)
        res = bt.run(df, strat)

        self.assertEqual(res.strategy_name, "momentum_breakout")
        self.assertIsInstance(res.net_return_pct, float)
        self.assertIsInstance(res.total_trades, int)
        self.assertIsInstance(res.trades, list)

        # Baseline comparison
        baseline_res = bt.run(df, TrendFollowing())
        self.assertEqual(baseline_res.strategy_name, "trend_following")


if __name__ == "__main__":
    unittest.main()
