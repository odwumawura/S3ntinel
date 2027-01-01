"""Cited case memory (§12 backlog #2).

Similar setups over deterministic postmortems: exact dimension
filters, outcome filtering, newest-first, citation refs, and
per-postmortem similar_cases attached by the reflection report.
"""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import s3ntinel.api as api
from s3ntinel.execution.case_memory import (
    attach_similar_cases,
    find_cases,
    find_similar_cases,
)
from s3ntinel.execution.reflection import build_report


def _post(symbol, side, pnl_r, exit_reason, closed_at):
    return {
        "symbol": symbol, "side": side, "pnl_r": pnl_r,
        "pnl_usd": pnl_r, "exit_reason": exit_reason,
        "closed_at": closed_at, "hold_seconds": 3600,
    }


POSTS = [
    _post("ETHUSDT", "LONG", 1.5, "trailing_stop", "2026-12-28T10:00:00+00:00"),
    _post("ETHUSDT", "LONG", -1.0, "stop_loss", "2026-12-29T10:00:00+00:00"),
    _post("ETHUSDT", "SHORT", 0.8, "take_profit", "2026-12-30T10:00:00+00:00"),
    _post("BTCUSDT", "LONG", -0.5, "stop_loss", "2026-12-30T11:00:00+00:00"),
    _post("ETHUSDT", "LONG", 2.0, "trailing_stop", "2026-12-31T10:00:00+00:00"),
]


class TestFindCases(unittest.TestCase):
    def test_symbol_and_side_filter_newest_first(self):
        out = find_cases(POSTS, symbol="ETHUSDT", side="long")
        self.assertEqual(out["total_matches"], 3)
        self.assertEqual(out["cases"][0]["closed_at"], "2026-12-31T10:00:00+00:00")
        self.assertEqual(out["cases"][0]["ref"],
                         "ETHUSDT@2026-12-31T10:00:00+00:00")

    def test_outcome_filter(self):
        wins = find_cases(POSTS, symbol="ETHUSDT", outcome="win")
        losses = find_cases(POSTS, symbol="ETHUSDT", outcome="loss")
        self.assertEqual(wins["total_matches"], 3)   # +1.5, +0.8, +2.0
        self.assertEqual(losses["total_matches"], 1)  # -1.0

    def test_limit_and_unknown_dimension(self):
        out = find_cases(POSTS, symbol="ETHUSDT", limit=2)
        self.assertEqual(len(out["cases"]), 2)
        self.assertEqual(out["total_matches"], 4)
        none = find_cases(POSTS, symbol="DOGEUSDT")
        self.assertEqual(none["total_matches"], 0)
        self.assertEqual(none["cases"], [])

    def test_attach_similar_excludes_self_same_setup_only(self):
        posts = [dict(p) for p in POSTS]
        attach_similar_cases(posts)
        newest_eth_long = posts[4]
        refs = [c["ref"] for c in newest_eth_long["similar_cases"]]
        self.assertEqual(len(refs), 2)  # the two older ETH LONGs
        self.assertNotIn("ETHUSDT@2026-12-31T10:00:00+00:00", refs)
        btc = posts[3]
        self.assertEqual(btc["similar_cases"], [])  # only BTC LONG ever


def _ev(ts, event, data):
    return {"timestamp": ts, "event": event, "data": data}


ENTRIES = [
    _ev("2026-12-30T10:00:00+00:00", "POSITION_OPENED", {
        "symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
        "current_stop": 98.0, "risk_usd": 1.0}),
    _ev("2026-12-30T12:00:00+00:00", "POSITION_CLOSED", {
        "symbol": "ETHUSDT", "side": "LONG", "pnl_usd": 1.5, "pnl_r": 1.5,
        "exit_reason": "trailing_stop"}),
    _ev("2026-12-31T10:00:00+00:00", "POSITION_OPENED", {
        "symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
        "current_stop": 98.0, "risk_usd": 1.0}),
    _ev("2026-12-31T12:00:00+00:00", "POSITION_CLOSED", {
        "symbol": "ETHUSDT", "side": "LONG", "pnl_usd": -1.0, "pnl_r": -1.0,
        "exit_reason": "stop_loss"}),
]


class TestReflectionSimilarCases(unittest.TestCase):
    def test_report_attaches_similar_cases(self):
        report = build_report(ENTRIES)
        newest = report["postmortems"][0]
        self.assertEqual(len(newest["similar_cases"]), 1)
        case = newest["similar_cases"][0]
        self.assertEqual(case["pnl_r"], 1.5)
        self.assertEqual(case["exit_reason"], "trailing_stop")
        older = report["postmortems"][1]
        self.assertEqual(len(older["similar_cases"]), 1)

    def test_journal_level_query(self):
        out = find_similar_cases(ENTRIES, symbol="ETHUSDT", outcome="win")
        self.assertEqual(out["total_matches"], 1)
        self.assertEqual(out["cases"][0]["pnl_r"], 1.5)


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


class TestCasesEndpoint(unittest.TestCase):
    def test_endpoint_with_query(self):
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(ENTRIES, 0)):
            with _Server() as srv:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{srv.port}/api/agentic/cases?symbol=ETHUSDT&outcome=win",
                        timeout=10) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(body["available"])
        self.assertEqual(body["cases"]["total_matches"], 1)
        self.assertEqual(body["cases"]["criteria"]["outcome"], "win")


if __name__ == "__main__":
    unittest.main()
