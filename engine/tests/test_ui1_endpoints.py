"""UI rebuild (UI-1) read endpoints: chart, tracked tokens, system health,
feed check, whales fail-soft, listing recent candidates.

Handler-level tests spin the real ThreadingHTTPServer on an ephemeral
port (pattern from test_sniper_worker) with upstreams mocked — no live
network. Covers docs/UI_REDESIGN_SPEC.md §2.4 + gap audit (whale 500).
"""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import pandas as pd

import s3ntinel.api as api
from s3ntinel.core.whale_radar import WhaleNetflowRadar


def _get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


class _Server:
    def __enter__(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self.port

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()


def _candles_df(n=3):
    return pd.DataFrame({
        "timestamp": [1700000000000 + i * 3600000 for i in range(n)],
        "open": [100.0 + i for i in range(n)],
        "high": [102.0 + i for i in range(n)],
        "low": [99.0 + i for i in range(n)],
        "close": [101.0 + i for i in range(n)],
        "volume": [12.5] * n,
    })


class TestChartEndpoint(unittest.TestCase):
    def test_chart_success_shape(self):
        api._CHART_CACHE.clear()
        with mock.patch("s3ntinel.core.market_data.get_market_candles",
                        return_value=_candles_df()), _Server() as port:
            status, body = _get(port, "/api/chart?symbol=ETHUSDT&timeframe=1h&limit=3")
        self.assertEqual(status, 200)
        self.assertEqual(body["symbol"], "ETHUSDT")
        self.assertEqual(len(body["candles"]), 3)
        self.assertEqual(body["candles"][0]["c"], 101.0)

    def test_chart_rejects_unknown_symbol(self):
        with _Server() as port:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                _get(port, "/api/chart?symbol=DOGEUSDT&timeframe=1h")
        self.assertEqual(ctx.exception.code, 400)

    def test_chart_unavailable_is_502_not_fake(self):
        api._CHART_CACHE.clear()
        with mock.patch("s3ntinel.core.market_data.get_market_candles",
                        side_effect=RuntimeError("all sources down")), _Server() as port:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                _get(port, "/api/chart?symbol=BTCUSDT&timeframe=4h")
        self.assertEqual(ctx.exception.code, 502)
        body = json.loads(ctx.exception.read().decode("utf-8"))
        self.assertTrue(body["unavailable"])


class _FakeRecord:
    def to_dict(self):
        return {"address": "Addr1", "symbol": "MOON", "state": "starred"}

    def multiple(self):
        return 2.5


class TestTrackedEndpoint(unittest.TestCase):
    def test_tracked_tokens_shape(self):
        fake_registry = mock.Mock()
        fake_registry.list_by_state.return_value = [_FakeRecord()]
        with mock.patch("s3ntinel.modes.sniper.tracking.MemeTokenRegistry",
                        return_value=fake_registry), _Server() as port:
            status, body = _get(port, "/api/tokens/tracked")
        self.assertEqual(status, 200)
        self.assertEqual(body["tokens"][0]["multiple"], 2.5)
        fake_registry.list_by_state.assert_called_once_with("starred")


class TestSystemHealth(unittest.TestCase):
    def test_env_presence_booleans_only(self):
        env = {"DATABASE_URL": "postgres://secret", "LLM_API_KEY": "sk-x",
               "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": ""}
        with mock.patch.dict(os.environ, env, clear=False), _Server() as port:
            status, body = _get(port, "/api/system/health")
        self.assertEqual(status, 200)
        presence = body["env_presence"]
        self.assertTrue(presence["database_url"])
        self.assertTrue(presence["llm_api_key"])
        self.assertFalse(presence["telegram"])
        # Values never leak into the payload.
        self.assertNotIn("postgres://secret", json.dumps(body))
        self.assertNotIn("sk-x", json.dumps(body))

    def test_feed_check_uses_cache(self):
        fake = {"checked_at": "2026-12-29T00:00:00+00:00", "ok_count": 13,
                "total": 13, "probes": []}
        with mock.patch.object(api, "_feed_check_payload", return_value=fake), \
                _Server() as port:
            status, body = _get(port, "/api/system/feed-check")
        self.assertEqual(status, 200)
        self.assertEqual(body["ok_count"], 13)


class TestWhalesFailSoft(unittest.TestCase):
    def test_handler_unavailable_shape_on_radar_failure(self):
        with mock.patch.object(WhaleNetflowRadar, "scan_whale_activity",
                               side_effect=RuntimeError("boom")), _Server() as port:
            status, body = _get(port, "/api/whales")
        self.assertEqual(status, 200)  # structured, never bare-500
        self.assertFalse(body["available"])
        self.assertEqual(body["whale_alerts"], [])
        self.assertEqual(body["error_type"], "RuntimeError")


class TestWhaleRadarHonesty(unittest.TestCase):
    def test_unreachable_mempool_returns_empty_never_fabricated(self):
        def boom(req, timeout=None):
            raise OSError("network down")
        with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen", boom):
            alerts = WhaleNetflowRadar().scan_whale_activity(spot_price=97412.0)
        self.assertEqual(alerts, [])

    def test_big_tx_alert_with_and_without_price(self):
        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps([{"txid": "ab" * 32, "value": 1500 * 10**8}]).encode()

        with mock.patch("s3ntinel.core.whale_radar.urllib.request.urlopen",
                        return_value=Resp()):
            with_price = WhaleNetflowRadar().scan_whale_activity(spot_price=97412.0)
            no_price = WhaleNetflowRadar().scan_whale_activity(spot_price=None)
        self.assertEqual(len(with_price), 1)
        self.assertGreater(with_price[0].value_usd, 0)
        self.assertIsNone(no_price[0].value_usd)


class TestListingRecentCandidates(unittest.TestCase):
    def test_recent_candidates_trimmed_and_phase_ready(self):
        import tempfile
        from pathlib import Path

        from s3ntinel.modes.listing.watcher import CandidateLog, get_watch_status

        with tempfile.TemporaryDirectory() as d:
            log = CandidateLog(Path(d) / "cands.jsonl")
            for i in range(10):
                log.append({"candidate_id": f"c{i}", "venue": "binance",
                            "kind": "list", "title": f"T{i}", "url": "u",
                            "published_at": None, "symbol": f"S{i}",
                            "contract": None, "event": "DETECTED"})
            log.append({"candidate_id": "c9", "venue": "binance", "event": "UNMAPPED"})
            with mock.patch.dict(os.environ, {"LISTING_WATCH_ENABLED": "false"}):
                status = get_watch_status(log=log)
        self.assertEqual(status["phase"], "READY")
        recent = status["recent_candidates"]
        self.assertEqual(len(recent), 8)
        self.assertEqual(recent[0]["candidate_id"], "c9")  # newest first
        self.assertEqual(recent[0]["event"], "DETECTED")

class TestJournalMerge(unittest.TestCase):
    def test_meme_pnl_credited_separately_and_curve(self):
        from s3ntinel.execution.journal import merge_journal_summary

        base = {"closed_trades": 1, "expectancy_usd": 5.0, "total_pnl_usd": 5.0}
        entries = [
            {"event": "POSITION_CLOSED", "timestamp": "2026-12-29T01:00:00+00:00",
             "data": {"pnl_usd": 5.0}},
            {"event": "MOONBAG_EXITED", "timestamp": "2026-12-29T02:00:00+00:00",
             "data": {"net_profit_usd": -3.0}},
            {"event": "OTHER", "timestamp": "2026-12-29T03:00:00+00:00", "data": {}},
            "garbage",
        ]
        out = merge_journal_summary(base, entries)
        self.assertEqual(out["meme_closed_trades"], 1)
        self.assertEqual(out["meme_pnl_usd"], -3.0)
        self.assertEqual(out["meme_expectancy_usd"], -3.0)
        self.assertEqual(out["expectancy_usd"], 5.0)  # majors untouched
        self.assertEqual([c["cum_pnl_usd"] for c in out["equity_curve"]], [5.0, 2.0])


if __name__ == "__main__":
    unittest.main()
