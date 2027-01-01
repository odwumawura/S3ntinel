"""Agentic S4: Reflector narration (§12 step 5).

Narration is labelled LLM commentary over the A2 deterministic
facts with PINNED numbers: any numeric token not present in the
facts voids and withholds the narration. MockProvider abstains.
Failures never raise and never touch the deterministic report.
"""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import s3ntinel.api as api
import s3ntinel.brain.reflector as reflector
from s3ntinel.brain.provider import MockProvider
from s3ntinel.brain.reflector import (
    find_unpinned_numbers,
    narrate_reflection,
)
from s3ntinel.execution.reflection import build_report


def _ev(ts, event, data):
    return {"timestamp": ts, "event": event, "data": data}


ENTRIES = [
    _ev("2026-12-30T10:00:00+00:00", "POSITION_OPENED", {
        "symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
        "current_stop": 98.0, "size_usd": 50.0, "risk_usd": 1.0}),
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
]


class FakeProvider:
    name = "fake-test"

    def __init__(self, payload=None, exc=None):
        self.payload = payload
        self.exc = exc
        self.calls = 0

    def complete_json(self, system, user):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        return self.payload


def _valid_payload(report):
    s = report["summary"]
    exp = s.get("expectancy_r")
    exp_text = f"{exp:+.2f}R" if exp is not None else "an unmeasured expectancy"
    return {
        "narration": (
            f"{s['closed_trades']} closed paper trades so far, averaging "
            f"{exp_text} expectancy. This week the trading stayed small "
            f"and systematic."
        ),
        "takeaways": [f"Total PnL stands at ${s['total_pnl_usd']:.2f}."],
    }


class TestNarration(unittest.TestCase):
    def setUp(self):
        reflector._CACHE.clear()
        self.report = build_report(ENTRIES)

    def test_mock_provider_abstains(self):
        out = narrate_reflection(self.report, MockProvider())
        self.assertFalse(out["available"])
        self.assertEqual(out["reason"], "no_llm_provider")
        self.assertIsNone(out["narration"])

    def test_valid_narration_passes_number_pinning(self):
        fake = FakeProvider(_valid_payload(self.report))
        out = narrate_reflection(self.report, fake)
        self.assertTrue(out["available"], out)
        self.assertTrue(out["validator_ok"])
        self.assertEqual(fake.calls, 1)
        self.assertIn("AI commentary", out["label"])

    def test_invented_number_is_withheld(self):
        fake = FakeProvider({
            "narration": "Expectancy is running at +9.99R this week, excellent.",
            "takeaways": [],
        })
        out = narrate_reflection(self.report, fake)
        self.assertFalse(out["available"])
        self.assertEqual(out["reason"], "validator_failed")
        self.assertIn(9.99, out["invalid_numbers"])
        self.assertIsNone(out["narration"])

    def test_provider_error_never_raises(self):
        fake = FakeProvider(exc=RuntimeError("llm down"))
        out = narrate_reflection(self.report, fake)
        self.assertFalse(out["available"])
        self.assertEqual(out["reason"], "provider_error")
        self.assertEqual(out["error_type"], "RuntimeError")

    def test_bad_payload_withheld(self):
        out = narrate_reflection(self.report, FakeProvider({"narration": ""}))
        self.assertFalse(out["available"])
        self.assertEqual(out["reason"], "bad_payload")

    def test_success_is_cached_by_facts(self):
        fake = FakeProvider(_valid_payload(self.report))
        first = narrate_reflection(self.report, fake)
        second = narrate_reflection(self.report, fake)
        self.assertEqual(fake.calls, 1)
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(first["narration"], second["narration"])

    def test_no_closed_trades_abstains(self):
        out = narrate_reflection(build_report([]), FakeProvider({}))
        self.assertFalse(out["available"])
        self.assertEqual(out["reason"], "no_closed_trades")


class TestNumberPinning(unittest.TestCase):
    def test_formatted_and_signed_numbers_match(self):
        self.assertEqual(find_unpinned_numbers(["lost $1,234.50"], {1234.5}), [])
        self.assertEqual(find_unpinned_numbers(["\u22121.5R"], {-1.5}), [])
        self.assertEqual(find_unpinned_numbers(["+0.06R"], {0.0625}), [])

    def test_invented_numbers_flagged(self):
        self.assertEqual(find_unpinned_numbers(["win rate 45%"], {30.0}), [45.0])
        self.assertEqual(find_unpinned_numbers(["9.99R"], {0.5, 1.5}), [9.99])

    def test_symbol_digits_are_not_numbers(self):
        self.assertEqual(find_unpinned_numbers(["1000PEPE pumped hard"], set()), [])

    def test_no_numbers_no_violation(self):
        self.assertEqual(find_unpinned_numbers(["steady week, no extremes"], set()), [])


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


class TestNarrationEndpoint(unittest.TestCase):
    def setUp(self):
        reflector._CACHE.clear()

    def test_endpoint_attaches_narration_when_provider_real(self):
        report = build_report(ENTRIES)
        fake = FakeProvider(_valid_payload(report))
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(ENTRIES, 0)), \
             mock.patch("s3ntinel.brain.reflector.get_llm_provider",
                        return_value=fake):
            with _Server() as srv:
                status, body = _get(srv.port, "/api/reflection/report")
        self.assertEqual(status, 200)
        self.assertTrue(body["available"])  # deterministic report intact
        self.assertIn("narration", body)
        self.assertTrue(body["narration"]["available"])
        self.assertTrue(body["narration"]["validator_ok"])

    def test_endpoint_mock_provider_degrades_honestly(self):
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(ENTRIES, 0)), \
             mock.patch("s3ntinel.brain.reflector.get_llm_provider",
                        return_value=MockProvider()):
            with _Server() as srv:
                status, body = _get(srv.port, "/api/reflection/report")
        self.assertEqual(status, 200)
        self.assertTrue(body["available"])
        self.assertFalse(body["narration"]["available"])
        self.assertEqual(body["narration"]["reason"], "no_llm_provider")


if __name__ == "__main__":
    unittest.main()
