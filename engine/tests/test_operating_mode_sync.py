"""M4.1 tests: Neon-shared operating settings (one source of truth).

Proves the Render dashboard/API and the cloud runner now obey ONE
operating_mode/enabled_types copy:
- Neon wins over the local file per key; empty/unreachable Neon falls
  back locally (never raises, never invents autonomy).
- Reads are cached (30s) so journal stamps don't hammer the database.
- Writes mirror to Neon; a Neon write failure degrades reporting
  (neon_sync="failed") without failing the owner's request.
- Explicit state_path stays local-only/deterministic (module tests).
- The Neon client's SQL shape (upsert) via a recording fake connection.
"""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from s3ntinel.execution import operating_mode as op
from s3ntinel.execution.journal import ExecutionJournal


def _write_state(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


class FakeNeon:
    """Dict-backed stand-in for NeonClient's engine-settings methods."""

    def __init__(self, store=None, fail_reads=False, fail_writes=False):
        self.store = dict(store or {})
        self.fail_reads = fail_reads
        self.fail_writes = fail_writes
        self.reads = 0
        self.writes = []

    def get_engine_setting(self, key):
        self.reads += 1
        if self.fail_reads:
            raise RuntimeError("neon down")
        return self.store.get(key)

    def set_engine_setting(self, key, value):
        if self.fail_writes:
            raise RuntimeError("neon down")
        self.store[key] = value
        self.writes.append((key, value))
        return True


class _SyncPatchMixin:
    def _install(self, fake):
        self.state_file = Path(self.tmp.name) / "engine_state.json"

        def fake_path(state_path=None):
            return Path(state_path) if state_path is not None else self.state_file

        self._patches = [
            mock.patch.object(op, "_state_path", side_effect=fake_path),
            mock.patch.object(op, "_neon_client", return_value=fake),
        ]
        for patcher in self._patches:
            patcher.start()
        op._clear_settings_cache()
        self.addCleanup(self._uninstall)

    def _uninstall(self):
        op._clear_settings_cache()
        for patcher in reversed(self._patches):
            patcher.stop()


class TestNeonSyncModule(_SyncPatchMixin, unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake = FakeNeon()
        self._install(self.fake)
        _write_state(self.state_file, {
            "operating_mode": "copilot", "wallet_balance": 100.0,
            "enabled_types": {"spot": True, "futures": False, "meme": True},
        })

    def tearDown(self):
        op._clear_settings_cache()

    def test_neon_wins_over_local_per_key(self):
        self.fake.store["operating_mode"] = "expert"
        self.fake.store["enabled_types"] = json.dumps(
            {"spot": False, "futures": True, "meme": True})
        state = op.get_operating_state()
        self.assertEqual(state["operating_mode"], "expert")
        self.assertFalse(state["enabled_types"]["spot"])
        self.assertEqual(op.get_operating_payload()["settings_source"], "neon")

    def test_neon_partial_keys_fall_back_per_key(self):
        self.fake.store["operating_mode"] = "autonomous"  # types only local
        state = op.get_operating_state()
        self.assertEqual(state["operating_mode"], "autonomous")
        self.assertTrue(state["enabled_types"]["spot"])  # from local file

    def test_empty_neon_falls_back_to_local(self):
        state = op.get_operating_state()
        self.assertEqual(state["operating_mode"], "copilot")
        self.assertEqual(op.get_operating_payload()["settings_source"], "local")

    def test_neon_read_failure_falls_back_without_raising(self):
        self.fake.fail_reads = True
        self.assertEqual(op.get_operating_mode(), "copilot")

    def test_unconfigured_neon_is_local_only(self):
        with mock.patch.object(op, "_neon_client", return_value=None):
            op._clear_settings_cache()
            self.assertEqual(op.get_operating_mode(), "copilot")
            result = op.request_operating_mode(mode="expert")
            self.assertTrue(result["ok"])
            self.assertEqual(result["neon_sync"], "unconfigured")
            self.assertEqual(result["settings_source"], "local")

    def test_reads_are_cached(self):
        self.fake.store["operating_mode"] = "expert"
        op.get_operating_state()
        reads_after_first = self.fake.reads
        self.assertEqual(reads_after_first, 2)  # one round: both keys
        op.get_operating_state()
        op.get_operating_mode()  # journal-stamp style call
        self.assertEqual(self.fake.reads, reads_after_first)  # served from cache
        op._clear_settings_cache()
        op.get_operating_state()
        self.assertGreater(self.fake.reads, reads_after_first)

    def test_explicit_state_path_bypasses_neon_and_cache(self):
        self.fake.store["operating_mode"] = "expert"
        other = Path(self.tmp.name) / "other.json"
        _write_state(other, {"operating_mode": "copilot"})
        self.assertEqual(op.get_operating_mode(other), "copilot")
        self.assertEqual(self.fake.reads, 0)

    def test_request_writes_both_neon_and_local(self):
        result = op.request_operating_mode(mode="autonomous",
                                           enabled_types={"meme": False})
        self.assertTrue(result["ok"])
        self.assertEqual(result["neon_sync"], "ok")
        self.assertEqual(result["settings_source"], "neon")
        self.assertEqual(self.fake.store["operating_mode"], "autonomous")
        self.assertFalse(json.loads(self.fake.store["enabled_types"])["meme"])
        local = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual(local["operating_mode"], "autonomous")
        self.assertFalse(local["enabled_types"]["meme"])
        # Even if the local file is later edited back, Neon still wins.
        local["operating_mode"] = "copilot"
        _write_state(self.state_file, local)
        op._clear_settings_cache()
        self.assertEqual(op.get_operating_mode(), "autonomous")

    def test_neon_write_failure_degrades_but_does_not_block(self):
        self.fake.fail_writes = True
        result = op.request_operating_mode(mode="expert")
        self.assertTrue(result["ok"])
        self.assertEqual(result["neon_sync"], "failed")
        self.assertEqual(result["settings_source"], "local")
        local = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual(local["operating_mode"], "expert")  # local still applied

    def test_meme_tokens_stay_local_only(self):
        with mock.patch.object(op, "_neon_client", return_value=self.fake):
            approval = op.create_meme_approval("MintA", 5.0)
        self.assertEqual(self.fake.writes, [])  # nothing synced for tokens
        ok, _ = op.consume_meme_approval(approval["token"], "MintA", 5.0)
        self.assertTrue(ok)
        self.assertEqual(self.fake.writes, [])


class TestNeonClientSettings(unittest.TestCase):
    """SQL shape of get/set_engine_setting against a recording fake conn."""

    def test_upsert_and_select_shape(self):
        from s3ntinel.db.neon import PSYCOPG2_AVAILABLE, NeonClient

        if not PSYCOPG2_AVAILABLE:
            self.skipTest("psycopg2 not installed in this environment")
        records = []

        class _Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, query, params=None):
                records.append((query, params))

            def fetchone(self):
                return ("autonomous",)

        class _Conn:
            def cursor(self):
                return _Cursor()

            def commit(self):
                pass

            def close(self):
                pass

        client = NeonClient("postgresql://fake.invalid/db")
        client._schema_initialized = True

        @contextmanager
        def fake_connection():
            yield _Conn()

        client.connection = fake_connection

        self.assertEqual(client.get_engine_setting("operating_mode"), "autonomous")
        self.assertTrue(client.set_engine_setting("operating_mode", "expert"))

        selects = [q for q, _ in records if "SELECT value FROM engine_settings" in q]
        upserts = [q for q, _ in records if "ON CONFLICT" in q]
        self.assertEqual(len(selects), 1)
        self.assertEqual(len(upserts), 1)
        self.assertIn(("operating_mode", "expert"),
                      [params for _, params in records if params])

    def test_schema_ddl_present_in_client_and_sql_file(self):
        root = Path(__file__).resolve().parents[1]
        neon_py = (root / "s3ntinel" / "db" / "neon.py").read_text(encoding="utf-8")
        schema_sql = (root / "s3ntinel" / "db" / "neon_schema.sql").read_text(encoding="utf-8")
        for text in (neon_py, schema_sql):
            self.assertIn("CREATE TABLE IF NOT EXISTS engine_settings", text)


class TestOperatingModeSyncAPI(_SyncPatchMixin, unittest.TestCase):
    """End-to-end: dashboard request -> Neon store -> status reflects the
    shared truth even when 'another deployment' changed it."""

    def setUp(self):
        from s3ntinel import api

        self.api = api
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake = FakeNeon()
        self._install(self.fake)
        self.journal_path = Path(self.tmp.name) / "journal.jsonl"
        self._orig_state_file = api.STATE_FILE
        self._orig_journal = api.journal
        api.STATE_FILE = self.state_file
        api.journal = ExecutionJournal(log_path=self.journal_path)
        self._env_patch = mock.patch.dict(
            os.environ, {k: v for k, v in os.environ.items() if k != "EXECUTION_MODE"}, clear=True)
        self._env_patch.start()
        _write_state(self.state_file, {
            "kill_switch": False, "wallet_balance": 100.0,
            "active_position": None, "active_positions": [], "pending_signal": None,
        })
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self._env_patch.stop()
        self.api.STATE_FILE = self._orig_state_file
        self.api.journal = self._orig_journal
        op._clear_settings_cache()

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

    def test_dashboard_change_lands_in_neon_store(self):
        code, payload = self._request("POST", "/api/operating-mode", {"mode": "autonomous"})
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["neon_sync"], "ok")
        self.assertEqual(self.fake.store["operating_mode"], "autonomous")

    def test_status_reflects_other_deployments_neon_write(self):
        # Simulate the cloud runner (or any other deployment) having set
        # the shared mode in Neon behind this API's back.
        self.fake.store["operating_mode"] = "expert"
        op._clear_settings_cache()
        code, payload = self._request("GET", "/api/status")
        self.assertEqual(code, 200)
        self.assertEqual(payload["operating_mode"], "expert")
        self.assertEqual(payload["settings_source"], "neon")


if __name__ == "__main__":
    unittest.main()
