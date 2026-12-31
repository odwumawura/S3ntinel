"""Phase B1 two-way Copilot: /api/copilot/instruct (assess -> execute).

Contract under test (TRADING_AI_VISION §1, §14):
- "assess" runs the daemon's check chain (evidence -> contradictions ->
  brain review -> risk law) and places NOTHING.
- "execute" re-runs every check fresh server-side and opens a paper spot
  LONG only on a real-provider APPROVE with the risk law satisfied.
- Fail-closed: mock brain (no LLM provider), brain VETO, unavailable
  evidence, kill switch, non-majors symbol, and SHORT all block with the
  reason surfaced — never a silent trade.
- Memes never enter here (sniper approval lane); instruct is spot majors.
"""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from s3ntinel.brain.provider import MockProvider
from s3ntinel.execution.journal import ExecutionJournal

try:
    from _fixtures import make_candle_fixture
except ImportError:  # package-style import fallback
    from tests._fixtures import make_candle_fixture


class _FakeProvider:
    """Deterministic brain stand-in: name != 'mock' so review counts real."""

    name = "test-brain"

    def __init__(self, decision="APPROVE"):
        self.decision = decision

    def complete_json(self, system, user):
        return {"decision": self.decision, "confidence": 0.8,
                "rationale": "test rationale"}


class TestCopilotInstruct(unittest.TestCase):
    def setUp(self):
        from s3ntinel import api

        self.api = api
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state_file = Path(self.tmp.name) / "engine_state.json"
        self.journal_path = Path(self.tmp.name) / "journal.jsonl"
        self._orig_state_file = api.STATE_FILE
        self._orig_journal = api.journal
        api.STATE_FILE = self.state_file
        api.journal = ExecutionJournal(log_path=self.journal_path)
        self._op_patch = mock.patch(
            "s3ntinel.execution.operating_mode._state_path",
            return_value=self.state_file,
        )
        self._op_patch.start()
        env = dict(os.environ)
        env.pop("EXECUTION_MODE", None)
        self._env_patch = mock.patch.dict(os.environ, env, clear=True)
        self._env_patch.start()
        self.state_file.write_text(json.dumps({
            "kill_switch": False,
            "wallet_balance": 10000.0,
            "active_position": None,
            "active_positions": [],
        }), encoding="utf-8")
        self.provider = _FakeProvider()
        self._patches = [
            mock.patch("s3ntinel.core.market_data.get_market_candles",
                       return_value=make_candle_fixture(n=60)),
            mock.patch("s3ntinel.core.collectors.collect_all_evidence",
                       return_value={}),
            mock.patch("s3ntinel.core.radar.compute_signals",
                       return_value={}),
            mock.patch("s3ntinel.core.radar.classify_regime",
                       return_value={"name": "test-regime"}),
            mock.patch("s3ntinel.core.radar.find_contradictions",
                       return_value=[]),
            mock.patch("s3ntinel.brain.provider.get_llm_provider",
                       return_value=self.provider),
        ]
        for p in self._patches:
            p.start()
        self.addCleanup(self._restore)
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _restore(self):
        for p in self._patches:
            p.stop()
        self._env_patch.stop()
        self._op_patch.stop()
        self.api.STATE_FILE = self._orig_state_file
        self.api.journal = self._orig_journal

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def _request(self, body):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/copilot/instruct",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def _state(self):
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def _journal_entries(self):
        if not self.journal_path.exists():
            return []
        return [json.loads(l) for l in
                self.journal_path.read_text(encoding="utf-8").splitlines() if l]

    def test_assess_places_nothing(self):
        code, payload = self._request(
            {"symbol": "ETHUSDT", "side": "LONG", "action": "assess"})
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["status"], "assessed")
        a = payload["assessment"]
        self.assertEqual(a["symbol"], "ETHUSDT")
        self.assertEqual(a["brain"]["decision"], "APPROVE")
        self.assertTrue(a["brain"]["review_available"])
        self.assertEqual(a["contradiction_status"], "ALL CLEAR")
        self.assertTrue(a["executable"], a["blocked_reasons"])
        self.assertEqual(self._state().get("active_positions"), [])
        events = [e.get("event") for e in self._journal_entries()]
        self.assertNotIn("POSITION_OPENED", events)

    def test_execute_with_approve_opens_paper_long(self):
        code, payload = self._request(
            {"symbol": "ETHUSDT", "side": "LONG", "action": "execute"})
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["status"], "success")
        pos = payload["position"]
        self.assertEqual(pos["strategy"], "UserInstructedEntry")
        self.assertEqual(pos["side"], "LONG")
        self.assertEqual(pos["approval_source"], "COPILOT_INSTRUCT")
        self.assertGreater(pos["size_usd"], 0)
        positions = self._state().get("active_positions") or []
        self.assertEqual(len(positions), 1)
        opened = [e for e in self._journal_entries()
                  if e.get("event") == "POSITION_OPENED"]
        self.assertEqual(len(opened), 1)
        self.assertEqual(opened[0].get("data", {}).get("source"),
                         "COPILOT_INSTRUCT")

    def test_execute_with_veto_blocked(self):
        self.provider.decision = "VETO"
        code, payload = self._request(
            {"symbol": "BTCUSDT", "side": "LONG", "action": "execute"})
        self.assertEqual(code, 400, payload)
        self.assertEqual(payload["error"], "instruct_blocked")
        self.assertIn("VETO", payload["message"])
        self.assertFalse(payload["assessment"]["executable"])
        self.assertEqual(self._state().get("active_positions"), [])

    def test_mock_brain_is_unavailable_and_blocks(self):
        self.provider = MockProvider()
        with mock.patch("s3ntinel.brain.provider.get_llm_provider",
                        return_value=self.provider):
            code, payload = self._request(
                {"symbol": "SOLUSDT", "side": "LONG", "action": "assess"})
            self.assertEqual(code, 200, payload)
            a = payload["assessment"]
            self.assertFalse(a["brain"]["review_available"])
            self.assertFalse(a["executable"])
            self.assertTrue(any("Brain review unavailable" in r
                                for r in a["blocked_reasons"]),
                            a["blocked_reasons"])
            code, payload = self._request(
                {"symbol": "SOLUSDT", "side": "LONG", "action": "execute"})
            self.assertEqual(code, 400, payload)
        self.assertEqual(self._state().get("active_positions"), [])

    def test_evidence_failure_fails_closed(self):
        with mock.patch("s3ntinel.core.collectors.collect_all_evidence",
                        side_effect=RuntimeError("feed down")):
            code, payload = self._request(
                {"symbol": "ETHUSDT", "side": "LONG", "action": "assess"})
            self.assertEqual(code, 200, payload)
            a = payload["assessment"]
            self.assertEqual(a["contradiction_status"], "UNKNOWN")
            self.assertFalse(a["executable"])
            code, payload = self._request(
                {"symbol": "ETHUSDT", "side": "LONG", "action": "execute"})
            self.assertEqual(code, 400, payload)
        self.assertEqual(self._state().get("active_positions"), [])

    def test_non_majors_symbol_rejected(self):
        code, payload = self._request(
            {"symbol": "PEPEUSDT", "side": "LONG", "action": "execute"})
        self.assertEqual(code, 400, payload)
        self.assertEqual(payload["error"], "invalid_symbol")
        self.assertEqual(self._state().get("active_positions"), [])

    def test_short_not_supported_in_v1(self):
        code, payload = self._request(
            {"symbol": "ETHUSDT", "side": "SHORT", "action": "execute"})
        self.assertEqual(code, 400, payload)
        self.assertEqual(payload["error"], "invalid_request")
        self.assertEqual(self._state().get("active_positions"), [])

    def test_nan_price_blocked_and_audited(self):
        # Hardening: a non-finite close must never reach the risk law
        # (NaN comparisons can wave trades through) or JSON responses
        # (NaN is invalid JSON). Blocked executes are journalled.
        df = make_candle_fixture(n=60)
        df.loc[df.index[-1], "close"] = float("nan")
        with mock.patch("s3ntinel.core.market_data.get_market_candles",
                        return_value=df):
            code, payload = self._request(
                {"symbol": "ETHUSDT", "side": "LONG", "action": "execute"})
        self.assertEqual(code, 400, payload)
        self.assertEqual(payload["error"], "instruct_blocked")
        a = payload["assessment"]
        self.assertIsNone(a["price"])
        self.assertTrue(any("cannot size safely" in r
                            for r in a["blocked_reasons"]), a["blocked_reasons"])
        self.assertFalse(a["risk"]["approved"])
        events = [e.get("event") for e in self._journal_entries()]
        self.assertIn("INSTRUCT_BLOCKED", events)
        self.assertEqual(self._state().get("active_positions"), [])

    def test_kill_switch_blocks(self):
        state = self._state()
        state["kill_switch"] = True
        self.state_file.write_text(json.dumps(state), encoding="utf-8")
        code, payload = self._request(
            {"symbol": "ETHUSDT", "side": "LONG", "action": "execute"})
        self.assertEqual(code, 403, payload)
        self.assertEqual(payload["error"], "kill_switch_active")
        self.assertEqual(self._state().get("active_positions"), [])


if __name__ == "__main__":
    unittest.main()
