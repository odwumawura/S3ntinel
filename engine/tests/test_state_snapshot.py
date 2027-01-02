"""Engine-state durability (owner, 2027-01-02): deploys must not
reset the paper wallet to starting equity, orphan open positions,
or clear the kill switch.

Snapshots ride the engine_settings KV (Neon), pushed (throttled,
hash-deduped) from save_engine_state and restored at startup when
newer than the local file. Approval tokens and transient/mode
fields are deliberately excluded.
"""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from s3ntinel.execution import state_snapshot as snap


class FakeNeon:
    def __init__(self):
        self.store: dict[str, str] = {}
        self.writes = 0
        self.is_configured = True

    def set_engine_setting(self, key, value):
        self.writes += 1
        self.store[key] = value
        return True

    def get_engine_setting(self, key):
        return self.store.get(key)


STATE = {
    "wallet_balance": 87.5,
    "active_position": {"symbol": "ETHUSDT"},
    "active_positions": [{"symbol": "SOLUSDT"}],
    "active_moonbag": {"token_address": "MintA", "status": "ACTIVE"},
    "kill_switch": True,
    "pending_meme_approval": {"token_hash": "secret", "address": "MintA"},
    "pending_signal": {"symbol": "ETHUSDT"},
    "execution_mode": "paper",
    "operating_mode": "copilot",
    "enabled_types": {"spot": True},
}


class TestPayload(unittest.TestCase):
    def setUp(self):
        snap.reset_push_cache()

    def test_exclusions_and_inclusions(self):
        payload = snap.snapshot_payload(dict(STATE), saved_at=123.0)
        state = payload["state"]
        self.assertEqual(payload["saved_at"], 123.0)
        self.assertEqual(state["wallet_balance"], 87.5)
        self.assertEqual(state["active_moonbag"]["token_address"], "MintA")
        self.assertIs(state["kill_switch"], True)
        for dropped in ("pending_meme_approval", "pending_signal",
                        "execution_mode", "operating_mode", "enabled_types"):
            self.assertNotIn(dropped, state)

    def test_nonfinite_values_become_none_not_tokens(self):
        payload = snap.snapshot_payload({"wallet_balance": float("inf")})
        blob = json.dumps(payload, allow_nan=False)  # strict: must not raise
        self.assertNotIn("Infinity", blob)
        self.assertIsNone(payload["state"]["wallet_balance"])


class TestPushRestore(unittest.TestCase):
    def setUp(self):
        snap.reset_push_cache()
        self.fake = FakeNeon()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "engine_state.json"

    def test_round_trip_missing_local_file(self):
        self.assertTrue(snap.push_state_snapshot(dict(STATE), client=self.fake))
        self.assertTrue(snap.restore_state_snapshot(self.path, client=self.fake))
        restored = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(restored["wallet_balance"], 87.5)
        self.assertEqual(restored["active_moonbag"]["token_address"], "MintA")
        self.assertIs(restored["kill_switch"], True)
        self.assertNotIn("pending_meme_approval", restored)

    def test_restore_preserves_local_only_fields(self):
        self.assertTrue(snap.push_state_snapshot(dict(STATE), client=self.fake))
        self.path.write_text(json.dumps({
            "wallet_balance": 100.0,
            "pending_meme_approval": {"token_hash": "local-only"},
        }), encoding="utf-8")
        # Make the local file older than the snapshot.
        old = time.time() - 3600
        os.utime(self.path, (old, old))
        self.assertTrue(snap.restore_state_snapshot(self.path, client=self.fake))
        restored = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(restored["wallet_balance"], 87.5)  # snapshot wins
        self.assertEqual(restored["pending_meme_approval"]["token_hash"],
                         "local-only")  # local-only survives the merge

    def test_newer_local_file_wins(self):
        self.assertTrue(snap.push_state_snapshot(dict(STATE), client=self.fake))
        self.path.write_text(json.dumps({"wallet_balance": 55.0}), encoding="utf-8")
        future = time.time() + 3600
        os.utime(self.path, (future, future))
        self.assertFalse(snap.restore_state_snapshot(self.path, client=self.fake))
        restored = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(restored["wallet_balance"], 55.0)

    def test_corrupt_wallet_snapshot_never_clobbers(self):
        self.fake.store[snap.SNAPSHOT_KEY] = json.dumps({
            "saved_at": time.time() + 9999,
            "state": {"wallet_balance": "not-a-number"},
        })
        self.path.write_text(json.dumps({"wallet_balance": 66.0}), encoding="utf-8")
        self.assertFalse(snap.restore_state_snapshot(self.path, client=self.fake))
        restored = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(restored["wallet_balance"], 66.0)

    def test_push_hash_dedupe_and_throttle(self):
        self.assertTrue(snap.push_state_snapshot(dict(STATE), client=self.fake))
        # Identical payload: deduped by hash.
        self.assertFalse(snap.push_state_snapshot(dict(STATE), client=self.fake))
        self.assertEqual(self.fake.writes, 1)
        # Changed payload inside throttle window: skipped...
        changed = {**STATE, "wallet_balance": 10.0}
        self.assertFalse(snap.push_state_snapshot(changed, client=self.fake))
        self.assertEqual(self.fake.writes, 1)
        # ...unless forced.
        self.assertTrue(snap.push_state_snapshot(changed, client=self.fake, force=True))
        self.assertEqual(self.fake.writes, 2)


class TestSaveHookIntegration(unittest.TestCase):
    """save_engine_state mirrors to Neon; deleting the local file
    (simulated deploy) then restoring brings the wallet back."""

    def setUp(self):
        snap.reset_push_cache()
        self.fake = FakeNeon()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "engine_state.json"

    def test_deploy_round_trip(self):
        from s3ntinel import api

        with mock.patch.object(api, "STATE_FILE", self.path), \
             mock.patch("s3ntinel.db.neon.get_neon_client",
                        return_value=self.fake):
            api.save_engine_state({
                "kill_switch": True,
                "wallet_balance": 42.0,
                "active_position": None,
                "active_positions": [],
                "active_moonbag": {"token_address": "MintZ", "status": "ACTIVE"},
                "pending_meme_approval": {"token_hash": "never-persisted"},
            })
        stored = json.loads(self.fake.store[snap.SNAPSHOT_KEY])
        self.assertEqual(stored["state"]["wallet_balance"], 42.0)
        self.assertNotIn("pending_meme_approval", stored["state"])
        # Simulate deploy: ephemeral disk wiped.
        self.path.unlink()
        self.assertTrue(snap.restore_state_snapshot(self.path, client=self.fake))
        restored = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(restored["wallet_balance"], 42.0)
        self.assertIs(restored["kill_switch"], True)
        self.assertEqual(restored["active_moonbag"]["token_address"], "MintZ")


if __name__ == "__main__":
    unittest.main()
