"""Phase 1 execution-mode tests (docs/EXECUTION_MODE_ARCHITECTURE.md §11).

All state/journal writes go to temp dirs — never the tracked
engine/s3ntinel/state/ or engine/outputs/ paths (review #11).
"""
import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from s3ntinel.execution import mode
from s3ntinel.execution.journal import ExecutionJournal


def _write_state(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")


def _env_without_mode():
    env = dict(os.environ)
    env.pop("EXECUTION_MODE", None)
    return env


class TestModeAuthority(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "engine_state.json"

    # 1. Fail-safe default -------------------------------------------------
    def test_missing_state_is_paper(self):
        self.assertEqual(mode.get_effective_mode(state_path=self.state), "paper")

    def test_corrupt_state_is_paper_without_exception(self):
        _write_state(self.state, "{not json!!")
        self.assertEqual(mode.get_effective_mode(state_path=self.state), "paper")
        self.assertEqual(mode.read_state_mode(self.state), "paper")

    def test_legacy_state_without_mode_key_is_paper(self):
        _write_state(self.state, {"kill_switch": False, "wallet_balance": 100.0})
        self.assertEqual(mode.get_effective_mode(state_path=self.state), "paper")

    def test_invalid_mode_value_is_paper(self):
        _write_state(self.state, {"execution_mode": "yolo"})
        self.assertEqual(mode.get_effective_mode(state_path=self.state), "paper")

    # 2. Env ceiling --------------------------------------------------------
    def test_live_forbidden_when_env_unset_and_state_unchanged(self):
        _write_state(self.state, {"execution_mode": "paper", "wallet_balance": 100.0})
        before = self.state.read_text(encoding="utf-8")
        with mock.patch.dict(os.environ, _env_without_mode(), clear=True):
            result = mode.request_mode("live", state_path=self.state)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "live_mode_forbidden")
        self.assertEqual(result["reason"], "EXECUTION_MODE env not set to live")
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_live_forbidden_when_env_paper_even_if_state_says_live(self):
        _write_state(self.state, {"execution_mode": "live"})
        with mock.patch.dict(os.environ, {"EXECUTION_MODE": "paper"}, clear=True):
            self.assertEqual(mode.get_effective_mode(state_path=self.state), "paper")

    # 3. Adapter block ------------------------------------------------------
    def test_live_unavailable_without_adapter_and_state_unchanged(self):
        _write_state(self.state, {"execution_mode": "paper", "wallet_balance": 100.0})
        before = self.state.read_text(encoding="utf-8")
        with mock.patch.dict(os.environ, {"EXECUTION_MODE": "live"}, clear=True):
            result = mode.request_mode("live", state_path=self.state)
            self.assertEqual(mode.get_effective_mode(state_path=self.state), "paper")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "live_mode_unavailable")
        self.assertEqual(result["reason"], "no exchange adapter configured")
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_invariant_no_adapter_means_always_paper(self):
        _write_state(self.state, {"execution_mode": "live"})
        with mock.patch.dict(os.environ, {"EXECUTION_MODE": "live"}, clear=True):
            self.assertFalse(mode.live_adapter_available())
            self.assertFalse(mode.live_allowed())
            self.assertEqual(mode.get_effective_mode(state_path=self.state), "paper")

    # 4. Safe direction -----------------------------------------------------
    def test_switch_to_paper_always_succeeds(self):
        _write_state(self.state, {"execution_mode": "live", "wallet_balance": 50.0})
        with mock.patch.dict(os.environ, {"EXECUTION_MODE": "live"}, clear=True):
            result = mode.request_mode("paper", state_path=self.state)
        self.assertTrue(result["ok"])
        self.assertEqual(result["execution_mode"], "paper")
        data = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(data["execution_mode"], "paper")
        self.assertEqual(data["wallet_balance"], 50.0)  # other keys preserved

    def test_invalid_target_rejected(self):
        result = mode.request_mode("yolo", state_path=self.state)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "invalid_mode")


class TestJournalStamp(unittest.TestCase):
    # 6. Journal stamp ------------------------------------------------------
    def test_journal_stamps_mode_without_caller_passing_it(self):
        with TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "journal.jsonl"
            journal = ExecutionJournal(log_path=log_path)
            journal.log("POSITION_OPENED", {"symbol": "BTCUSDT", "mode": "live"})  # caller decoy
            entry = json.loads(log_path.read_text(encoding="utf-8").strip())
            self.assertEqual(entry["mode"], "paper")
            self.assertEqual(entry["event"], "POSITION_OPENED")


class TestAPIIntegration(unittest.TestCase):
    """7. API guard — exercised over real HTTP on an ephemeral port."""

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
        self.addCleanup(self._restore)
        _write_state(self.state_file, {
            "kill_switch": False,
            "wallet_balance": 100.0,
            "active_position": None,
            "active_positions": [],
            "pending_signal": {
                "id": "SIG-TEST-1",
                "symbol": "BTCUSDT",
                "strategy": "MomentumBreakout (test)",
                "price": 44000.0,
                "stop_loss": 43000.0,
                "size_usd": 20.0,
                "risk_usd": 0.98,
                "expires_in_seconds": 60,
                "issued_at": time.time(),
            },
        })
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _restore(self):
        self.api.STATE_FILE = self._orig_state_file
        self.api.journal = self._orig_journal

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode())

    def test_status_exposes_mode_fields(self):
        with mock.patch.dict(os.environ, _env_without_mode(), clear=True):
            code, payload = self._request("GET", "/api/status")
        self.assertEqual(code, 200)
        self.assertEqual(payload["execution_mode"], "paper")
        self.assertFalse(payload["live_allowed"])
        self.assertTrue(payload["live_block_reason"])

    def test_approve_returns_simulated_paper_fill_and_journals_mode(self):
        with mock.patch.dict(os.environ, _env_without_mode(), clear=True):
            code, payload = self._request("POST", "/api/copilot/approve")
        self.assertEqual(code, 200)
        self.assertEqual(payload["mode"], "paper")
        self.assertTrue(payload["simulated"])
        entry = json.loads(self.journal_path.read_text(encoding="utf-8").strip().splitlines()[-1])
        self.assertEqual(entry["mode"], "paper")
        self.assertEqual(entry["event"], "POSITION_OPENED")

    def test_expired_signal_is_refused_at_approve(self):
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        state["pending_signal"]["issued_at"] = time.time() - 3600  # long past the 60s TTL
        _write_state(self.state_file, state)
        with mock.patch.dict(os.environ, _env_without_mode(), clear=True):
            code, payload = self._request("POST", "/api/copilot/approve")
        self.assertEqual(code, 400)
        self.assertIn("expired", payload["message"].lower())
        state_after = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertIsNone(state_after["pending_signal"])
        self.assertIsNone(state_after["active_position"])

    def test_malformed_pending_signal_is_refused_not_crashing(self):
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        state["pending_signal"] = "junk-not-a-dict"
        _write_state(self.state_file, state)
        with mock.patch.dict(os.environ, _env_without_mode(), clear=True):
            code, payload = self._request("POST", "/api/copilot/approve")
        self.assertEqual(code, 400)
        self.assertIn("malformed", payload["message"].lower())

    def test_execution_mode_endpoint_blocks_live_with_reason(self):
        with mock.patch.dict(os.environ, _env_without_mode(), clear=True):
            code, payload = self._request("POST", "/api/execution-mode", {"target": "live"})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "live_mode_forbidden")
        self.assertEqual(payload["reason"], "EXECUTION_MODE env not set to live")


class TestCloudGuard(unittest.TestCase):
    # 8. Cloud guard ---------------------------------------------------------
    def test_workflow_pins_paper_and_has_no_fabricated_telemetry(self):
        root = Path(__file__).resolve().parents[2]
        workflow = (root / ".github" / "workflows" / "s3ntinel_cloud_runner.yml").read_text(encoding="utf-8")
        self.assertIn("EXECUTION_MODE: paper", workflow)
        self.assertIn("must be pinned to paper in CI", workflow)
        self.assertNotIn("fng_value=12", workflow)
        self.assertNotIn("btc_price=0.0", workflow)
        self.assertNotIn("funding_rate_pct=0.0035", workflow)


if __name__ == "__main__":
    unittest.main()
