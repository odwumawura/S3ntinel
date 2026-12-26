"""Execution-mode authority: paper vs live.

Single source of truth (docs/EXECUTION_MODE_ARCHITECTURE.md §5):

    The environment is the ceiling; state is the memory;
    paper is the fallback; the UI only ever displays what the API reports.

- ``EXECUTION_MODE`` env var is the *ceiling*: live is forbidden unless it
  is explicitly set to ``live``.
- ``engine_state.json``'s ``execution_mode`` key is the *memory*: the last
  confirmed mode.
- Missing/corrupt/invalid state always falls back to ``paper``.
- Live additionally requires an exchange adapter. None exists yet
  (Phase 3), so with no adapter the effective mode is *always* ``paper``
  regardless of env or state — the invariant asserted by the tests.

No other module may infer mode from a request body, a UI flag, or a
caller-supplied value; every gate goes through here.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from s3ntinel.config import settings

PAPER = "paper"
LIVE = "live"
VALID_MODES = (PAPER, LIVE)

LIVE_MODE_FORBIDDEN = "live_mode_forbidden"
LIVE_MODE_UNAVAILABLE = "live_mode_unavailable"

ENV_VAR = "EXECUTION_MODE"
STATE_FILENAME = "engine_state.json"


def _env_mapping(env: dict | None) -> dict:
    return os.environ if env is None else env


def env_ceiling(env: dict | None = None) -> str | None:
    """The mode the environment permits, or ``None`` when unset/invalid."""
    raw = str(_env_mapping(env).get(ENV_VAR, "") or "").strip().lower()
    return raw if raw in VALID_MODES else None


def _state_path(state_path: str | Path | None = None) -> Path:
    return Path(state_path) if state_path is not None else settings.state_dir / STATE_FILENAME


def read_state_mode(state_path: str | Path | None = None) -> str:
    """Persisted mode from engine_state.json; ``paper`` on any problem."""
    try:
        data = json.loads(_state_path(state_path).read_text(encoding="utf-8"))
    except Exception:
        return PAPER
    if isinstance(data, dict):
        value = str(data.get("execution_mode") or "").strip().lower()
        if value in VALID_MODES:
            return value
    return PAPER


def live_adapter_available() -> bool:
    """Whether a real exchange adapter is configured. Phase 3 adds one.

    Until an adapter exists this is always ``False``, which makes live
    unreachable no matter what env or state say (docs §6 invariant).
    """
    return False


# Backwards-friendly alias used by the Phase 3 sketch in the design doc.
adapter_available = live_adapter_available


def get_live_block_reason(env: dict | None = None) -> tuple[str, str] | None:
    """``(error_code, reason)`` if live cannot be entered right now, else None."""
    if env_ceiling(env) != LIVE:
        return (LIVE_MODE_FORBIDDEN, "EXECUTION_MODE env not set to live")
    if not live_adapter_available():
        return (LIVE_MODE_UNAVAILABLE, "no exchange adapter configured")
    return None


def live_allowed(env: dict | None = None) -> bool:
    """True only if live could actually be switched on (env + adapter)."""
    return get_live_block_reason(env) is None


def get_effective_mode(
    env: dict | None = None,
    state_path: str | Path | None = None,
) -> str:
    """The mode every gate must obey. Fail-safe: ``paper`` unless live is
    confirmed by state, permitted by the env ceiling, and backed by an
    exchange adapter."""
    if read_state_mode(state_path) != LIVE:
        return PAPER
    if get_live_block_reason(env) is not None:
        return PAPER
    return LIVE


def get_mode_payload(
    env: dict | None = None,
    state_path: str | Path | None = None,
) -> dict[str, Any]:
    """The mode fields exposed by ``GET /api/status`` (docs §7.1)."""
    effective = get_effective_mode(env=env, state_path=state_path)
    block = get_live_block_reason(env)
    return {
        "execution_mode": effective,
        "mode": effective,
        "live_allowed": block is None,
        "live_block_reason": None if block is None else block[1],
        "simulated": effective == PAPER,
    }


def _write_state_mode(mode: str, state_path: str | Path | None = None) -> bool:
    path = _state_path(state_path)
    data: dict[str, Any] = {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded
    except Exception:
        data = {}
    data["execution_mode"] = mode
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False


def request_mode(
    target: str,
    env: dict | None = None,
    state_path: str | Path | None = None,
) -> dict[str, Any]:
    """Request a mode transition (docs §7.2).

    Switching to ``paper`` always succeeds. Switching to ``live`` is
    clamped by the env ceiling and the adapter check; a blocked request
    leaves state untouched and reports a machine-readable ``error`` plus a
    human-readable ``reason``.
    """
    normalized = str(target or "").strip().lower()
    effective = get_effective_mode(env=env, state_path=state_path)

    if normalized not in VALID_MODES:
        return {
            "ok": False,
            "error": "invalid_mode",
            "reason": f"target must be 'paper' or 'live', got {target!r}",
            "execution_mode": effective,
            "mode": effective,
            "simulated": effective == PAPER,
        }

    if normalized == PAPER:
        if not _write_state_mode(PAPER, state_path):
            return {
                "ok": False,
                "error": "state_write_failed",
                "reason": "could not persist execution_mode to engine_state.json",
                "execution_mode": effective,
                "mode": effective,
                "simulated": effective == PAPER,
            }
        return {
            "ok": True,
            "execution_mode": PAPER,
            "mode": PAPER,
            "simulated": True,
            "live_allowed": live_allowed(env),
            "live_block_reason": (get_live_block_reason(env) or (None, None))[1],
        }

    block = get_live_block_reason(env)
    if block is not None:
        code, reason = block
        return {
            "ok": False,
            "error": code,
            "reason": reason,
            "execution_mode": effective,
            "mode": effective,
            "simulated": effective == PAPER,
            "live_allowed": False,
            "live_block_reason": reason,
        }

    if not _write_state_mode(LIVE, state_path):
        return {
            "ok": False,
            "error": "state_write_failed",
            "reason": "could not persist execution_mode to engine_state.json",
            "execution_mode": effective,
            "mode": effective,
            "simulated": effective == PAPER,
        }
    return {
        "ok": True,
        "execution_mode": LIVE,
        "mode": LIVE,
        "simulated": False,
        "live_allowed": True,
        "live_block_reason": None,
    }
