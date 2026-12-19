import unittest
from s3ntinel.config import Settings
from s3ntinel.core.scanner import WatchlistScanner, WatchlistAssetSnapshot


class TestWatchlistScanner(unittest.TestCase):
    def test_watchlist_scan_and_relative_strength(self):
        s = Settings(watchlist=["BTCUSDT", "ETHUSDT", "SOLUSDT"], timeframe="1h")
        scanner = WatchlistScanner(s)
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


if __name__ == "__main__":
    unittest.main()
