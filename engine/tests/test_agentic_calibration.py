"""Fused-brain calibration scorecard (§12 backlog #6).

BRAIN_REVIEW confidences graded against realised closes: FIFO
pairing on symbol, strict numeric PnL, season/shadow/futures
closes excluded, VETO and symbol-less rows counted but unpairable.
"""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import s3ntinel.api as api
from s3ntinel.brain.calibration import build_calibration


def _row(ts, event, data=None, **extra):
    row = {"timestamp": ts, "event": event, "data": data or {}}
    row.update(extra)
    return row


def _review(ts, symbol, decision, confidence):
    data = {"decision": decision, "confidence": confidence, "rationale": "r"}
    if symbol is not None:
        data["symbol"] = symbol
    return _row(ts, "BRAIN_REVIEW", data)


def _close(ts, symbol, pnl, pnl_r=None):
    data = {"symbol": symbol, "pnl_usd": pnl}
    if pnl_r is not None:
        data["pnl_r"] = pnl_r
    return _row(ts, "POSITION_CLOSED", data)


class TestCalibrationBuckets(unittest.TestCase):
    def test_bucket_scoring_and_counts(self):
        entries = [
            _review("2026-12-30T10:00:00+00:00", "ETHUSDT", "APPROVE", 0.55),
            _close("2026-12-30T11:00:00+00:00", "ETHUSDT", 1.0, 1.0),
            _review("2026-12-30T12:00:00+00:00", "ETHUSDT", "APPROVE", 0.75),
            _close("2026-12-30T13:00:00+00:00", "ETHUSDT", -2.0, -1.0),
            _review("2026-12-30T14:00:00+00:00", "BTCUSDT", "APPROVE", 0.95),
            _close("2026-12-30T15:00:00+00:00", "BTCUSDT", 3.0, 1.5),
            _review("2026-12-30T16:00:00+00:00", "BTCUSDT", "VETO", 0.9),
            _review("2026-12-30T17:00:00+00:00", None, "APPROVE", 0.8),
            _review("2026-12-30T18:00:00+00:00", "SOLUSDT", "APPROVE", 1.4),
            _review("2026-12-30T19:00:00+00:00", "SOLUSDT", "APPROVE", "0.8"),
            # String PnL close: corrupt row, must not pair.
            _review("2026-12-30T20:00:00+00:00", "SOLUSDT", "APPROVE", 0.8),
            _close("2026-12-30T21:00:00+00:00", "SOLUSDT", "5.0"),
            # Season-stamped close: excluded from governed evidence.
            _row("2026-12-30T22:00:00+00:00", "POSITION_CLOSED",
                 {"symbol": "SOLUSDT", "pnl_usd": 7.0, "season": "S1"},
                 season="S1"),
        ]
        cal = build_calibration(entries)
        self.assertEqual(cal["reviews_total"], 8)
        self.assertEqual(cal["approves_total"], 7)
        self.assertEqual(cal["vetoes_total"], 1)
        self.assertEqual(cal["symbol_less"], 1)
        self.assertEqual(cal["invalid_confidence"], 2)
        self.assertEqual(cal["paired"], 3)
        self.assertEqual(cal["win_rate_pct"], 66.7)
        buckets = {b["range"]: b for b in cal["buckets"]}
        self.assertEqual(buckets["0.50-0.60"]["n"], 1)
        self.assertEqual(buckets["0.50-0.60"]["win_rate_pct"], 100.0)
        self.assertEqual(buckets["0.50-0.60"]["expectancy_usd"], 1.0)
        self.assertEqual(buckets["0.70-0.80"]["n"], 1)
        self.assertEqual(buckets["0.70-0.80"]["expectancy_usd"], -2.0)
        self.assertEqual(buckets["0.90-1.00"]["n"], 1)
        self.assertEqual(buckets["0.90-1.00"]["expectancy_r"], 1.5)
        self.assertEqual(cal["signal"], "insufficient_evidence")

    def test_close_consumed_once(self):
        entries = [
            _review("2026-12-30T10:00:00+00:00", "ETHUSDT", "APPROVE", 0.7),
            _close("2026-12-30T11:00:00+00:00", "ETHUSDT", 1.0),
            _close("2026-12-30T12:00:00+00:00", "ETHUSDT", 2.0),
        ]
        self.assertEqual(build_calibration(entries)["paired"], 1)

    def test_signal_scored_at_threshold(self):
        entries = []
        for i in range(30):
            ts_r = f"2026-12-{(i % 28) + 1:02d}T10:{i:02d}:00+00:00"
            ts_c = f"2026-12-{(i % 28) + 1:02d}T12:{i:02d}:00+00:00"
            entries.append(_review(ts_r, "ETHUSDT", "APPROVE", 0.8))
            entries.append(_close(ts_c, "ETHUSDT", 1.0 if i % 2 else -1.0))
        cal = build_calibration(entries)
        self.assertEqual(cal["paired"], 30)
        self.assertEqual(cal["signal"], "scored")
        self.assertEqual(cal["win_rate_pct"], 50.0)

    def test_empty_journal_claims_nothing(self):
        cal = build_calibration([])
        self.assertEqual(cal["paired"], 0)
        self.assertIsNone(cal["win_rate_pct"])
        self.assertTrue(all(b["n"] == 0 for b in cal["buckets"]))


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


class TestCalibrationEndpoint(unittest.TestCase):
    def test_endpoint_serves_scorecard(self):
        entries = [
            _review("2026-12-30T10:00:00+00:00", "ETHUSDT", "APPROVE", 0.8),
            _close("2026-12-30T11:00:00+00:00", "ETHUSDT", 1.0),
        ]
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(entries, 0)):
            with _Server() as srv:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{srv.port}/api/agentic/calibration",
                        timeout=10) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(body["available"])
        self.assertEqual(body["calibration"]["paired"], 1)


if __name__ == "__main__":
    unittest.main()
