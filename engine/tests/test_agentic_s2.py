"""S2 advisory display (§12): shadow Reviewer verdicts joined onto
the pending Co-Pilot signal for DISPLAY only.

Join rules: same symbol, at/after the signal id timestamp
(minus tolerance), validator_ok rows only, APPROVE/VETO only,
latest wins. Flag S3NTINEL_S2_ADVISORY=0 disables. Nothing is
persisted into engine state and no gate reads shadow_review.
"""
import json
import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import s3ntinel.api as api

PENDING = {
    "id": "SIG-20261231-1155",
    "symbol": "ETHUSDT",
    "strategy": "test",
    "timeframe": "15m",
    "price": 100.0,
    "stop_loss": 98.0,
}


def _row(ts, symbol, decision, ok=True, conf=0.82):
    return {"timestamp": ts, "event": "REVIEWER_SHADOW", "data": {
        "symbol": symbol, "reviewer_decision": decision,
        "reviewer_confidence": conf, "reviewer_rationale": "because.",
        "validator_ok": ok, "regime": "trend", "provider": "fake-test"}}


# Note: REVIEWER_SHADOW rows key the pair by strategy/signal, and
# some writers may also carry symbol; the join requires symbol.
# Signal at 11:55 -> window opens 11:50.
ENTRIES = [
    _row("2026-12-31T11:40:00+00:00", "ETHUSDT", "APPROVE"),   # pre-signal
    _row("2026-12-31T11:57:00+00:00", "ETHUSDT", "VETO", ok=False),  # unsound
    _row("2026-12-31T11:58:00+00:00", "BTCUSDT", "VETO"),      # other symbol
    _row("2026-12-31T11:59:00+00:00", "ETHUSDT", "APPROVE", conf=0.71),
]


class TestShadowJoin(unittest.TestCase):
    def test_latest_sound_review_wins(self):
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(ENTRIES, 0)):
            got = api._shadow_review_for_pending(dict(PENDING))
        self.assertIsNotNone(got)
        self.assertEqual(got["decision"], "APPROVE")
        self.assertEqual(got["confidence"], 0.71)
        self.assertTrue(got["advisory"])
        self.assertTrue(got["validator_ok"])

    def test_no_matching_review_returns_none(self):
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(ENTRIES[:2], 0)):
            self.assertIsNone(api._shadow_review_for_pending(dict(PENDING)))
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=([], 0)):
            self.assertIsNone(api._shadow_review_for_pending(dict(PENDING)))
        self.assertIsNone(api._shadow_review_for_pending({"symbol": ""}))

    def test_flag_default_on_opt_out(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("S3NTINEL_S2_ADVISORY", None)
            self.assertTrue(api._s2_advisory_enabled())
        with mock.patch.dict(os.environ, {"S3NTINEL_S2_ADVISORY": "0"}):
            self.assertFalse(api._s2_advisory_enabled())
        with mock.patch.dict(os.environ, {"S3NTINEL_S2_ADVISORY": "1"}):
            self.assertTrue(api._s2_advisory_enabled())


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


def _state():
    return {"kill_switch": False, "wallet_balance": 100.0,
            "active_position": None, "active_positions": [],
            "pending_signal": dict(PENDING)}


class TestStatusEndpoint(unittest.TestCase):
    def _get_status(self, srv):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{srv.port}/api/status", timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_shadow_review_attached_to_pending(self):
        with mock.patch.object(api, "get_engine_state", return_value=_state()), \
             mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(ENTRIES, 0)):
            with _Server() as srv:
                body = self._get_status(srv)
        shadow = body["pending_signal"].get("shadow_review")
        self.assertIsNotNone(shadow, body.get("pending_signal"))
        self.assertEqual(shadow["decision"], "APPROVE")

    def test_flag_off_never_attaches(self):
        with mock.patch.dict(os.environ, {"S3NTINEL_S2_ADVISORY": "0"}), \
             mock.patch.object(api, "get_engine_state", return_value=_state()), \
             mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(ENTRIES, 0)):
            with _Server() as srv:
                body = self._get_status(srv)
        self.assertNotIn("shadow_review", body["pending_signal"])


if __name__ == "__main__":
    unittest.main()
