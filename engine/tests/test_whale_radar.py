import unittest
from s3ntinel.core.whale_radar import WhaleNetflowRadar, WhaleMovementAlert


class TestWhaleNetflowRadar(unittest.TestCase):
    def test_whale_radar_scan(self):
        radar = WhaleNetflowRadar(large_transfer_threshold_btc=1000.0)
        alerts = radar.scan_whale_activity(spot_price=45000.0)

        self.assertIsInstance(alerts, list)
        self.assertGreaterEqual(len(alerts), 1)

        for a in alerts:
            self.assertIsInstance(a, WhaleMovementAlert)
            self.assertEqual(a.asset, "BTC")
            self.assertGreater(a.amount_btc, 0.0)
            self.assertGreater(a.value_usd, 0.0)
            self.assertIn(a.sentiment, ("BULLISH", "BEARISH", "NEUTRAL"))


if __name__ == "__main__":
    unittest.main()
