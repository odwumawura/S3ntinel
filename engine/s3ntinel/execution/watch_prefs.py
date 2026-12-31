"""Dashboard watchlist stars, engine-side (owner bugfix, 2026-12-31).

Stars used to live in browser localStorage — per-device by design,
despite the Watchlist page promising phone/desktop parity. They now
live here, beside `price_alerts.json`, so a star set on any device
survives refreshes and shows up everywhere. Shape on disk:
`{"stars": {"BTCUSDT": true, "binance:abc123": false, ...}}`.

Semantics:
- Reads fail soft: missing/corrupt/unreadable file reads as
  DEFAULT_STARS (BTC/ETH starred — the dashboard's long-standing
  defaults), never an invented or partial map.
- Explicit `false` entries are preserved, so unstarring a default
  survives too. The defaults only seed when NO entry is stored.
- Only strict bools are kept; ids are bounded strings; the map is
  capped (false entries trimmed first) so it can't grow unbounded.
- Writes are atomic via a unique tmp file under a module lock
  (season-store precedent), so concurrent handler threads across
  devices can't interleave a write.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from s3ntinel.config import settings

STATE_FILENAME = "watch_prefs.json"  # beside price_alerts.json
DEFAULT_STARS: dict[str, bool] = {"BTCUSDT": True, "ETHUSDT": True}
MAX_ID_LEN = 200
MAX_ENTRIES = 1000

_LOCK = threading.RLock()


def _state_path(state_path: str | Path | None = None) -> Path:
    return (Path(state_path) if state_path is not None
            else settings.state_dir / STATE_FILENAME)


def _normalize(raw: Any) -> dict[str, bool]:
    """Strict shape check: dict of bounded str -> bool. Anything else
    is dropped, never coerced (1/0/"true" are not stars)."""
    inner = raw.get("stars") if isinstance(raw, dict) else None
    if not isinstance(inner, dict):
        return {}
    out: dict[str, bool] = {}
    for key, val in inner.items():
        if not isinstance(key, str) or not isinstance(val, bool):
            continue
        key = key.strip()
        if not key or len(key) > MAX_ID_LEN:
            continue
        out[key] = val
    # Cap: explicit falses are the most expendable (their absence
    # reads as unstarred for pairs/candidates anyway; tracked meme
    # tokens default on via Telegram, handled dashboard-side).
    while len(out) > MAX_ENTRIES:
        oldest_false = next((k for k, v in out.items() if not v), None)
        if oldest_false is None:
            oldest_false = next(iter(out))
        del out[oldest_false]
    return out


def _read_stars(state_path: str | Path | None = None) -> dict[str, bool]:
    try:
        loaded = json.loads(_state_path(state_path).read_text(encoding="utf-8"))
    except Exception:
        loaded = None
    stars = _normalize(loaded)
    return stars if stars else dict(DEFAULT_STARS)


def _write_stars(stars: dict[str, bool],
                 state_path: str | Path | None = None) -> None:
    path = _state_path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps({"stars": stars}, indent=2), encoding="utf-8")
    tmp.replace(path)


def get_watch_prefs(state_path: str | Path | None = None) -> dict[str, Any]:
    """Current stars map. Never raises on a corrupt/missing file."""
    with _LOCK:
        return {"stars": _read_stars(state_path)}


def set_star(item_id: Any, starred: Any,
             state_path: str | Path | None = None) -> dict[str, Any]:
    """Set one star (True/False) and return the full updated prefs.
    Raises ValueError on a malformed id or non-bool `starred`."""
    if not isinstance(item_id, str) or not item_id.strip():
        raise ValueError("id must be a non-empty string")
    item_id = item_id.strip()
    if len(item_id) > MAX_ID_LEN:
        raise ValueError(f"id must be at most {MAX_ID_LEN} characters")
    if not isinstance(starred, bool):
        raise ValueError("starred must be true or false")
    with _LOCK:
        stars = _read_stars(state_path)
        stars[item_id] = starred
        stars = _normalize({"stars": stars})
        _write_stars(stars, state_path)
        return {"stars": stars}
