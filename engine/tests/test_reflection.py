"""Phase A2 Reflection Report v1: deterministic postmortems derived
from journal rows only (TRADING_AI_VISION §4 Layer 1 / §14 A2).

Pure-derivation tests (pairing, R fallback, hold window, weekly
digest anchoring, empty journal) + one handler-level endpoint test
with the journal reader mocked — no live network, nothing invented:
unknown fields must stay None.
"""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import s3ntinel.api as api
from s3ntinel.execution.reflection import build_postmortems, build_report

T = "2026-12-30T10:00:00+00:00"


def _ev(ts, event, data):
    return {"timestamp": ts, "event": event, "data": data}


ENTRIES = [
    # Old close outside the weekly window (kept chronological —
    # journals are append-ordered, and newest-first relies on it).
    _ev("2026-12-01T08:00:00+00:00", "POSITION_CLOSED", {
        "symbol": "ETHUSDT", "side": "LONG", "pnl_usd": -0.5,
        "pnl_r": -0.5, "exit_reason": "stop_loss"}),
    _ev(T, "POSITION_OPENED", {
        "symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
        "current_stop": 98.0, "size_usd": 50.0, "risk_usd": 1.0,
        "operating_mode": "copilot", "execution_mode": "paper"}),
    _ev("2026-12-30T10:30:00+00:00", "SIGNAL_PREPARED", {"symbol": "ETHUSDT"}),
    _ev("2026-12-30T12:00:00+00:00", "POSITION_CLOSED", {
        "symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
        "exit_price": 103.0, "pnl_usd": 1.5, "pnl_r": 1.5,
        "exit_reason": "trailing_stop"}),
    _ev("2026-12-31T09:00:00+00:00", "POSITION_OPENED", {
        "symbol": "BTCUSDT", "side": "SHORT", "entry_price": 200.0,
        "current_stop": 190.0, "size_usd": 100.0, "risk_usd": 2.0}),
    _ev("2026-12-31T09:30:00+00:00", "POSITION_CLOSED", {
        "symbol": "BTCUSDT", "side": "SHORT", "entry_price": 200.0,
        "exit_price": 201.0, "pnl_usd": -2.0, "exit_reason": "stop_loss"}),
    # Orphan close (open rotated out of the journal window).
    _ev("2026-12-31T11:00:00+00:00", "POSITION_CLOSED", {
        "symbol": "SOLUSDT", "side": "LONG", "entry_price": 50.0,
        "exit_price": 50.5, "pnl_usd": 0.5, "pnl_r": 0.25,
        "exit_reason": "trailing_stop"}),
    _ev("2026-12-31T12:00:00+00:00", "MOONBAG_EXITED", {"net_profit_usd": 3.0}),
]


class TestPostmortems(unittest.TestCase):
    def test_pairing_fields_and_hold_window(self):
        posts = build_postmortems(ENTRIES)
        self.assertEqual(len(posts), 4)
        eth = [p for p in posts if p["symbol"] == "ETHUSDT" and p["stop_at_entry"] is not None][0]
        self.assertEqual(eth["symbol"], "ETHUSDT")
        self.assertEqual(eth["stop_at_entry"], 98.0)
        self.assertEqual(eth["risk_usd"], 1.0)
        self.assertEqual(eth["operating_mode"], "copilot")
        self.assertEqual(eth["hold_seconds"], 7200)
        self.assertEqual(eth["signals_prepared_during_hold"], 1)

    def test_r_fallback_from_pnl_and_risk(self):
        posts = build_postmortems(ENTRIES)
        btc = [p for p in posts if p["symbol"] == "BTCUSDT"][0]
        self.assertEqual(btc["pnl_r"], -1.0)  # -2.0 pnl / 2.0 risk

    def test_orphan_close_stays_honest(self):
        posts = build_postmortems(ENTRIES)
        sol = [p for p in posts if p["symbol"] == "SOLUSDT"][0]
        self.assertIsNone(sol["opened_at"])
        self.assertIsNone(sol["hold_seconds"])
        self.assertIsNone(sol["signals_prepared_during_hold"])
        self.assertIsNone(sol["stop_at_entry"])


class TestReport(unittest.TestCase):
    def test_aggregates_best_worst_and_weekly_anchor(self):
        rep = build_report(ENTRIES)
        self.assertTrue(rep["available"])
        self.assertEqual(rep["summary"]["closed_trades"], 4)
        self.assertEqual(rep["summary"]["meme_closed_trades"], 1)
        self.assertEqual(rep["summary"]["meme_pnl_usd"], 3.0)
        self.assertEqual(rep["best_trade"]["symbol"], "ETHUSDT")
        self.assertEqual(rep["best_trade"]["pnl_r"], 1.5)
        self.assertEqual(rep["worst_trade"]["symbol"], "BTCUSDT")
        self.assertEqual(rep["worst_trade"]["pnl_r"], -1.0)
        exits = {r["reason"]: r["trades"] for r in rep["by_exit_reason"]}
        self.assertEqual(exits, {"trailing_stop": 2, "stop_loss": 2})
        # Weekly window anchors to the newest close (2026-12-31):
        # the 2026-12-01 close falls outside the 7-day window.
        self.assertEqual(rep["weekly_digest"]["trades"], 3)
        self.assertTrue(any("expectancy" in line
                            for line in rep["digest_lines"]))
        # Newest first for the dashboard list.
        self.assertEqual(rep["postmortems"][0]["symbol"], "SOLUSDT")

    def test_empty_journal_is_honest(self):
        rep = build_report([])
        self.assertEqual(rep["summary"]["closed_trades"], 0)
        self.assertEqual(rep["postmortems"], [])
        self.assertTrue(any("No closed trades" in line
                            for line in rep["digest_lines"]))


class _Server:
    def __enter__(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def _get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


class TestReflectionEndpoint(unittest.TestCase):
    def test_endpoint_serves_report_from_journal(self):
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(ENTRIES, 0)):
            with _Server() as srv:
                status, body = _get(srv.port, "/api/reflection/report")
        self.assertEqual(status, 200)
        self.assertTrue(body["available"])
        self.assertEqual(body["summary"]["closed_trades"], 4)
        self.assertEqual(body["postmortems"][0]["symbol"], "SOLUSDT")

    def test_endpoint_fails_soft_never_invents(self):
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        side_effect=RuntimeError("journal gone")):
            with _Server() as srv:
                status, body = _get(srv.port, "/api/reflection/report")
        self.assertEqual(status, 200)
        self.assertFalse(body["available"])
        self.assertEqual(body["error_type"], "RuntimeError")


if __name__ == "__main__":
    unittest.main()
