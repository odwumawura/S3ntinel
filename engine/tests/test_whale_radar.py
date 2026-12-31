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
        # E3 honesty: free mempool data has no entity labels, so the
        # engine must NOT invent direction/entities/sentiment from size.
        self.assertEqual(a.movement_type, "LARGE_TRANSFER_UNKNOWN_DIRECTION")
        self.assertEqual(a.sentiment, "NEUTRAL")
        self.assertEqual(a.from_entity, "unlabeled address")
        self.assertEqual(a.to_entity, "unlabeled address")

    def test_malformed_payloads_yield_no_alerts(self):
        for payload in ({"not": "a list"}, ["junk", {"value": "nan"}],
                        [{"value": True}], [{"value": "inf"}],
                        [{"txid": 7, "value": "also-bad"}]):
            with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen",
                            return_value=_Resp(payload)):
                alerts = WhaleNetflowRadar(1000.0).scan_whale_activity(spot_price=97412.0)
            self.assertEqual(alerts, [], payload)

    def test_missing_txid_alerts_get_unique_ids(self):
        payload = [{"value": 1500 * 10**8}, {"value": 1600 * 10**8}]
        with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen",
                        return_value=_Resp(payload)):
            alerts = WhaleNetflowRadar(1000.0).scan_whale_activity(spot_price=None)
        self.assertEqual(len(alerts), 2)
        self.assertNotEqual(alerts[0].alert_id, alerts[1].alert_id)
        self.assertIsNone(alerts[0].value_usd)

    # --- hardening (reproduce-first audit of the E3 diff) ---
    def test_huge_int_value_skipped_not_crash(self):
        payload = [{"txid": "ab" * 32, "value": 10**400},
                   {"txid": "cd" * 32, "value": 1500 * 10**8}]
        with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen",
                        return_value=_Resp(payload)):
            alerts = WhaleNetflowRadar(1000.0).scan_whale_activity(spot_price=97412.0)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].amount_btc, 1500.0)

    def test_nonfinite_spot_price_yields_unknown_value(self):
        payload = [{"txid": "ab" * 32, "value": 1500 * 10**8}]
        for bad in (float("inf"), float("nan"), -5, "97412"):
            with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen",
                            return_value=_Resp(payload)):
                alerts = WhaleNetflowRadar(1000.0).scan_whale_activity(spot_price=bad)
            self.assertEqual(len(alerts), 1, bad)
            self.assertIsNone(alerts[0].value_usd, bad)

    def test_bad_threshold_sanitized_to_default(self):
        payload = [{"txid": "ab" * 32, "value": 0}, {"txid": "cd" * 32, "value": 5 * 10**8}]
        for bad in (-5, 0, float("nan"), float("inf"), True, "1000"):
            with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen",
                            return_value=_Resp(payload)):
                alerts = WhaleNetflowRadar(bad).scan_whale_activity(spot_price=1.0)
            self.assertEqual(alerts, [], bad)

    def test_small_txs_return_empty_not_baseline(self):
        payload = [{"txid": "ef" * 32, "value": 5 * 10**8}]
        with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen",
                        return_value=_Resp(payload)):
            alerts = WhaleNetflowRadar(1000.0).scan_whale_activity(spot_price=97412.0)
        self.assertEqual(alerts, [])


if __name__ == "__main__":
    unittest.main()
