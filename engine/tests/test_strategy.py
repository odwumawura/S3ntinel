import unittest
import pandas as pd
from s3ntinel.strategies.breakout import MomentumBreakout


class TestMomentumBreakout(unittest.TestCase):
    def test_breakout_signals_no_lookahead(self):
        strat = MomentumBreakout(lookback=5, volume_threshold=1.2)
        closes = [100.0, 101.0, 100.5, 101.2, 100.8, 105.0, 106.0, 104.0, 102.0, 99.0]
        highs = [c + 0.5 for c in closes]
        lows = [c - 0.5 for c in closes]
        volumes = [10.0, 10.0, 10.0, 10.0, 10.0, 25.0, 12.0, 10.0, 10.0, 10.0]

        df = pd.DataFrame({
            "close": closes,
            "high": highs,
            "low": lows,
            "volume": volumes,
        })
        vol_mean = df["volume"].rolling(5).mean().shift(1).fillna(10.0)
        df["vol_spike"] = df["volume"] / vol_mean
        df["ema_20"] = df["close"].ewm(span=5, adjust=False).mean()

        sig = strat.generate_signals(df)
        self.assertEqual(sig.iloc[0], 0)
        self.assertEqual(sig.iloc[5], 1)


if __name__ == "__main__":
    unittest.main()
