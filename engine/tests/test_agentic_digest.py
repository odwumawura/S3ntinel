"""Reporter daily digest (§12 roster).

Deterministic numbers + pinned S4 narration, journaled once per
UTC day (dedupe by journal scan), Mock/kill-switch abstention,
latest-digest read + endpoint.
"""
import json
import os
import threading
import unittest
import urllib.request
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from unittest import mock

import s3ntinel.api as api
from s3ntinel.brain.digest import (
    build_daily_digest,
    journal_daily_digest,
    latest_digest,
)
from s3ntinel.brain.provider import MockProvider

NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


def _ev(ts, event, data):
    return {"timestamp": ts, "event": event, "data": data}


ENTRIES = [
    _ev("2026-12-31T10:00:00+00:00", "POSITION_OPENED", {
        "symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
        "current_stop": 98.0, "risk_usd": 1.0}),
    _ev("2026-12-31T12:00:00+00:00", "POSITION_CLOSED", {
        "symbol": "ETHUSDT", "side": "LONG", "pnl_usd": 1.5, "pnl_r": 1.5,
        "exit_reason": "trailing_stop"}),
]


class FakeProvider:
    name = "fake-test"

    def __init__(self, payload):
        self.payload = payload

    def complete_json(self, system, user):
        return self.payload


class TestDailyDigest(unittest.TestCase):
    def test_build_with_pinned_narration(self):
        fake = FakeProvider({"narration": "1 closed trade banked a win today.",
                             "takeaways": []})
        digest = build_daily_digest(ENTRIES, fake, now=NOW)
        self.assertEqual(digest["date"], "2026-12-31")
        self.assertEqual(digest["numbers"]["closed_trades"], 1)
        self.assertTrue(digest["narration"]["available"], digest["narration"])
        self.assertTrue(digest["digest_lines"])

    def test_mock_abstains_but_numbers_stand(self):
        digest = build_daily_digest(ENTRIES, MockProvider(), now=NOW)
        self.assertFalse(digest["narration"]["available"])
        self.assertEqual(digest["narration"]["reason"], "no_llm_provider")
        self.assertEqual(digest["numbers"]["expectancy_r"], 1.5)

    def test_reporter_kill_switch(self):
        with mock.patch.dict(os.environ,
                             {"S3NTINEL_DISABLE_ROLES": "reporter"}):
            digest = build_daily_digest(
                ENTRIES, FakeProvider({"narration": "x", "takeaways": []}),
                now=NOW)
        self.assertEqual(digest["narration"]["reason"], "role_disabled")

    def test_journal_once_per_day(self):
        logged = []
        fake = FakeProvider({"narration": "1 closed trade today.",
                             "takeaways": []})
        first = journal_daily_digest(
            ENTRIES, fake, log=lambda e, d: logged.append((e, d)), now=NOW)
        self.assertTrue(first["journaled"], first)
        self.assertEqual(logged[0][0], "DAILY_DIGEST")
        self.assertEqual(logged[0][1]["date"], "2026-12-31")
        # Same day again (row now in journal): deduped by scan.
        entries2 = ENTRIES + [_ev("2026-12-31T12:05:00+00:00",
                                  "DAILY_DIGEST", logged[0][1])]
        second = journal_daily_digest(
            entries2, fake, log=lambda e, d: logged.append((e, d)), now=NOW)
        self.assertFalse(second["journaled"])
        self.assertEqual(second["reason"], "already_today")
        self.assertEqual(len(logged), 1)

    def test_latest_digest_picks_newest(self):
        entries = [
            _ev("2026-12-30T12:00:00+00:00", "DAILY_DIGEST",
                {"date": "2026-12-30", "narration": "old"}),
            _ev("2026-12-31T12:00:00+00:00", "DAILY_DIGEST",
                {"date": "2026-12-31", "narration": "new"}),
        ]
        self.assertEqual(latest_digest(entries)["narration"], "new")
        self.assertIsNone(latest_digest(ENTRIES))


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


class TestDigestEndpoint(unittest.TestCase):
    def test_latest_digest_endpoint(self):
        entries = ENTRIES + [
            _ev("2026-12-31T12:05:00+00:00", "DAILY_DIGEST",
                {"date": "2026-12-31", "available": True,
                 "narration": "1 closed trade today."})]
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(entries, 0)):
            with _Server() as srv:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{srv.port}/api/agentic/digest",
                        timeout=10) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(body["available"])
        self.assertEqual(body["digest"]["date"], "2026-12-31")


if __name__ == "__main__":
    unittest.main()
