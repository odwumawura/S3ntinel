"""Fail-closed market data tests (M1 real-data law).

Production code must never fabricate candles: when every live source
fails, get_market_candles raises MarketDataUnavailable so callers
withhold signals instead of acting on invented data.
"""
import io
import json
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
             patch("s3ntinel.core.market_data.fetch_okx_candles",
                   side_effect=RuntimeError("okx down")), \
             patch("s3ntinel.core.market_data.fetch_binance_candles",
                   side_effect=RuntimeError("binance down")):
            with self.assertRaises(MarketDataUnavailable) as cm:
                get_market_candles(symbol="BTCUSDT", timeframe="1h", limit=50)
        self.assertIn("BTCUSDT", str(cm.exception))
        self.assertIn("Bitget", str(cm.exception))
        self.assertIn("OKX", str(cm.exception))
        self.assertIn("Binance", str(cm.exception))

    def test_okx_fallback_when_bitget_fails(self):
        # M2.1 chain: Bitget -> OKX -> Binance (OKX before Binance because
        # api.binance.com geo-blocks hosted runners with HTTP 451).
        fixture = make_candle_fixture(n=120)
        with patch("s3ntinel.core.market_data.fetch_bitget_candles",
                   side_effect=RuntimeError("bitget down")), \
             patch("s3ntinel.core.market_data.fetch_okx_candles",
                   return_value=fixture) as mock_okx, \
             patch("s3ntinel.core.market_data.fetch_binance_candles") as mock_binance:
            df = get_market_candles(symbol="BTCUSDT", timeframe="1h", limit=120)
        mock_okx.assert_called_once()
        mock_binance.assert_not_called()
        self.assertGreater(len(df), 0)
        self.assertIn("rsi", df.columns)  # indicators computed on real-shaped data

    def test_bitget_primary_success(self):
        fixture = make_candle_fixture(n=120)
        with patch("s3ntinel.core.market_data.fetch_bitget_candles",
                   return_value=fixture) as mock_bitget, \
             patch("s3ntinel.core.market_data.fetch_okx_candles") as mock_okx, \
             patch("s3ntinel.core.market_data.fetch_binance_candles") as mock_binance:
            df = get_market_candles(symbol="ETHUSDT", timeframe="1h", limit=120)
        mock_bitget.assert_called_once()
        mock_okx.assert_not_called()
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

    def _run(self, bitget, okx):
        from s3ntinel.core.market_data import fetch_confirmed_candles
        with patch("s3ntinel.core.market_data.fetch_bitget_candles", side_effect=bitget),              patch("s3ntinel.core.market_data.fetch_okx_candles", side_effect=okx):
            return fetch_confirmed_candles(symbol="BTCUSDT", timeframe="1h", limit=120)

    def test_confirmed_when_sources_agree(self):
        fixture = make_candle_fixture(n=120)
        df, meta = self._run(lambda **kw: fixture, lambda **kw: fixture)
        self.assertTrue(meta["confirmed"])
        self.assertEqual(meta["deviation_pct"], 0.0)
        self.assertEqual(set(meta["sources_ok"]), {"bitget", "okx"})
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
        self.assertEqual(meta["sources_ok"], ["okx"])
        self.assertEqual(meta["primary"], "okx")
        self.assertGreater(len(df), 0)

    def test_both_down_raises(self):
        def _down(**kw):
            raise RuntimeError("down")
        with self.assertRaises(MarketDataUnavailable):
            self._run(_down, _down)

    # --- F1 manipulation defences ---
    def test_confirmed_pair_carries_no_halt_reason(self):
        fixture = make_candle_fixture(n=120)
        _df, meta = self._run(lambda **kw: fixture, lambda **kw: fixture)
        self.assertTrue(meta["confirmed"])
        self.assertIsNone(meta["halt_reason"])
        self.assertTrue(meta["fresh"])
        self.assertFalse(meta["outlier"])

    def test_stale_bars_halt_even_when_venues_agree(self):
        stale = make_candle_fixture(n=120).copy()
        stale["timestamp"] = stale["timestamp"] - 9 * 3600 * 1000
        _df, meta = self._run(lambda **kw: stale, lambda **kw: stale)
        self.assertFalse(meta["confirmed"])
        self.assertEqual(meta["halt_reason"], "stale_bar")
        self.assertFalse(meta["fresh"])
        self.assertGreater(meta["bar_age_ms"], 2 * 3600 * 1000)

    def test_outlier_bar_halts_even_when_venues_agree(self):
        wild = make_candle_fixture(n=120).copy()
        wild.loc[wild.index[-1], "close"] = float(wild["close"].iloc[-1]) * 1.40
        _df, meta = self._run(lambda **kw: wild, lambda **kw: wild)
        self.assertFalse(meta["confirmed"])
        self.assertEqual(meta["halt_reason"], "outlier_bar")
        self.assertTrue(meta["outlier"])

    def test_nan_close_halts_as_outlier(self):
        bad = make_candle_fixture(n=120).copy()
        bad.loc[bad.index[-1], "close"] = float("nan")
        _df, meta = self._run(lambda **kw: bad, lambda **kw: bad)
        self.assertFalse(meta["confirmed"])
        self.assertEqual(meta["halt_reason"], "outlier_bar")

    def test_empty_frame_is_single_source_not_crash(self):
        empty = make_candle_fixture(n=120).iloc[0:0]
        fixture = make_candle_fixture(n=120)
        df, meta = self._run(lambda **kw: empty, lambda **kw: fixture)
        self.assertFalse(meta["confirmed"])
        self.assertEqual(meta["halt_reason"], "single_source")
        self.assertEqual(meta["sources_ok"], ["okx"])
        self.assertGreater(len(df), 0)

    # --- F1 hardening: garbage params must not disable defences ---
    def _run_kw(self, fixture, **kw):
        from s3ntinel.core.market_data import fetch_confirmed_candles
        with patch("s3ntinel.core.market_data.fetch_bitget_candles",
                   side_effect=lambda **k: fixture), \
             patch("s3ntinel.core.market_data.fetch_okx_candles",
                   side_effect=lambda **k: fixture):
            return fetch_confirmed_candles(symbol="BTCUSDT", timeframe="1h",
                                           limit=120, **kw)

    def test_junk_now_ms_falls_back_to_wall_clock(self):
        fixture = make_candle_fixture(n=120)
        _df, meta = self._run_kw(fixture, now_ms="junk")
        self.assertTrue(meta["confirmed"])

    def test_nan_outlier_threshold_restores_default(self):
        wild = make_candle_fixture(n=120).copy()
        wild.loc[wild.index[-1], "close"] = float(wild["close"].iloc[-1]) * 1.40
        _df, meta = self._run_kw(wild, outlier_move_pct=float("nan"))
        self.assertFalse(meta["confirmed"])
        self.assertEqual(meta["halt_reason"], "outlier_bar")

    def test_nan_age_threshold_restores_default(self):
        fixture = make_candle_fixture(n=120)
        _df, meta = self._run_kw(fixture, max_bar_age_intervals=float("nan"))
        self.assertTrue(meta["confirmed"])

    def test_huge_int_close_halts_fail_closed(self):
        bad = make_candle_fixture(n=120).copy()
        bad["close"] = bad["close"].astype(object)
        bad.loc[bad.index[-1], "close"] = 10**400
        # Both sources malformed -> fail-closed MarketDataUnavailable,
        # never a crash out of compute_indicators.
        with self.assertRaises(MarketDataUnavailable):
            self._run_kw(bad)
        # One malformed + one good -> good source serves, unconfirmed.
        good = make_candle_fixture(n=120)
        from s3ntinel.core.market_data import fetch_confirmed_candles
        with patch("s3ntinel.core.market_data.fetch_bitget_candles",
                   side_effect=lambda **k: bad), \
             patch("s3ntinel.core.market_data.fetch_okx_candles",
                   side_effect=lambda **k: good):
            df, meta = fetch_confirmed_candles(
                symbol="BTCUSDT", timeframe="1h", limit=120)
        self.assertFalse(meta["confirmed"])
        self.assertEqual(meta["primary"], "okx")
        self.assertGreater(len(df), 0)

    def test_disagreement_halt_reason_named(self):
        fixture = make_candle_fixture(n=120)
        skewed = fixture.copy()
        skewed.loc[skewed.index[-1], "close"] = float(skewed["close"].iloc[-1]) * 1.05
        _df, meta = self._run(lambda **kw: fixture, lambda **kw: skewed)
        self.assertEqual(meta["halt_reason"], "disagreement")


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestOkxCandles(unittest.TestCase):
    """OKX parser vs the recorded API shape (newest-first string rows)."""

    def test_parses_okx_shape_and_caps_limit(self):
        from s3ntinel.core.market_data import fetch_okx_candles

        payload = {"code": "0", "data": [
            ["1735689600000", "65000.0", "65500.0", "64800.0", "65200.0", "12.5", "0", "0", "1"],
            ["1735686000000", "64900.0", "65100.0", "64700.0", "65000.0", "10.0", "0", "0", "1"],
        ]}
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            return _FakeResp(json.dumps(payload).encode())

        with patch("s3ntinel.core.market_data.urllib.request.urlopen", side_effect=fake_urlopen):
            df = fetch_okx_candles(symbol="BTCUSDT", interval="1h", limit=500)

        self.assertIn("instId=BTC-USDT", captured["url"])
        self.assertIn("bar=1H", captured["url"])
        self.assertIn("limit=300", captured["url"])  # OKX per-request cap
        self.assertEqual(len(df), 2)
        self.assertLess(int(df["timestamp"].iloc[0]), int(df["timestamp"].iloc[-1]))  # ascending
        self.assertEqual(float(df["close"].iloc[-1]), 65200.0)

    def test_okx_error_code_raises(self):
        from s3ntinel.core.market_data import fetch_okx_candles

        def fake_urlopen(req, timeout=None):
            return _FakeResp(json.dumps({"code": "50001", "msg": "bad inst"}).encode())

        with patch("s3ntinel.core.market_data.urllib.request.urlopen", side_effect=fake_urlopen):
            with self.assertRaises(ValueError):
                fetch_okx_candles(symbol="BTCUSDT", interval="1h", limit=5)
