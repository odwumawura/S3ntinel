import json
import unittest
from unittest import mock

from s3ntinel.core.whale_radar import WhaleNetflowRadar, WhaleMovementAlert


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self._payload).encode("utf-8")


class TestWhaleNetflowRadar(unittest.TestCase):
    # Network is mocked: the old version of this test called live
    # mempool.space and passed only because scan fabricated a baseline
    # alert. Real-data law: unreachable/empty => [], never invented.

    def test_unreachable_returns_empty_list(self):
        def boom(req, timeout=None):
            raise OSError("network down")

        with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen", boom):
            alerts = WhaleNetflowRadar(1000.0).scan_whale_activity(spot_price=97412.0)
        self.assertEqual(alerts, [])

    def test_large_tx_becomes_alert(self):
        payload = [{"txid": "cd" * 32, "value": 2600 * 10**8}]
        with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen",
                        return_value=_Resp(payload)):
            alerts = WhaleNetflowRadar(1000.0).scan_whale_activity(spot_price=97412.0)
        self.assertEqual(len(alerts), 1)
        a = alerts[0]
        self.assertIsInstance(a, WhaleMovementAlert)
        self.assertEqual(a.asset, "BTC")
        self.assertEqual(a.amount_btc, 2600.0)
        self.assertGreater(a.value_usd, 0.0)
        self.assertIn(a.sentiment, ("BULLISH", "BEARISH", "NEUTRAL"))

    def test_small_txs_return_empty_not_baseline(self):
        payload = [{"txid": "ef" * 32, "value": 5 * 10**8}]
        with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen",
                        return_value=_Resp(payload)):
            alerts = WhaleNetflowRadar(1000.0).scan_whale_activity(spot_price=97412.0)
        self.assertEqual(alerts, [])


if __name__ == "__main__":
    unittest.main()
