import unittest
from unittest import mock

from s3ntinel.core import collectors
from s3ntinel.execution import venues

# Shapes captured live 2026-12-31 (Bitget v3 probe via production URLs).
BITGET_OI = {"code": "00000", "data": {"list": [
    {"symbol": "BTCUSDT", "openInterest": "37577.5784"}], "ts": 1798736502611}}
BITGET_LIQ = {"code": "00000", "data": {"list": [
    {"symbol": "BTCUSDT", "side": "buy", "price": "49045.44",
     "amount": "0.0713", "ts": "1798734656967"},
    {"symbol": "BTCUSDT", "side": "sell", "price": "50000",
     "amount": "2.0", "ts": "1798734656935"},
    {"symbol": "BTCUSDT", "side": "buy", "price": "bad",
     "amount": "1.0", "ts": "1798734656935"},
]}}
OKX_LIQ = {"code": "0", "data": [{"instId": "BTC-USDT-SWAP", "details": [
    {"side": "sell", "sz": "150", "px": "50000", "ts": "1798734656967"},
    {"side": "buy", "sz": "10", "px": "50000", "ts": "1798734656935"},
]}]}


class TestE2Parsers(unittest.TestCase):
    def test_bitget_v3_oi_base_coin(self):
        self.assertEqual(venues.parse_bitget_v3_open_interest(BITGET_OI), 37577.5784)
        self.assertIsNone(venues.parse_bitget_v3_open_interest({"data": {"list": []}}))
        self.assertIsNone(venues.parse_bitget_v3_open_interest({"nope": 1}))
        self.assertIsNone(venues.parse_bitget_v3_open_interest(None))

    def test_bitget_liquidations_side_semantics_and_skips(self):
        rows, ok = venues.parse_bitget_v3_liquidations(BITGET_LIQ)
        self.assertTrue(ok)
        self.assertEqual(len(rows), 2)  # bad-price row skipped
        # Bitget docs: side = position direction (buy = long liquidated).
        self.assertEqual(rows[0]["position"], "long")
        self.assertEqual(rows[1]["position"], "short")
        self.assertAlmostEqual(rows[1]["notional_usd"], 100_000.0)
        rows, ok = venues.parse_bitget_v3_liquidations({"data": {}})
        self.assertFalse(ok)

    def test_okx_liquidations_forced_side_and_ctval(self):
        rows, ok = venues.parse_okx_liquidations(OKX_LIQ, ctval=0.01)
        self.assertTrue(ok)
        # OKX side = forced closing order: sell => long was liquidated.
        self.assertEqual(rows[0]["position"], "long")
        self.assertEqual(rows[1]["position"], "short")
        self.assertAlmostEqual(rows[0]["amount_base"], 1.5)  # 150 x 0.01 BTC
        self.assertAlmostEqual(rows[0]["notional_usd"], 75_000.0)
        # Without ctVal nothing can be priced honestly.
        rows, ok = venues.parse_okx_liquidations(OKX_LIQ, ctval=None)
        self.assertTrue(ok)
        self.assertEqual(rows, [])

    def test_aggregate_window_anchored_at_newest(self):
        t0 = 1_700_000_000_000
        rows = [
            {"position": "long", "notional_usd": 100.0, "ts_ms": t0},
            {"position": "short", "notional_usd": 50.0, "ts_ms": t0 - 23 * 3600_000},
            {"position": "long", "notional_usd": 999.0, "ts_ms": t0 - 25 * 3600_000},
        ]
        agg = venues.aggregate_liquidations(rows)
        self.assertEqual(agg["count"], 2)
        self.assertEqual(agg["long_usd"], 100.0)
        self.assertEqual(agg["short_usd"], 50.0)
        self.assertEqual(venues.aggregate_liquidations([])["count"], 0)

    # --- hardening (reproduce-first audit of the E2 diff) ---
    def test_huge_int_payload_numbers_never_raise(self):
        # float(10**400) raises OverflowError; parsers must degrade
        # to None, never crash the collector/probe.
        self.assertIsNone(venues.parse_okx_last({"data": [{"last": 10**400}]}))
        self.assertIsNone(venues.parse_bitget_v3_open_interest(
            {"data": {"list": [{"openInterest": 10**400}]}}))
        self.assertIsNone(venues.parse_okx_ctval(
            {"data": [{"instId": "BTC-USDT-SWAP", "ctVal": 10**400}]},
            "BTC-USDT-SWAP"))

    def test_okx_liq_shape_mismatch_fails_closed(self):
        # Non-empty payload with no details anywhere is a shape
        # change -- shape_ok False, not "zero liquidations".
        rows, ok = venues.parse_okx_liquidations(
            {"data": [{"instId": "BTC-USDT-SWAP", "foo": 1}]}, 0.01)
        self.assertFalse(ok)
        self.assertEqual(rows, [])
        # Genuinely empty list remains a valid quiet sample.
        rows, ok = venues.parse_okx_liquidations({"data": []}, 0.01)
        self.assertTrue(ok)

    def test_liq_notional_overflow_row_skipped(self):
        rows, ok = venues.parse_bitget_v3_liquidations({"data": {"list": [
            {"side": "buy", "price": "10", "amount": "1e308",
             "ts": "1798734656967"}]}})
        self.assertTrue(ok)
        self.assertEqual(rows, [])  # inf notional is not data

    def test_liq_limit_sanitized(self):
        self.assertEqual(venues._liq_limit("junk"), 100)
        self.assertEqual(venues._liq_limit(None), 100)
        self.assertEqual(venues._liq_limit(10**400), 500)  # clamps, never raises
        self.assertEqual(venues._liq_limit(0), 1)
        self.assertEqual(venues._liq_limit(99999), 500)

    def test_bitget_venue_oi_v3_conversion(self):
        def fake_fetch(url):
            if "v3/market/open-interest" in url:
                return BITGET_OI
            if "mix/market/ticker" in url:
                return {"data": [{"lastPr": "49045.44"}]}
            raise AssertionError(url)
        with mock.patch.object(venues, "_fetch_json", fake_fetch):
            v, err = venues.BitgetVenue().open_interest("BTC")
        self.assertIsNone(err)
        self.assertAlmostEqual(v, round(37577.5784 * 49045.44, 2))


def _depth_get(url, **kw):
    if "rubik/stat/contracts/open-interest" in url and "BTC-USDT-SWAP" in url:
        return {"data": [{"oiUsd": "2.5e9"}]}
    if "rubik/stat/contracts/open-interest" in url:
        return {"data": [{"oiUsd": "1.2e9"}]}
    if "v3/market/open-interest" in url and "BTCUSDT" in url:
        return BITGET_OI
    if "v3/market/open-interest" in url:
        return {"data": {"list": [{"symbol": "ETHUSDT", "openInterest": "100000"}]}}
    if "api/v5/market/ticker" in url and "BTC" in url:
        return {"data": [{"last": "49045.44"}]}
    if "api/v5/market/ticker" in url:
        return {"data": [{"last": "3000"}]}
    if "v3/market/liquidations" in url:
        return BITGET_LIQ
    if "public/instruments" in url and "BTC" in url:
        return {"data": [{"instId": "BTC-USDT-SWAP", "ctVal": "0.01"}]}
    if "public/instruments" in url:
        return {"data": [{"instId": "ETH-USDT-SWAP", "ctVal": "0.1"}]}
    if "liquidation-orders" in url:
        return OKX_LIQ
    raise OSError(f"unmocked {url}")


class TestE2CollectorEvidence(unittest.TestCase):
    def test_depth_evidence_present_and_labelled(self):
        with mock.patch.object(collectors, "_get", _depth_get):
            evs = {e.key: e for e in collectors._derivatives_depth_evidence()}
        oi = evs["derivative.open_interest_btc"]
        self.assertEqual(oi.value["okx_usd"], 2.5e9)
        self.assertAlmostEqual(oi.value["bitget_usd"], round(37577.5784 * 49045.44, 2))
        self.assertEqual(oi.confidence, "high")
        liq = evs["derivative.liquidations_btc"]
        self.assertEqual(liq.value["bitget"]["short_usd"], 100_000.0)
        self.assertEqual(liq.value["okx"]["long_usd"], 75_000.0)
        self.assertEqual(liq.confidence, "high")  # Bitget live-verified shape
        self.assertIn("Bitget", liq.display)

    def test_depth_evidence_unavailable_when_unparseable(self):
        def boom(url, **kw):
            raise OSError("down")
        with mock.patch.object(collectors, "_get", boom):
            evs = {e.key: e for e in collectors._derivatives_depth_evidence()}
        for key in ("derivative.open_interest_btc", "derivative.open_interest_eth",
                    "derivative.liquidations_btc", "derivative.liquidations_eth"):
            self.assertIsNone(evs[key].value, key)
            self.assertEqual(evs[key].confidence, "low", key)

    def test_negative_okx_oi_is_unavailable_not_negative_data(self):
        def fake_get(url, **kw):
            if "rubik" in url:
                return {"data": [{"oiUsd": "-5"}]}
            raise OSError("down")
        with mock.patch.object(collectors, "_get", fake_get):
            ev = collectors._depth_oi_evidence("BTC")
        self.assertIsNone(ev.value)
        self.assertEqual(ev.confidence, "low")

    def test_sentiment_collector_includes_depth_without_raising(self):
        with mock.patch.object(collectors, "_get", _depth_get):
            evs = collectors.collect_sentiment_and_derivatives()
        keys = {e.key for e in evs}
        self.assertIn("derivative.open_interest_eth", keys)
        self.assertIn("derivative.liquidations_eth", keys)


if __name__ == "__main__":
    unittest.main()
