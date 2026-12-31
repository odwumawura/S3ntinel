"""Operating-mode authority: autonomy level + trading-type enablement (M4).

Companion to ``execution/mode.py`` (the paper/live ceiling). This module
owns two different questions:

- *Who may transact* — the autonomy level (USER_INTENT §2.11):
  ``autonomous`` (engine acts within the risk rules), ``copilot``
  (engine proposes, human approves and picks the type), ``expert``
  (full human control, including manual paper entry via the API).
- *Which types are enabled* — spot / futures / meme user settings
  (USER_INTENT §2.23). Futures paper is M7: the preference can be
  stored, but ``SUPPORTED_TYPES`` stays False until that loop exists,
  so enabling it never pretends to trade what does not exist.

Owner law baked in here and in the callers:

- **Meme execution ALWAYS requires explicit user approval** — in every
  mode, including Autonomous (§2.11). Enforced by the single-use
  approval-token flow in ``api.py`` (``create_meme_approval`` /
  ``consume_meme_approval`` below), never by UI hiding (gate 6).
- Missing/corrupt/invalid state fails closed to **Co-Pilot** (human
  approves) with spot+meme enabled and futures disabled. This matches
  the scheduled cloud runner, which already does not auto-execute.
- Legacy UI levels are mapped, not deleted (§2.21): ``lite`` /
  ``autopilot`` → Autonomous, ``pro`` → Expert.

State lives in ``engine_state.json`` (same file as the execution mode)
under ``operating_mode`` / ``enabled_types`` / ``pending_meme_approval`` — plus, since M4.1, a shared Neon copy of ``operating_mode`` /
``enabled_types`` (``engine_settings`` table) so the Render dashboard/API
and the GitHub Actions cloud runner obey ONE setting. Neon wins when
present (30s cache); the local file is the fallback; meme approval
tokens deliberately stay local-only.
Callers audit changes through the journal; the journal stamps the
operating mode on every entry. The UI only ever displays what the API
reports from here — it never decides locally.
"""
from __future__ import annotations

import json
import secrets
import time
from pathlib import Path
from typing import Any

from s3ntinel.config import settings
from s3ntinel.db.neon import get_neon_client
from s3ntinel.execution.mode import PAPER

AUTONOMOUS = "autonomous"
COPILOT = "copilot"
EXPERT = "expert"
VALID_OPERATING_MODES = (AUTONOMOUS, COPILOT, EXPERT)
DEFAULT_OPERATING_MODE = COPILOT

OPERATING_MODE_LABELS = {
    AUTONOMOUS: "Autonomous",
    COPILOT: "Co-Pilot",
    EXPERT: "Expert",
}

# Legacy UI level names (§2.21 mapping) -> canonical owner names.
MODE_ALIASES = {
    "autonomous": AUTONOMOUS,
    "autopilot": AUTONOMOUS,
    "auto-pilot": AUTONOMOUS,
    "auto_pilot": AUTONOMOUS,
    "lite": AUTONOMOUS,
    "copilot": COPILOT,
    "co-pilot": COPILOT,
    "co_pilot": COPILOT,
    "expert": EXPERT,
    "pro": EXPERT,
}

SPOT = "spot"
FUTURES = "futures"
MEME = "meme"
VALID_TYPES = (SPOT, FUTURES, MEME)
DEFAULT_ENABLED_TYPES = {SPOT: True, FUTURES: False, MEME: True}
# What the engine can actually execute today. Futures flips True only
# when the M7 paper loop lands; until then it is a stored preference.
SUPPORTED_TYPES = {SPOT: True, FUTURES: False, MEME: True}

STATE_FILENAME = "engine_state.json"  # same file execution.mode uses

MEME_APPROVAL_TTL_SECONDS = 600

# --- Bounded Autonomous meme auto-entry lane (owner, 2026-12-31). ---
# Owner revision of the "memes always need approval" law, scoped to
# this lane ONLY: in Autonomous mode the sniper worker may enter a
# qualifying gem WITHOUT waiting for the human, but only while every
# hard limit below holds; breaching any limit falls back to the
# human approval-token flow (faster-seek throttle applies there).
# The HTTP execute endpoint is unchanged — it still always requires
# an approval token. Auto entry is paper-only (the executor is a
# paper simulation); live memes remain human-approved regardless.
# Limits are code constants, not settings: they are safety ceilings,
# not preferences.
AUTO_MEME_SIZE_USD = 10.0                # per entry (== micro-risk cap)
AUTO_MEME_MAX_ENTRIES_PER_DAY = 3
AUTO_MEME_MAX_DAY_EXPOSURE_USD = 30.0    # sum of auto sizes entered today
AUTO_MEME_DAILY_LOSS_CAP_USD = 20.0      # realized meme losses today (journal)
AUTO_MEME_MAX_RISK_SCORE = 25            # gem audit risk ceiling (re-checked)
AUTO_MEME_MIN_LIQUIDITY_USD = 10_000.0   # thin pools are slippage traps

# Machine-readable auto-lane refusal reasons.
REASON_AUTO_MODE = "auto_meme_requires_autonomous"
REASON_AUTO_LIVE = "auto_meme_paper_only"
REASON_AUTO_KILL = "auto_meme_kill_switch"
REASON_AUTO_TYPE_DISABLED = "auto_meme_type_disabled"
REASON_AUTO_SLOT = "auto_meme_slot_occupied"
REASON_AUTO_RISK = "auto_meme_risk_score"
REASON_AUTO_LIQUIDITY = "auto_meme_liquidity"
REASON_AUTO_DAY_COUNT = "auto_meme_daily_count"
REASON_AUTO_DAY_EXPOSURE = "auto_meme_daily_exposure"
REASON_AUTO_DAY_LOSS = "auto_meme_daily_loss_cap"

# Machine-readable refusal reasons (shared by daemon + API).
REASON_REQUIRES_APPROVAL = "operating_mode_requires_approval"
REASON_TYPE_DISABLED = "type_disabled"
REASON_TYPE_NOT_SUPPORTED = "type_not_supported"
REASON_LIVE_UNAVAILABLE = "live_mode_unavailable"


def _state_path(state_path: str | Path | None = None) -> Path:
    return Path(state_path) if state_path is not None else settings.state_dir / STATE_FILENAME


def _read_state_file(state_path: str | Path | None = None) -> dict[str, Any]:
    try:
        data = json.loads(_state_path(state_path).read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _write_state_updates(updates: dict[str, Any], state_path: str | Path | None = None) -> bool:
    """Merge ``updates`` into engine_state.json atomically, preserving
    every other key (mode.py / api.py own the same file)."""
    path = _state_path(state_path)
    data = _read_state_file(state_path)
    data.update(updates)
    tmp_path = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp_path.replace(path)
        return True
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        return False


def normalize_mode(value: Any) -> str | None:
    """Canonical operating mode for any accepted spelling, else None."""
    if not isinstance(value, str):
        return None
    return MODE_ALIASES.get(value.strip().lower())


def _sanitize_enabled_types(raw: Any) -> dict[str, bool]:
    enabled = dict(DEFAULT_ENABLED_TYPES)
    if isinstance(raw, dict):
        for key in VALID_TYPES:
            if isinstance(raw.get(key), bool):
                enabled[key] = raw[key]
    return enabled


# ----------------------------------------------------------------------
# Shared-settings sync (M4.1): Neon is the single source of truth for
# operating_mode + enabled_types across deployments. The local
# engine_state.json remains the fallback when Neon is
# unconfigured/unreachable. Meme approval tokens intentionally stay
# local-only (minutes-lived, single-deployment flow).
# ----------------------------------------------------------------------

SETTINGS_CACHE_TTL_SECONDS = 30.0


def _neon_client():
    """Neon client factory (patch point for tests).

    Returns None when sync is off (no DATABASE_URL / psycopg2), which
    every caller treats as "local file only". Never raises.
    """
    try:
        client = get_neon_client()
        return client if client.is_configured else None
    except Exception:
        return None


_settings_cache: dict[str, Any] = {"path": None, "state": None, "fetched_at": 0.0, "source": "local"}


def _clear_settings_cache() -> None:
    _settings_cache.update({"path": None, "state": None, "fetched_at": 0.0, "source": "local"})


def _copy_operating_state(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "operating_mode": state["operating_mode"],
        "enabled_types": dict(state["enabled_types"]),
    }


def _local_operating_state(state_path: str | Path | None = None) -> dict[str, Any]:
    data = _read_state_file(state_path)
    normalized = normalize_mode(data.get("operating_mode"))
    return {
        "operating_mode": normalized or DEFAULT_OPERATING_MODE,
        "enabled_types": _sanitize_enabled_types(data.get("enabled_types")),
    }


def _read_neon_operating_state() -> dict[str, Any] | None:
    """Shared settings from Neon, or None when unavailable/empty.

    Per-key precedence: a Neon value wins over the local file; keys
    Neon has never heard of fall back locally. Any read failure returns
    None (caller falls back locally — never raises, and never invents
    a more-autonomous mode than the local file says).
    """
    client = _neon_client()
    if client is None:
        return None
    try:
        raw_mode = client.get_engine_setting("operating_mode")
        raw_types = client.get_engine_setting("enabled_types")
    except Exception:
        return None
    if raw_mode is None and raw_types is None:
        return None
    base = _local_operating_state(None)
    mode = normalize_mode(raw_mode) or base["operating_mode"]
    types = base["enabled_types"]
    if raw_types is not None:
        try:
            parsed = json.loads(raw_types)
        except Exception:
            parsed = None
        if isinstance(parsed, dict):
            types = _sanitize_enabled_types(parsed)
    return {"operating_mode": mode, "enabled_types": types}


def get_operating_state(state_path: str | Path | None = None) -> dict[str, Any]:
    """Effective operating state.

    Default path: Neon (cached 30s, keyed by state-file path) with local
    fallback. An explicit ``state_path`` always means "this file only"
    (tests and tooling stay deterministic and offline).
    """
    if state_path is not None:
        return _local_operating_state(state_path)
    cache_key = str(_state_path(None))
    cached = _settings_cache.get("state")
    if (
        cached is not None
        and _settings_cache.get("path") == cache_key
        and (time.monotonic() - float(_settings_cache.get("fetched_at") or 0.0)) <= SETTINGS_CACHE_TTL_SECONDS
    ):
        return _copy_operating_state(cached)
    neon_state = _read_neon_operating_state()
    if neon_state is not None:
        state, source = neon_state, "neon"
    else:
        state, source = _local_operating_state(None), "local"
    _settings_cache.update({
        "path": cache_key,
        "state": _copy_operating_state(state),
        "fetched_at": time.monotonic(),
        "source": source,
    })
    return _copy_operating_state(state)


def get_operating_mode(state_path: str | Path | None = None) -> str:
    """Effective autonomy level; Co-Pilot on any problem (fail closed)."""
    return get_operating_state(state_path)["operating_mode"]


def get_enabled_types(state_path: str | Path | None = None) -> dict[str, bool]:
    return get_operating_state(state_path)["enabled_types"]


def get_operating_payload(state_path: str | Path | None = None) -> dict[str, Any]:
    """The operating-mode fields exposed by ``GET /api/status``."""
    current = get_operating_state(state_path)
    source = "local" if state_path is not None else _settings_cache.get("source", "local")
    return {
        **current,
        "operating_mode_label": OPERATING_MODE_LABELS[current["operating_mode"]],
        "supported_types": dict(SUPPORTED_TYPES),
        "settings_source": source,
    }


def auto_exec_allowed(
    *,
    operating_mode: str,
    enabled_types: dict[str, bool],
    effective_execution_mode: str,
    live_adapter: bool,
) -> tuple[bool, str | None]:
    """Pure gate for engine auto-execution (the mode x type matrix core).

    Only Autonomous may auto-execute, only enabled+implemented types,
    and only inside the paper/live ceiling. Returns ``(allowed, reason)``
    with a machine-readable reason when refused. This gate is only
    ever consulted for daemon spot signals. Meme execution via the
    HTTP endpoint always needs the approval token flow in every
    mode; the one bounded exception is the worker's Autonomous
    auto-entry lane (paper-only, hard-limited — see
    ``meme_auto_entry_decision``), which never touches this endpoint.
    """
    if operating_mode != AUTONOMOUS:
        return False, REASON_REQUIRES_APPROVAL
    if not enabled_types.get(SPOT, True):
        return False, REASON_TYPE_DISABLED
    if effective_execution_mode != PAPER and not live_adapter:
        return False, REASON_LIVE_UNAVAILABLE
    return True, None


def meme_auto_entry_decision(
    *,
    operating_mode: str,
    effective_mode: str,
    kill_switch: bool,
    meme_enabled: bool,
    has_active_moonbag: bool,
    risk_score: int | None,
    liquidity_usd: float | None,
    auto_entries_today: int,
    auto_exposure_today_usd: float,
    realized_meme_losses_today_usd: float,
    season_active: bool = False,
) -> dict[str, Any]:
    """Pure gate for the bounded Autonomous meme auto-entry lane.

    Returns ``{"allowed", "reasons", "size_usd"}``. Every hard limit
    is independent: any breach denies (ALL breached reasons returned,
    for logs/cards). Unknown inputs (risk/liquidity ``None``) deny —
    the lane never guesses. Denial is not an error: the caller falls
    back to seeking human approval.
    """
    reasons: list[str] = []
    # Autonomous auto lane, or Training Season lane (B2: season memes
    # auto-fire as tagged evidence under the same hard limits).
    if str(operating_mode or "").strip().lower() != AUTONOMOUS \
            and not season_active:
        reasons.append(REASON_AUTO_MODE)
    if str(effective_mode or "").strip().lower() != PAPER:
        reasons.append(REASON_AUTO_LIVE)
    if kill_switch:
        reasons.append(REASON_AUTO_KILL)
    if not meme_enabled:
        reasons.append(REASON_AUTO_TYPE_DISABLED)
    if has_active_moonbag:
        reasons.append(REASON_AUTO_SLOT)
    if risk_score is None or int(risk_score) > AUTO_MEME_MAX_RISK_SCORE:
        reasons.append(REASON_AUTO_RISK)
    if liquidity_usd is None or float(liquidity_usd) < AUTO_MEME_MIN_LIQUIDITY_USD:
        reasons.append(REASON_AUTO_LIQUIDITY)
    if int(auto_entries_today) >= AUTO_MEME_MAX_ENTRIES_PER_DAY:
        reasons.append(REASON_AUTO_DAY_COUNT)
    if float(auto_exposure_today_usd) + AUTO_MEME_SIZE_USD > AUTO_MEME_MAX_DAY_EXPOSURE_USD:
        reasons.append(REASON_AUTO_DAY_EXPOSURE)
    if float(realized_meme_losses_today_usd) >= AUTO_MEME_DAILY_LOSS_CAP_USD:
        reasons.append(REASON_AUTO_DAY_LOSS)
    return {"allowed": not reasons, "reasons": reasons,
            "size_usd": AUTO_MEME_SIZE_USD}


def request_operating_mode(
    *,
    mode: Any = None,
    enabled_types: Any = None,
    state_path: str | Path | None = None,
) -> dict[str, Any]:
    """Request an operating-mode / type-enablement change.

    Partial updates: pass ``mode`` and/or ``enabled_types``. Invalid
    input is rejected with state untouched. Callers journal the change
    (``OPERATING_MODE_CHANGED`` / ``TYPE_SETTINGS_CHANGED``).
    """
    current = get_operating_state(state_path)
    new_mode = current["operating_mode"]
    new_types = dict(current["enabled_types"])

    if mode is not None:
        normalized = normalize_mode(mode)
        if normalized is None:
            return {
                "ok": False,
                "error": "invalid_operating_mode",
                "reason": f"mode must be one of {VALID_OPERATING_MODES} (legacy aliases accepted), got {mode!r}",
                **current,
            }
        new_mode = normalized

    if enabled_types is not None:
        if not isinstance(enabled_types, dict):
            return {
                "ok": False,
                "error": "invalid_enabled_types",
                "reason": "enabled_types must be an object like {\"spot\": true, \"meme\": true}",
                **current,
            }
        for key, value in enabled_types.items():
            if key not in VALID_TYPES:
                return {
                    "ok": False,
                    "error": "unknown_trade_type",
                    "reason": f"unknown trade type {key!r}; valid types are {VALID_TYPES}",
                    **current,
                }
            if not isinstance(value, bool):
                return {
                    "ok": False,
                    "error": "invalid_enabled_types",
                    "reason": f"enabled_types[{key!r}] must be true/false, got {value!r}",
                    **current,
                }
            new_types[key] = value

    mode_changed = new_mode != current["operating_mode"]
    types_changed = new_types != current["enabled_types"]

    neon_sync = "unconfigured"
    settings_source = "local"
    if mode_changed or types_changed:
        updates: dict[str, Any] = {}
        if mode_changed:
            updates["operating_mode"] = new_mode
        if types_changed:
            updates["enabled_types"] = new_types
        if not _write_state_updates(updates, state_path):
            return {
                "ok": False,
                "error": "state_write_failed",
                "reason": "could not persist operating_mode to engine_state.json",
                "neon_sync": "skipped",
                "settings_source": "local",
                **current,
            }
        # M4.1: mirror to Neon (single source of truth across
        # deployments). The local write already succeeded, so a Neon
        # failure degrades sync reporting instead of failing the
        # owner's request — this deployment keeps working locally.
        if state_path is None:
            client = _neon_client()
            if client is None:
                neon_sync = "unconfigured"
            else:
                try:
                    ok = True
                    if mode_changed:
                        ok = bool(client.set_engine_setting("operating_mode", new_mode)) and ok
                    if types_changed:
                        ok = bool(client.set_engine_setting("enabled_types", json.dumps(new_types))) and ok
                    neon_sync = "ok" if ok else "failed"
                except Exception:
                    neon_sync = "failed"
            if neon_sync == "ok":
                settings_source = "neon"
        # Refresh the cache so this process (journal stamps, /api/status)
        # sees the new values immediately instead of after the TTL.
        _settings_cache.update({
            "path": str(_state_path(state_path)),
            "state": {"operating_mode": new_mode, "enabled_types": dict(new_types)},
            "fetched_at": time.monotonic(),
            "source": settings_source,
        })
    else:
        if state_path is None and _neon_client() is not None:
            neon_sync = "ok"
            settings_source = _settings_cache.get("source", "local")

    return {
        "ok": True,
        "operating_mode": new_mode,
        "operating_mode_label": OPERATING_MODE_LABELS[new_mode],
        "enabled_types": new_types,
        "supported_types": dict(SUPPORTED_TYPES),
        "mode_changed": mode_changed,
        "types_changed": types_changed,
        "previous_operating_mode": current["operating_mode"],
        "previous_enabled_types": current["enabled_types"],
        "neon_sync": neon_sync,
        "settings_source": settings_source,
    }


# ----------------------------------------------------------------------
# Meme approval tokens (owner law: memes always need user approval)
# ----------------------------------------------------------------------

def create_meme_approval(
    address: str,
    amount_usd: float,
    *,
    state_path: str | Path | None = None,
    ttl_seconds: int = MEME_APPROVAL_TTL_SECONDS,
) -> dict[str, Any]:
    """Mint a single-use approval bound to (address, amount).

    Called only by the user-facing ``POST /api/sniper/approve`` endpoint.
    No engine/autonomous path calls this — that is the structural half
    of the meme-approval law; the token check is the enforcement half.
    """
    now = time.time()
    approval = {
        "token": secrets.token_urlsafe(24),
        "address": str(address),
        "amount_usd": round(float(amount_usd), 2),
        "created_at": now,
        "expires_at": now + float(ttl_seconds),
    }
    _write_state_updates({"pending_meme_approval": approval}, state_path)
    return approval


def consume_meme_approval(
    token: Any,
    address: str,
    amount_usd: float,
    *,
    state_path: str | Path | None = None,
) -> tuple[bool, str | None]:
    """Validate + burn a meme approval token.

    Returns ``(True, None)`` and clears the slot on success (single-use).
    An expired token is also cleared. A mismatched token/address/amount
    leaves the slot intact for a corrected retry within the TTL.
    Reasons: ``meme_approval_required`` | ``meme_approval_expired`` |
    ``meme_approval_mismatch``.
    """
    pending = _read_state_file(state_path).get("pending_meme_approval")
    if not token or not isinstance(pending, dict) or not pending.get("token"):
        return False, "meme_approval_required"
    try:
        expires_at = float(pending.get("expires_at") or 0)
    except Exception:
        expires_at = 0.0
    if time.time() > expires_at:
        _write_state_updates({"pending_meme_approval": None}, state_path)
        return False, "meme_approval_expired"
    try:
        amount_ok = round(float(amount_usd), 2) == round(float(pending.get("amount_usd")), 2)
    except Exception:
        amount_ok = False
    if str(token) != str(pending.get("token")) or str(address) != str(pending.get("address")) or not amount_ok:
        return False, "meme_approval_mismatch"
    _write_state_updates({"pending_meme_approval": None}, state_path)
    return True, None
