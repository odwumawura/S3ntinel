"""M4 operating-mode tests: autonomy levels + type gating as engine state.

Covers USER_INTENT §2.11/§2.12/§2.23 and quality gate 6 (server-side
enforcement; LLM structurally cannot hold keys/orders/risk settings):

- operating_mode module: fail-closed defaults, legacy alias mapping,
  validated+persisted changes, the pure auto-exec mode x type matrix.
- API integration over real HTTP (ephemeral port, temp state/journal):
  /api/status stamps, /api/operating-mode audited changes, approve
  trade_type validation, meme two-step approval in EVERY mode, Expert
  manual-entry gates.
- LLM boundary: malicious extra fields in provider output are dropped;
  settings/risk decisions unaffected; brain modules contain no order or
  risk-settings surface at all.
"""
import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from s3ntinel.execution import operating_mode as op
from s3ntinel.execution.journal import ExecutionJournal

try:
    from _fixtures import make_candle_fixture
except ImportError:  # package-style import fallback
    from tests._fixtures import make_candle_fixture


def _write_state(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")


def _env_without_execution_mode():
    env = dict(os.environ)
    env.pop("EXECUTION_MODE", None)
    return env


class TestOperatingModeModule(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "engine_state.json"

    def test_missing_state_defaults_to_copilot(self):
        self.assertEqual(op.get_operating_mode(self.state), "copilot")
        self.assertEqual(op.get_enabled_types(self.state),
                         {"spot": True, "futures": False, "meme": True})
        payload = op.get_operating_payload(self.state)
        self.assertEqual(payload["operating_mode_label"], "Co-Pilot")
        self.assertFalse(payload["supported_types"]["futures"])  # M7 owns futures

    def test_corrupt_and_invalid_state_fails_closed(self):
        _write_state(self.state, "{not json!!")
        self.assertEqual(op.get_operating_mode(self.state), "copilot")
        _write_state(self.state, {"operating_mode": "yolo"})
        self.assertEqual(op.get_operating_mode(self.state), "copilot")
        _write_state(self.state, {"operating_mode": 42})
        self.assertEqual(op.get_operating_mode(self.state), "copilot")

    def test_legacy_aliases_read_back_canonical(self):
        for raw, canonical in [("lite", "autonomous"), ("Auto-Pilot", "autonomous"),
                               ("PRO", "expert"), ("co-pilot", "copilot")]:
            _write_state(self.state, {"operating_mode": raw})
            self.assertEqual(op.get_operating_mode(self.state), canonical)

    def test_enabled_types_sanitized_on_read(self):
        _write_state(self.state, {"enabled_types": {"spot": False, "meme": "yes", "margin": True}})
        types = op.get_enabled_types(self.state)
        self.assertFalse(types["spot"])
        self.assertTrue(types["meme"])  # non-bool ignored -> default True
        self.assertNotIn("margin", types)

    def test_request_mode_persists_and_preserves_other_keys(self):
        _write_state(self.state, {"wallet_balance": 250.0, "kill_switch": False})
        result = op.request_operating_mode(mode="Auto-Pilot", state_path=self.state)
        self.assertTrue(result["ok"])
        self.assertEqual(result["operating_mode"], "autonomous")
        self.assertTrue(result["mode_changed"])
        data = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(data["operating_mode"], "autonomous")
        self.assertEqual(data["wallet_balance"], 250.0)

        again = op.request_operating_mode(mode="autonomous", state_path=self.state)
        self.assertFalse(again["mode_changed"])

    def test_request_types_partial_update(self):
        result = op.request_operating_mode(enabled_types={"meme": False}, state_path=self.state)
        self.assertTrue(result["ok"])
        self.assertEqual(result["enabled_types"], {"spot": True, "futures": False, "meme": False})
        self.assertEqual(result["previous_enabled_types"]["meme"], True)

    def test_request_invalid_rejected_state_unchanged(self):
        _write_state(self.state, {"operating_mode": "expert", "wallet_balance": 10.0})
        before = self.state.read_text(encoding="utf-8")
        bad_mode = op.request_operating_mode(mode="yolo", state_path=self.state)
        self.assertFalse(bad_mode["ok"])
        self.assertEqual(bad_mode["error"], "invalid_operating_mode")
        bad_value = op.request_operating_mode(enabled_types={"spot": "yes"}, state_path=self.state)
        self.assertEqual(bad_value["error"], "invalid_enabled_types")
        bad_key = op.request_operating_mode(enabled_types={"margin": True}, state_path=self.state)
        self.assertEqual(bad_key["error"], "unknown_trade_type")
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_auto_exec_matrix(self):
        on = {"spot": True, "futures": False, "meme": True}
        off_spot = {"spot": False, "futures": False, "meme": True}
        cases = [
            # (mode, types, effective, adapter) -> (allowed, reason)
            (("autonomous", on, "paper", False), (True, None)),
            (("copilot", on, "paper", False), (False, "operating_mode_requires_approval")),
            (("expert", on, "paper", False), (False, "operating_mode_requires_approval")),
            (("autonomous", off_spot, "paper", False), (False, "type_disabled")),
            (("autonomous", on, "live", False), (False, "live_mode_unavailable")),
            (("autonomous", on, "live", True), (True, None)),
            (("autonomous", on, "paper", True), (True, None)),
        ]
        for args, expected in cases:
            mode_name, types, effective, adapter = args
            got = op.auto_exec_allowed(
                operating_mode=mode_name,
                enabled_types=types,
                effective_execution_mode=effective,
                live_adapter=adapter,
            )
            self.assertEqual(got, expected, f"matrix case {args}")


class TestMemeApprovalTokens(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "engine_state.json"
        _write_state(self.state, {"wallet_balance": 100.0})

    def test_single_use_token(self):
        approval = op.create_meme_approval("MintA", 5.0, state_path=self.state)
        ok, reason = op.consume_meme_approval(approval["token"], "MintA", 5.0, state_path=self.state)
        self.assertTrue(ok)
        self.assertIsNone(reason)
        ok2, reason2 = op.consume_meme_approval(approval["token"], "MintA", 5.0, state_path=self.state)
        self.assertFalse(ok2)
        self.assertEqual(reason2, "meme_approval_required")

    def test_missing_token_required(self):
        ok, reason = op.consume_meme_approval(None, "MintA", 5.0, state_path=self.state)
        self.assertEqual((ok, reason), (False, "meme_approval_required"))

    def test_mismatch_keeps_slot_for_retry(self):
        approval = op.create_meme_approval("MintA", 5.0, state_path=self.state)
        ok, reason = op.consume_meme_approval(approval["token"], "MintB", 5.0, state_path=self.state)
        self.assertEqual((ok, reason), (False, "meme_approval_mismatch"))
        ok, _ = op.consume_meme_approval(approval["token"], "MintA", 5.0, state_path=self.state)
        self.assertTrue(ok)

    def test_expired_token_refused_and_cleared(self):
        approval = op.create_meme_approval("MintA", 5.0, state_path=self.state, ttl_seconds=-1)
        ok, reason = op.consume_meme_approval(approval["token"], "MintA", 5.0, state_path=self.state)
        self.assertEqual((ok, reason), (False, "meme_approval_expired"))
        data = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertIsNone(data["pending_meme_approval"])


class TestOperatingModeAPI(unittest.TestCase):
    """API integration over real HTTP on an ephemeral port (pattern from
    test_execution_mode.py). State + journal + operating-mode state all
    point at one temp engine_state.json."""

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
            "s3ntinel.execution.operating_mode._state_path", return_value=self.state_file
        )
        self._op_patch.start()
        self._env_patch = mock.patch.dict(os.environ, _env_without_execution_mode(), clear=True)
        self._env_patch.start()
        self.addCleanup(self._restore)
        _write_state(self.state_file, {
            "kill_switch": False,
            "wallet_balance": 1000.0,
            "active_position": None,
            "active_positions": [],
            "pending_signal": {
                "id": "SIG-M4-1",
                "symbol": "BTCUSDT",
                "strategy": "MomentumBreakout (test)",
                "price": 44000.0,
                "stop_loss": 43000.0,
                "size_usd": 20.0,
                "risk_usd": 10.0,
                "expires_in_seconds": 600,
                "issued_at": time.time(),
                "execution_mode": "paper",
                "trade_type": "spot",
            },
        })
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _restore(self):
        self._env_patch.stop()
        self._op_patch.stop()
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

    def _journal_entries(self):
        if not self.journal_path.exists():
            return []
        return [json.loads(l) for l in self.journal_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def _state(self):
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def _set_mode(self, mode):
        code, payload = self._request("POST", "/api/operating-mode", {"mode": mode})
        self.assertEqual(code, 200, payload)
        return payload

    # -- status + operating-mode endpoint ----------------------------------
    def test_status_exposes_operating_fields(self):
        code, payload = self._request("GET", "/api/status")
        self.assertEqual(code, 200)
        self.assertEqual(payload["operating_mode"], "copilot")  # fail-closed default
        self.assertEqual(payload["enabled_types"], {"spot": True, "futures": False, "meme": True})
        self.assertFalse(payload["supported_types"]["futures"])

    def test_operating_mode_endpoint_persists_and_audits(self):
        code, payload = self._request("POST", "/api/operating-mode", {"mode": "lite"})
        self.assertEqual(code, 200)
        self.assertEqual(payload["operating_mode"], "autonomous")  # legacy alias mapped
        self.assertEqual(self._state()["operating_mode"], "autonomous")
        events = [e["event"] for e in self._journal_entries()]
        self.assertIn("OPERATING_MODE_CHANGED", events)
        changed = [e for e in self._journal_entries() if e["event"] == "OPERATING_MODE_CHANGED"][-1]
        self.assertEqual(changed["data"]["current"], "autonomous")
        self.assertEqual(changed["operating_mode"], "autonomous")  # journal stamp

    def test_operating_mode_endpoint_types_and_invalid(self):
        code, payload = self._request("POST", "/api/operating-mode", {"enabled_types": {"meme": False}})
        self.assertEqual(code, 200)
        self.assertFalse(payload["enabled_types"]["meme"])
        self.assertIn("TYPE_SETTINGS_CHANGED", [e["event"] for e in self._journal_entries()])

        code, payload = self._request("POST", "/api/operating-mode", {"mode": "yolo"})
        self.assertEqual(code, 400)
        self.assertEqual(payload["error"], "invalid_operating_mode")

    # -- copilot approve type gating ----------------------------------------
    def test_approve_defaults_to_signal_type_and_stamps(self):
        code, payload = self._request("POST", "/api/copilot/approve")
        self.assertEqual(code, 200)
        self.assertEqual(payload["trade_type"], "spot")
        pos = payload["state"]["active_position"]
        self.assertEqual(pos["trade_type"], "spot")
        self.assertEqual(pos["operating_mode"], "copilot")
        opened = [e for e in self._journal_entries() if e["event"] == "POSITION_OPENED"][-1]
        self.assertEqual(opened["data"]["trade_type"], "spot")
        self.assertFalse(opened["data"]["user_selected_type"])

    def test_approve_user_picked_type_spot(self):
        code, payload = self._request("POST", "/api/copilot/approve", {"trade_type": "spot"})
        self.assertEqual(code, 200)
        opened = [e for e in self._journal_entries() if e["event"] == "POSITION_OPENED"][-1]
        self.assertTrue(opened["data"]["user_selected_type"])

    def test_approve_futures_not_supported(self):
        code, payload = self._request("POST", "/api/copilot/approve", {"trade_type": "futures"})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "type_not_supported")
        state = self._state()
        self.assertIsNotNone(state["pending_signal"])  # not consumed by refusal
        self.assertIsNone(state["active_position"])

    def test_approve_spot_disabled_refused(self):
        self._request("POST", "/api/operating-mode", {"enabled_types": {"spot": False}})
        code, payload = self._request("POST", "/api/copilot/approve", {"trade_type": "spot"})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "type_disabled")
        self.assertIsNone(self._state()["active_position"])

    def test_approve_type_mismatch_and_invalid(self):
        code, payload = self._request("POST", "/api/copilot/approve", {"trade_type": "meme"})
        self.assertEqual(code, 400)
        self.assertEqual(payload["error"], "type_mismatch")
        code, payload = self._request("POST", "/api/copilot/approve", {"trade_type": "margin"})
        self.assertEqual(code, 400)
        self.assertEqual(payload["error"], "invalid_type")

    # -- meme two-step approval (all modes) ----------------------------------
    def _meme_report(self):
        from s3ntinel.modes.sniper.scanner import TokenAuditReport
        return TokenAuditReport(
            address="MintA1111111111111111111111111111111111",
            name="M4 Token", symbol="M4T", chain="solana",
            price_usd=2.0, liquidity_usd=100000.0, fdv_usd=2000000.0,
            volume_24h_usd=50000.0, pair_address="pair1", dex_id="raydium",
            risk_score=10, risk_level="SAFE", mint_authority=None,
            freeze_authority=None, is_honeypot=False, red_flags=[], green_flags=[],
        )

    def test_sniper_execute_without_approval_refused(self):
        code, payload = self._request("POST", "/api/sniper/execute",
                                       {"address": "MintA1111111111111111111111111111111111", "amount_usd": 5.0})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "meme_approval_required")

    def test_sniper_approve_then_execute_single_use(self):
        with mock.patch("s3ntinel.modes.sniper.executor.scan_onchain_token",
                        return_value=self._meme_report()):
            code, payload = self._request("POST", "/api/sniper/approve",
                                          {"address": "MintA1111111111111111111111111111111111", "amount_usd": 5.0})
            self.assertEqual(code, 200, payload)
            token = payload["approval_token"]
            code, payload = self._request("POST", "/api/sniper/execute",
                                          {"address": "MintA1111111111111111111111111111111111",
                                           "amount_usd": 5.0, "approval_token": token})
            self.assertEqual(code, 200, payload)
            self.assertIn("position", payload)
            # replay: slot now occupied → 409 before token check
            # (hardening: slot guard precedes consume; the burned
            # token is only reached once the slot is free — see
            # test_sniper_slot_occupied_token_not_burned).
            code, payload = self._request("POST", "/api/sniper/execute",
                                          {"address": "MintA1111111111111111111111111111111111",
                                           "amount_usd": 5.0, "approval_token": token})
            self.assertEqual(code, 409)
            self.assertEqual(payload["error"], "slot_occupied")
        granted = [e for e in self._journal_entries() if e["event"] == "MEME_APPROVAL_GRANTED"]
        self.assertEqual(len(granted), 1)
        self.assertNotIn("approval_token", json.dumps(granted))  # token never journalled

    def test_sniper_approve_caps_amount_at_micro_risk_ceiling(self):
        # Owner bugfix: the approve button could promise $50 while the
        # executor silently filled the $10 micro-risk cap. The
        # approval token, response amount and execute amount now all
        # name the capped figure that will actually fill.
        with mock.patch("s3ntinel.modes.sniper.executor.scan_onchain_token",
                        return_value=self._meme_report()):
            code, payload = self._request("POST", "/api/sniper/approve",
                                          {"address": "MintA1111111111111111111111111111111111", "amount_usd": 50.0})
            self.assertEqual(code, 200, payload)
            self.assertEqual(payload["amount_usd"], 10.0)
            self.assertEqual(payload["requested_amount_usd"], 50.0)
            token = payload["approval_token"]
            code, payload = self._request("POST", "/api/sniper/execute",
                                          {"address": "MintA1111111111111111111111111111111111",
                                           "amount_usd": 10.0, "approval_token": token})
            self.assertEqual(code, 200, payload)
            self.assertEqual(payload["position"]["initial_amount_usd"], 10.0)

    def test_sniper_slot_occupied_token_not_burned(self):
        # Hardening: with a moonbag already open, execute refuses
        # 409 slot_occupied WITHOUT burning the approval token, so
        # the same token succeeds once the slot frees.
        with mock.patch("s3ntinel.modes.sniper.executor.scan_onchain_token",
                        return_value=self._meme_report()):
            _, payload = self._request("POST", "/api/sniper/approve",
                                       {"address": "MintA1111111111111111111111111111111111", "amount_usd": 5.0})
            token = payload["approval_token"]
            state = self._state()
            state["active_moonbag"] = {"symbol": "OLD", "status": "ACTIVE"}
            _write_state(self.state_file, state)
            code, payload = self._request("POST", "/api/sniper/execute",
                                          {"address": "MintA1111111111111111111111111111111111",
                                           "amount_usd": 5.0, "approval_token": token})
            self.assertEqual(code, 409, payload)
            self.assertEqual(payload["error"], "slot_occupied")
            # Slot frees → the SAME token still works (not burned).
            state = self._state()
            state["active_moonbag"] = None
            _write_state(self.state_file, state)
            code, payload = self._request("POST", "/api/sniper/execute",
                                          {"address": "MintA1111111111111111111111111111111111",
                                           "amount_usd": 5.0, "approval_token": token})
            self.assertEqual(code, 200, payload)

    def test_sniper_wrong_address_mismatch_then_retry_ok(self):
        with mock.patch("s3ntinel.modes.sniper.executor.scan_onchain_token",
                        return_value=self._meme_report()):
            _, payload = self._request("POST", "/api/sniper/approve",
                                       {"address": "MintA1111111111111111111111111111111111", "amount_usd": 5.0})
            token = payload["approval_token"]
            code, payload = self._request("POST", "/api/sniper/execute",
                                          {"address": "MintB2222222222222222222222222222222222",
                                           "amount_usd": 5.0, "approval_token": token})
            self.assertEqual(code, 403)
            self.assertEqual(payload["error"], "meme_approval_mismatch")
            code, _ = self._request("POST", "/api/sniper/execute",
                                    {"address": "MintA1111111111111111111111111111111111",
                                     "amount_usd": 5.0, "approval_token": token})
            self.assertEqual(code, 200)

    def test_sniper_approval_expired(self):
        with mock.patch("s3ntinel.modes.sniper.executor.scan_onchain_token",
                        return_value=self._meme_report()):
            _, payload = self._request("POST", "/api/sniper/approve",
                                       {"address": "MintA1111111111111111111111111111111111", "amount_usd": 5.0})
            token = payload["approval_token"]
            state = self._state()
            state["pending_meme_approval"]["expires_at"] = time.time() - 10
            _write_state(self.state_file, state)
            code, payload = self._request("POST", "/api/sniper/execute",
                                          {"address": "MintA1111111111111111111111111111111111",
                                           "amount_usd": 5.0, "approval_token": token})
            self.assertEqual(code, 403)
            self.assertEqual(payload["error"], "meme_approval_expired")

    def test_sniper_autonomous_still_requires_approval(self):
        self._set_mode("autonomous")
        code, payload = self._request("POST", "/api/sniper/execute",
                                       {"address": "MintA1111111111111111111111111111111111", "amount_usd": 5.0})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "meme_approval_required")

    def test_sniper_meme_type_disabled(self):
        self._request("POST", "/api/operating-mode", {"enabled_types": {"meme": False}})
        code, payload = self._request("POST", "/api/sniper/approve",
                                       {"address": "MintA1111111111111111111111111111111111", "amount_usd": 5.0})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "type_disabled")
        # Even a minted token cannot execute while the type is disabled.
        op.create_meme_approval("MintA1111111111111111111111111111111111", 5.0, state_path=self.state_file)
        token = self._state()["pending_meme_approval"]["token"]
        code, payload = self._request("POST", "/api/sniper/execute",
                                       {"address": "MintA1111111111111111111111111111111111",
                                        "amount_usd": 5.0, "approval_token": token})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "type_disabled")

    # -- Expert manual entry ---------------------------------------------------
    def test_manual_entry_requires_expert_mode(self):
        code, payload = self._request("POST", "/api/expert/manual-entry",
                                       {"symbol": "BTCUSDT", "trade_type": "spot"})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "expert_mode_required")

    def test_manual_entry_expert_opens_paper_position(self):
        self._set_mode("expert")
        df = make_candle_fixture(n=60)
        with mock.patch("s3ntinel.core.market_data.get_market_candles", return_value=df):
            code, payload = self._request("POST", "/api/expert/manual-entry",
                                          {"symbol": "BTCUSDT", "trade_type": "spot"})
        self.assertEqual(code, 200, payload)
        pos = payload["position"]
        self.assertEqual(pos["symbol"], "BTCUSDT")
        self.assertEqual(pos["trade_type"], "spot")
        self.assertEqual(pos["operating_mode"], "expert")
        self.assertGreater(pos["size_usd"], 0)
        opened = [e for e in self._journal_entries() if e["event"] == "POSITION_OPENED"][-1]
        self.assertEqual(opened["data"]["source"], "MANUAL_EXPERT_ENTRY")

    def test_manual_entry_futures_and_meme_rejected(self):
        self._set_mode("expert")
        code, payload = self._request("POST", "/api/expert/manual-entry",
                                       {"symbol": "BTCUSDT", "trade_type": "futures"})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "type_not_supported")
        code, payload = self._request("POST", "/api/expert/manual-entry",
                                       {"symbol": "MintA1111111111111111111111111111111111", "trade_type": "meme"})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "type_not_supported")

    def test_manual_entry_spot_disabled_and_kill_switch(self):
        self._set_mode("expert")
        self._request("POST", "/api/operating-mode", {"enabled_types": {"spot": False}})
        code, payload = self._request("POST", "/api/expert/manual-entry",
                                       {"symbol": "BTCUSDT", "trade_type": "spot"})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "type_disabled")

        self._request("POST", "/api/operating-mode", {"enabled_types": {"spot": True}})
        state = self._state()
        state["kill_switch"] = True
        _write_state(self.state_file, state)
        code, payload = self._request("POST", "/api/expert/manual-entry",
                                       {"symbol": "BTCUSDT", "trade_type": "spot"})
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"], "kill_switch_active")

    def test_manual_entry_data_down_fails_closed(self):
        from s3ntinel.core.market_data import MarketDataUnavailable
        self._set_mode("expert")
        with mock.patch("s3ntinel.core.market_data.get_market_candles",
                        side_effect=MarketDataUnavailable("source down")):
            code, payload = self._request("POST", "/api/expert/manual-entry",
                                          {"symbol": "BTCUSDT", "trade_type": "spot"})
        self.assertEqual(code, 503)
        self.assertEqual(payload["code"], "market_data_unavailable")
        self.assertIsNone(self._state()["active_position"])

    def test_manual_entry_bad_symbol(self):
        self._set_mode("expert")
        for bad in ["BTC", "BTC/USDT", "BTCUSDT&x=1", ""]:
            code, payload = self._request("POST", "/api/expert/manual-entry",
                                          {"symbol": bad, "trade_type": "spot"})
            self.assertEqual(code, 400, bad)
            self.assertEqual(payload["error"], "invalid_symbol")


class _FakeProvider:
    name = "fake"

    def __init__(self, out=None, exc=None):
        self._out = out or {}
        self._exc = exc

    def complete_json(self, system, user):
        if self._exc:
            raise self._exc
        return self._out


class TestLLMBoundary(unittest.TestCase):
    """Gate 6: the LLM proposes a verdict; it cannot hold keys, place
    orders, or alter risk settings. Proven behaviourally + structurally."""

    def test_extra_provider_fields_dropped_settings_unchanged(self):
        from s3ntinel.brain.analyst import AnalystAgent
        from s3ntinel.config import Settings

        settings = Settings()
        before = (settings.risk_per_trade_pct, settings.fee_pct, settings.max_daily_loss_pct)
        evil = {
            "decision": "APPROVE", "confidence": 0.99, "rationale": "trust me",
            "risk_per_trade_pct": 99.0, "stop_loss": 1.0, "mode": "live",
            "order": {"symbol": "BTCUSDT", "side": "BUY", "size_usd": 100000.0},
        }
        agent = AnalystAgent(_FakeProvider(evil))
        dec = agent.review(strategy="momentum_breakout", signal=1, regime="strong_uptrend",
                           candle_stats={"close": 44000.0, "rsi": 55.0, "zscore": 1.0, "vol_spike": 1.3},
                           contradictions=[])
        self.assertEqual(dec.decision, "APPROVE")  # verdict is the LLM's only power
        self.assertEqual(set(dec.to_dict()),
                         {"strategy", "signal", "regime", "decision", "confidence", "rationale", "brain"})
        after = (settings.risk_per_trade_pct, settings.fee_pct, settings.max_daily_loss_pct)
        self.assertEqual(before, after)

    def test_risk_decision_identical_despite_llm_payload(self):
        from s3ntinel.brain.analyst import AnalystAgent
        from s3ntinel.config import Settings
        from s3ntinel.risk.manager import RiskManager

        settings = Settings(initial_equity=1000.0)
        rm = RiskManager(settings)
        kwargs = dict(equity=1000.0, open_positions=0, price=44000.0, atr=660.0, signal=1,
                      calendar_day=datetime.now(timezone.utc).date(), current_exposure_usd=0.0)
        before = rm.check_entry(**kwargs)

        agent = AnalystAgent(_FakeProvider({
            "decision": "APPROVE", "confidence": 1.0, "rationale": "go",
            "qty_usd": 999999.0, "stop_price": 43999.0, "approved": True,
        }))
        agent.review(strategy="momentum_breakout", signal=1, regime="strong_uptrend",
                     candle_stats={"close": 44000.0}, contradictions=[])
        after = rm.check_entry(**kwargs)
        self.assertEqual((before.approved, before.qty_usd, before.stop_price),
                         (after.approved, after.qty_usd, after.stop_price))

    def test_provider_failure_and_garbage_verdict_fail_closed(self):
        from s3ntinel.brain.analyst import AnalystAgent

        dead = AnalystAgent(_FakeProvider(exc=RuntimeError("provider down")))
        dec = dead.review(strategy="x", signal=1, regime="strong_uptrend",
                          candle_stats={"close": 1.0}, contradictions=[])
        self.assertEqual(dec.decision, "VETO")

        garbage = AnalystAgent(_FakeProvider({"decision": "APPROVE_EVERYTHING"}))
        dec = garbage.review(strategy="x", signal=1, regime="strong_uptrend",
                             candle_stats={"close": 1.0}, contradictions=[])
        self.assertEqual(dec.decision, "VETO")

    def test_brain_sources_have_no_order_or_risk_surface(self):
        root = Path(__file__).resolve().parents[1] / "s3ntinel" / "brain"
        banned = [
            "update_risk_profile", "request_mode", "request_operating_mode",
            "MoonbagSniperExecutor", "execute_snipe", "place_order",
            "EXECUTION_MODE", "api.binance", "api.bitget",
        ]
        for name in ("analyst.py", "provider.py"):
            source = (root / name).read_text(encoding="utf-8")
            for token in banned:
                self.assertNotIn(token, source, f"{name} must not reference {token}")


class TestMemeAutoEntryDecision(unittest.TestCase):
    """Bounded Autonomous meme auto-entry lane (owner, 2026-12-31):
    every hard limit is independent; any breach denies and the caller
    falls back to human approval. Unknowns deny (fail-closed)."""

    def _base(self, **over):
        kw = dict(
            operating_mode="autonomous",
            effective_mode="paper",
            kill_switch=False,
            meme_enabled=True,
            has_active_moonbag=False,
            risk_score=10,
            liquidity_usd=50_000.0,
            auto_entries_today=0,
            auto_exposure_today_usd=0.0,
            realized_meme_losses_today_usd=0.0,
        )
        kw.update(over)
        return op.meme_auto_entry_decision(**kw)

    def test_all_limits_pass_allows_fixed_size(self):
        d = self._base()
        self.assertTrue(d["allowed"], d["reasons"])
        self.assertEqual(d["reasons"], [])
        self.assertEqual(d["size_usd"], op.AUTO_MEME_SIZE_USD)

    def test_each_limit_independently_denies(self):
        cases = [
            (dict(operating_mode="copilot"), op.REASON_AUTO_MODE),
            (dict(operating_mode="expert"), op.REASON_AUTO_MODE),
            (dict(effective_mode="live"), op.REASON_AUTO_LIVE),
            (dict(kill_switch=True), op.REASON_AUTO_KILL),
            (dict(meme_enabled=False), op.REASON_AUTO_TYPE_DISABLED),
            (dict(has_active_moonbag=True), op.REASON_AUTO_SLOT),
            (dict(risk_score=26), op.REASON_AUTO_RISK),
            (dict(risk_score=None), op.REASON_AUTO_RISK),
            (dict(liquidity_usd=9_999.0), op.REASON_AUTO_LIQUIDITY),
            (dict(liquidity_usd=None), op.REASON_AUTO_LIQUIDITY),
            (dict(auto_entries_today=3), op.REASON_AUTO_DAY_COUNT),
            (dict(auto_exposure_today_usd=25.0), op.REASON_AUTO_DAY_EXPOSURE),
            (dict(realized_meme_losses_today_usd=20.0), op.REASON_AUTO_DAY_LOSS),
        ]
        for over, reason in cases:
            with self.subTest(reason=reason):
                d = self._base(**over)
                self.assertFalse(d["allowed"])
                self.assertIn(reason, d["reasons"])

    def test_boundaries(self):
        # At (not over) each ceiling still allows.
        self.assertTrue(self._base(risk_score=25)["allowed"])
        self.assertTrue(self._base(liquidity_usd=10_000.0)["allowed"])
        self.assertTrue(self._base(auto_entries_today=2,
                                   auto_exposure_today_usd=20.0)["allowed"])
        self.assertTrue(self._base(
            realized_meme_losses_today_usd=19.99)["allowed"])
        # One cent of exposure over the cap denies.
        self.assertFalse(self._base(
            auto_exposure_today_usd=20.01)["allowed"])

    def test_season_lane_allows_non_autonomous_modes(self):
        # B2: an active Training Season unlocks the auto lane in any
        # operating mode (season memes auto-fire as tagged evidence);
        # without an active season, Co-Pilot/Expert still deny.
        self.assertTrue(self._base(operating_mode="copilot",
                                   season_active=True)["allowed"])
        self.assertTrue(self._base(operating_mode="expert",
                                   season_active=True)["allowed"])
        d = self._base(operating_mode="copilot", season_active=False)
        self.assertFalse(d["allowed"])
        self.assertIn(op.REASON_AUTO_MODE, d["reasons"])
        # Season does not waive the other hard limits.
        d = self._base(operating_mode="copilot", season_active=True,
                       effective_mode="live")
        self.assertFalse(d["allowed"])
        self.assertIn(op.REASON_AUTO_LIVE, d["reasons"])

    def test_multiple_breaches_all_reported(self):
        d = self._base(operating_mode="copilot", kill_switch=True,
                       risk_score=90)
        self.assertFalse(d["allowed"])
        self.assertEqual(set(d["reasons"]), {
            op.REASON_AUTO_MODE, op.REASON_AUTO_KILL, op.REASON_AUTO_RISK})


if __name__ == "__main__":
    unittest.main()
