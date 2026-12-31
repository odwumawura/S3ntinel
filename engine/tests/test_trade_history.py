"""Unified all-modes trade history (owner UX ask 2026-12-31).

build_trade_history normalizes every lane's close event
(POSITION_CLOSED / MOONBAG_EXITED / LISTING_EXITED /
FUTURES_CLOSED / SHADOW_EXITED) into one labelled history with
per-kind aggregates. Rows with missing/non-finite PnL are skipped,
never zeroed; legacy rows missing newer identity fields degrade to
a labelled fallback instead of dropping a real close.
"""
import json
import threading
import unittest
import urllib.request
from http.server import HTTPServer
from unittest import mock

from s3ntinel import api
from s3ntinel.execution.journal import build_trade_history


def _row(event, data, **extra):
    r = {"timestamp": "2026-12-31T10:00:00+00:00", "event": event,
         "data": data}
    r.update(extra)
    return r


class TestBuildTradeHistory(unittest.TestCase):
    def test_all_kinds_normalized_and_aggregated(self):
        entries = [
            _row("POSITION_CLOSED", {
                "symbol": "BTCUSDT", "side": "long",
                "entry_price": 100.0, "exit_price": 110.0,
                "pnl_usd": 12.5, "exit_reason": "trailing_stop"}),
            _row("MOONBAG_EXITED", {
                "symbol": "ZOGE", "net_profit_usd": -3.25,
                "entry_price_usd": 0.001, "exit_price_usd": 0.0009,
                "initial_amount_usd": 10.0}),
            _row("LISTING_EXITED", {
                "symbol": "NEWUSDT", "venue": "binance",
                "stake_usd": 25.0, "pnl_usd": 4.0,
                "exit_reason": "horizon_expired"}),
            _row("FUTURES_CLOSED", {
                "instrument": "ETHUSDT", "side": "long",
                "leverage": 2.0, "margin_usd": 100.0,
                "notional_usd": 200.0, "entry_price": 3000.0,
                "close_price": 3150.0, "net_pnl_usd": -1.2,
                "fees_usd": 0.1, "funding_usd": 0.3,
                "reason": "stop_loss", "liquidation": False}),
            _row("SHADOW_EXITED", {
                "token": "SHDW", "shadow_sleeve": "meme-sniper",
                "net_profit_usd": 7.75, "size_usd": 10.0,
                "entry_price_usd": 0.002, "exit_price_usd": 0.0036,
                "exit_reason": "trailing_stop"},
                shadow_sleeve="meme-sniper"),
            _row("SIGNAL_PREPARED", {"symbol": "IGNORED"}),
        ]
        hist = build_trade_history(entries)
        self.assertEqual(hist["total_trades"], 5)
        self.assertEqual(hist["total_net_pnl_usd"], 19.8)
        kinds = [t["kind"] for t in hist["trades"]]
        self.assertEqual(kinds,
                         ["majors", "meme", "listing", "futures", "shadow"])
        fut = hist["trades"][3]
        self.assertEqual(fut["symbol"], "ETHUSDT")
        self.assertEqual(fut["leverage"], 2.0)
        self.assertEqual(fut["margin_usd"], 100.0)
        self.assertEqual(fut["funding_usd"], 0.3)
        self.assertFalse(fut["liquidation"])
        self.assertEqual(hist["trades"][2]["size_usd"], 25.0)
        self.assertEqual(hist["aggregates"]["meme"]["net_pnl_usd"], -3.25)
        self.assertEqual(hist["aggregates"]["shadow"]["count"], 1)
        self.assertEqual(hist["trades"][4]["sleeve"], "meme-sniper")
        self.assertEqual(hist["trades"][0]["reason"], "trailing_stop")

    def test_bad_pnl_rows_skipped_never_zeroed(self):
        entries = [
            _row("POSITION_CLOSED", {"symbol": "BTCUSDT"}),
            _row("POSITION_CLOSED",
                 {"symbol": "BTCUSDT", "pnl_usd": float("nan")}),
            _row("POSITION_CLOSED",
                 {"symbol": "BTCUSDT", "pnl_usd": float("inf")}),
            _row("POSITION_CLOSED",
                 {"symbol": "BTCUSDT", "pnl_usd": "12.5"}),
            _row("POSITION_CLOSED",
                 {"symbol": "BTCUSDT", "pnl_usd": True}),
            _row("POSITION_CLOSED",
                 {"symbol": "BTCUSDT", "pnl_usd": 5.0}),
            {"event": "POSITION_CLOSED", "data": None},
            "not-a-dict",
            _row("MOONBAG_EXITED", {"net_profit_usd": 2.0}),
        ]
        hist = build_trade_history(entries)
        self.assertEqual(hist["total_trades"], 2)
        self.assertEqual(hist["total_net_pnl_usd"], 7.0)
        # Legacy meme row without symbol: labelled fallback, kept.
        meme = hist["trades"][1]
        self.assertEqual(meme["symbol"], "Meme trade")

    def test_listing_symbol_fallback_and_empty(self):
        entries = [_row("LISTING_EXITED", {
            "candidate_id": "binance-abc123", "pnl_usd": 1.5})]
        hist = build_trade_history(entries)
        self.assertEqual(hist["trades"][0]["symbol"], "binance-abc123")
        empty = build_trade_history([])
        self.assertEqual(empty["total_trades"], 0)
        self.assertEqual(empty["total_net_pnl_usd"], 0.0)
        self.assertEqual(empty["aggregates"], {})


class TestTradeHistoryEndpoint(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()

    def _get_history(self, entries):
        with mock.patch(
                "s3ntinel.modes.sniper.gate.read_journal_entries",
                return_value=(entries, 0)):
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}/api/trade-history") as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_endpoint_newest_first(self):
        entries = [
            _row("POSITION_CLOSED",
                 {"symbol": "BTCUSDT", "pnl_usd": 1.0}),
            _row("MOONBAG_EXITED",
                 {"symbol": "ZOGE", "net_profit_usd": 2.0}),
        ]
        status, body = self._get_history(entries)
        self.assertEqual(status, 200)
        self.assertTrue(body["available"])
        self.assertEqual([t["kind"] for t in body["trades"]],
                         ["meme", "majors"])
        self.assertEqual(body["total_trades"], 2)
        self.assertEqual(body["total_net_pnl_usd"], 3.0)

    def test_endpoint_fail_soft(self):
        with mock.patch(
                "s3ntinel.modes.sniper.gate.read_journal_entries",
                side_effect=RuntimeError("boom")):
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}/api/trade-history") as resp:
                body = json.loads(resp.read().decode("utf-8"))
        self.assertFalse(body["available"])
        self.assertEqual(body["trades"], [])
        self.assertEqual(body["error_type"], "RuntimeError")


if __name__ == "__main__":
    unittest.main()
