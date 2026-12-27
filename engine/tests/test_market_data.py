"""Fail-closed market data tests (M1 real-data law).

Production code must never fabricate candles: when every live source
fails, get_market_candles raises MarketDataUnavailable so callers
withhold signals instead of acting on invented data.
"""
import unittest
from unittest.mock import patch

from s3ntinel.core.market_data import MarketDataUnavailable, get_market_candles

try:
    from _fixtures import make_candle_fixture
except ImportError:  # package-style import fallback
    from tests._fixtures import make_candle_fixture


class TestFailClosedMarketData(unittest.TestCase):
    def test_raises_when_all_sources_fail(self):
        with patch("s3ntinel.core.market_data.fetch_bitget_candles",
                   side_effect=RuntimeError("bitget down")), \
             patch("s3ntinel.core.market_data.fetch_binance_candles",
                   side_effect=RuntimeError("binance down")):
            with self.assertRaises(MarketDataUnavailable) as cm:
                get_market_candles(symbol="BTCUSDT", timeframe="1h", limit=50)
        self.assertIn("BTCUSDT", str(cm.exception))
        self.assertIn("Bitget", str(cm.exception))
        self.assertIn("Binance", str(cm.exception))

    def test_binance_fallback_when_bitget_fails(self):
        fixture = make_candle_fixture(n=120)
        with patch("s3ntinel.core.market_data.fetch_bitget_candles",
                   side_effect=RuntimeError("bitget down")), \
             patch("s3ntinel.core.market_data.fetch_binance_candles",
                   return_value=fixture) as mock_binance:
            df = get_market_candles(symbol="BTCUSDT", timeframe="1h", limit=120)
        mock_binance.assert_called_once()
        self.assertGreater(len(df), 0)
        self.assertIn("rsi", df.columns)  # indicators computed on real-shaped data

    def test_bitget_primary_success(self):
        fixture = make_candle_fixture(n=120)
        with patch("s3ntinel.core.market_data.fetch_bitget_candles",
                   return_value=fixture) as mock_bitget, \
             patch("s3ntinel.core.market_data.fetch_binance_candles") as mock_binance:
            df = get_market_candles(symbol="ETHUSDT", timeframe="1h", limit=120)
        mock_bitget.assert_called_once()
        mock_binance.assert_not_called()
        self.assertGreater(len(df), 0)

    def test_no_synthetic_fallback_exists(self):
        # The production module must not expose a synthetic generator:
        # fabrication helpers belong in tests/_fixtures.py only.
        import s3ntinel.core.market_data as md
        self.assertFalse(hasattr(md, "generate_synthetic_candles"))


if __name__ == "__main__":
    unittest.main()



class TestConfirmedCandles(unittest.TestCase):
    """M2 cross-confirmation: dual-source agreement before signals."""

    def _run(self, bitget, binance):
        from s3ntinel.core.market_data import fetch_confirmed_candles
        with patch("s3ntinel.core.market_data.fetch_bitget_candles", side_effect=bitget),              patch("s3ntinel.core.market_data.fetch_binance_candles", side_effect=binance):
            return fetch_confirmed_candles(symbol="BTCUSDT", timeframe="1h", limit=120)

    def test_confirmed_when_sources_agree(self):
        fixture = make_candle_fixture(n=120)
        df, meta = self._run(lambda **kw: fixture, lambda **kw: fixture)
        self.assertTrue(meta["confirmed"])
        self.assertEqual(meta["deviation_pct"], 0.0)
        self.assertEqual(set(meta["sources_ok"]), {"bitget", "binance"})
        self.assertGreater(len(df), 0)

    def test_unconfirmed_when_sources_disagree(self):
        fixture = make_candle_fixture(n=120)
        skewed = fixture.copy()
        skewed.loc[skewed.index[-1], "close"] = float(skewed["close"].iloc[-1]) * 1.05
        _df, meta = self._run(lambda **kw: fixture, lambda **kw: skewed)
        self.assertFalse(meta["confirmed"])
        self.assertGreater(meta["deviation_pct"], 0.5)

    def test_single_source_is_unconfirmed_but_usable(self):
        fixture = make_candle_fixture(n=120)
        def _down(**kw):
            raise RuntimeError("bitget down")
        df, meta = self._run(_down, lambda **kw: fixture)
        self.assertFalse(meta["confirmed"])
        self.assertEqual(meta["sources_ok"], ["binance"])
        self.assertEqual(meta["primary"], "binance")
        self.assertGreater(len(df), 0)

    def test_both_down_raises(self):
        def _down(**kw):
            raise RuntimeError("down")
        with self.assertRaises(MarketDataUnavailable):
            self._run(_down, _down)
