"""Engine-state durability for money/positions (owner, 2027-01-02).

``engine_state.json`` holds the paper wallet (``wallet_balance``),
open positions (``active_position`` / ``active_positions`` /
``active_moonbag``) and the kill switch. On Render the disk is
ephemeral and only the *journal* was restored from Neon — so every
deploy silently reset the wallet to the $100 starting equity,
orphaned the open moonbag (worker exit management lost its
position), and cleared the kill switch. Paper or not, money state
must not reset on deploy.

Fix shape (mirrors the M4.1 operating-mode Neon pattern):
- ``save_engine_state`` pushes an allowlisted snapshot to the
  ``engine_settings`` KV table (``engine_state_snapshot_v1``),
  hash-deduped and throttled, fail-soft.
- Startup (render_entry, before any writer thread) restores the
  newest snapshot when it is newer than the local file.

Deliberately excluded from snapshots:
- ``pending_meme_approval`` — single-use approval tokens stay
  local-only (existing law, operating_mode.py): a deploy kills
  in-flight approvals, never persists token material to Neon.
- ``pending_signal`` — transient; the daemon re-derives it.
- execution/operating mode fields — stamped by their own
  authorities on every read (``_with_mode_fields``), with their
  own Neon keys for operating_mode/enabled_types.

Residual window: the push throttle (10s) means a deploy landing
within seconds of the last save can restore the previous snapshot;
the journal (durable, hash-synced) remains the trade source of
truth and is unaffected.
"""
from __future__ import annotations

import hashlib
import json
import math
import threading
import time
from pathlib import Path
from typing import Any

SNAPSHOT_KEY = "engine_state_snapshot_v1"
PUSH_MIN_INTERVAL_SECONDS = 10.0

_EXCLUDED_FIELDS = frozenset({
    "pending_meme_approval",
    "pending_signal",
    "execution_mode",
    "operating_mode",
    "operating_mode_label",
    "enabled_types",
    "supported_types",
    "settings_source",
})

_LOCK = threading.Lock()
_LAST_PUSH_AT = 0.0
_LAST_HASH = ""


def reset_push_cache() -> None:
    """Test/maintenance hook: forget throttle+hash state."""
    global _LAST_PUSH_AT, _LAST_HASH
    with _LOCK:
        _LAST_PUSH_AT = 0.0
        _LAST_HASH = ""


def _neon_client(client: Any = None) -> Any:
    if client is not None:
        return client
    from s3ntinel.db.neon import get_neon_client
    return get_neon_client()


def snapshot_payload(st: dict[str, Any], saved_at: float | None = None) -> dict[str, Any]:
    """Allowlisted, JSON-safe copy of engine state for storage."""
    from s3ntinel.db.neon import _json_safe

    state = {k: _json_safe(v) for k, v in dict(st or {}).items()
             if k not in _EXCLUDED_FIELDS}
    return {
        "saved_at": float(saved_at if saved_at is not None else time.time()),
        "state": state,
    }


def _payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload.get("state") or {}, sort_keys=True,
                           allow_nan=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def push_state_snapshot(st: dict[str, Any], client: Any = None,
                        force: bool = False) -> bool:
    """Push the allowlisted snapshot to Neon. Hash-deduped and
    throttled (10s) unless forced. Never raises."""
    global _LAST_PUSH_AT, _LAST_HASH
    try:
        payload = snapshot_payload(st)
        digest = _payload_hash(payload)
        now = time.time()
        with _LOCK:
            if not force and digest == _LAST_HASH:
                return False
            if not force and now - _LAST_PUSH_AT < PUSH_MIN_INTERVAL_SECONDS:
                return False
        blob = json.dumps(payload, allow_nan=False)
        ok = bool(_neon_client(client).set_engine_setting(SNAPSHOT_KEY, blob))
        if ok:
            with _LOCK:
                _LAST_PUSH_AT = now
                _LAST_HASH = digest
        return ok
    except Exception as e:  # snapshot must never break a state save
        print(f"[neon sync] engine state snapshot skipped: {type(e).__name__}")
        return False


def fetch_state_snapshot(client: Any = None) -> dict[str, Any] | None:
    """Stored snapshot payload, or None (unconfigured/absent/corrupt)."""
    try:
        raw = _neon_client(client).get_engine_setting(SNAPSHOT_KEY)
        if not raw:
            return None
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return None
        saved_at = payload.get("saved_at")
        state = payload.get("state")
        if not isinstance(state, dict):
            return None
        if isinstance(saved_at, bool) or not isinstance(saved_at, (int, float)) \
                or not math.isfinite(float(saved_at)):
            return None
        return {"saved_at": float(saved_at), "state": state}
    except Exception:
        return None


def _wallet_ok(state: dict[str, Any]) -> bool:
    """A snapshot whose wallet is present-but-corrupt must never
    clobber local state (restore aborts; local default applies)."""
    wallet = state.get("wallet_balance")
    if wallet is None:
        return True  # absent: defaults supply initial equity on read
    return (isinstance(wallet, (int, float)) and not isinstance(wallet, bool)
            and math.isfinite(float(wallet)))


def restore_state_snapshot(state_path: str | Path, client: Any = None) -> bool:
    """Restore the newest Neon snapshot into the local state file
    when it is newer than the local copy (or the local file is
    missing on ephemeral disk). Local-only fields (e.g. an in-flight
    meme approval token) survive the merge. Returns True if restored.
    Never raises."""
    try:
        snap = fetch_state_snapshot(client)
        if snap is None:
            return False
        snap_state = snap["state"]
        if not _wallet_ok(snap_state):
            print("[neon sync] engine state snapshot ignored: corrupt wallet_balance")
            return False
        path = Path(state_path)
        local: dict[str, Any] = {}
        local_mtime = 0.0
        if path.exists():
            local_mtime = path.stat().st_mtime
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    local = loaded
            except Exception:
                local = {}
        if local and snap["saved_at"] <= local_mtime:
            return False  # local file is at least as fresh
        merged = {**local, **snap_state}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(merged, indent=2, allow_nan=False),
                       encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception as e:
        print(f"[neon sync] engine state restore skipped: {type(e).__name__}")
        return False
