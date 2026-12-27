import unittest
from unittest.mock import patch

from s3ntinel.config import Settings
from s3ntinel.core.scanner import WatchlistScanner, WatchlistAssetSnapshot

try:
    from _fixtures import make_candle_fixture
except ImportError:  # package-style import fallback
    from tests._fixtures import make_candle_fixture

BASE_PRICES = {"BTCUSDT": 65000.0, "ETHUSDT": 3000.0, "SOLUSDT": 150.0}


def _fake_fetch(symbol="BTCUSDT", granularity="1h", limit=100, **_kw):
    """Deterministic offline stand-in for both exchange candle endpoints.

    Both sources return the identical fixture (same seed/base), so the
    M2 cross-confirmation must report confirmed=True with 0 deviation.
    Accepts either endpoint's kwargs (granularity/interval).
    """
    return make_candle_fixture(n=100, base_price=BASE_PRICES.get(symbol, 1000.0))


class TestWatchlistScanner(unittest.TestCase):
    def test_watchlist_scan_and_relative_strength(self):
        s = Settings(watchlist=["BTCUSDT", "ETHUSDT", "SOLUSDT"], timeframe="1h")
        scanner = WatchlistScanner(s)
        # Offline-deterministic: market data must never secretly depend on
        # live network (or on fabricated fallback data) in tests.
        with patch("s3ntinel.core.market_data.fetch_bitget_candles", side_effect=_fake_fetch), \
             patch("s3ntinel.core.market_data.fetch_binance_candles", side_effect=_fake_fetch):
            snapshots = scanner.scan()

        self.assertIsInstance(snapshots, list)
        self.assertGreaterEqual(len(snapshots), 1)

        symbols = [snap.symbol for snap in snapshots]
        self.assertTrue("BTCUSDT" in symbols or "ETHUSDT" in symbols or "SOLUSDT" in symbols)

        for snap in snapshots:
            self.assertIsInstance(snap, WatchlistAssetSnapshot)
            self.assertIsInstance(snap.price, float)
            self.assertIsInstance(snap.ret_24h_pct, float)
            self.assertIsInstance(snap.relative_strength_vs_btc_pct, float)
            self.assertIsInstance(snap.setup_quality, float)
            self.assertIn(snap.signal, (-1, 0, 1))
            # M2: identical dual-source fixtures must confirm.
            self.assertTrue(snap.confirmed)
            self.assertEqual(set(snap.data_sources or []), {"bitget", "binance"})
            self.assertEqual(snap.price_deviation_pct, 0.0)


if __name__ == "__main__":
    unittest.main()
