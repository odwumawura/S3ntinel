"""Persistent meme-token tracking registry + Telegram star/skip handling.

Replaces the worker's volatile in-memory "seen" set (which forgot tokens
on restart/eviction and re-spammed them) with a durable lifecycle:

    alerted ──⭐ Star──▶ starred ──(2x/3x/5x/10x, -50%, rug-death)──▶ archived
       │
       └──⏭ Skip──▶ skipped ──(material improvement + brain OK)──▶ alerted (re-alert, once)

- ``alerted``:  Telegram card sent, awaiting the operator's decision.
  Re-sightings update the record silently — never a second card.
- ``starred``:  tracked. The worker re-audits it each cycle and sends
  *milestone* updates only (2x/3x/5x/10x, -50% drawdown, rug-death).
- ``skipped``:  suppressed. Re-alerted only when the audit materially
  improves (risk ↓ ≥15, liquidity ≥2×/$50k, or price ≥2× since the skip,
  still risk ≤25) **and** the brain layer approves (real LLM when
  configured, otherwise the deterministic audit criteria — see § in
  docs/MEME_TOKEN_TRACKING.md), at most one re-alert attempt per hour.
- ``archived``: dead/rugged or tracking stopped. Terminal, never shown.

Storage: local JSON file is primary (instant writes; hunter-speed
reads); dirty records batch-sync to the Neon table
``meme_token_tracking`` every MEME_TRACK_SYNC_SECONDS (default
10 min — spaced past Neon's idle autosuspend so free-tier compute
sleeps between syncs) and immediately on operator decisions.
Startup/periodic pulls merge Neon → local by recency, so the
registry survives Render restarts (ephemeral FS) as long as
DATABASE_URL is set. All transitions are idempotent, which makes
Telegram update replays after a restart harmless.
"""
from __future__ import annotations

import html
import json
import math
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from s3ntinel.config import settings
from s3ntinel.db.neon import get_neon_client
from s3ntinel.execution.mode import get_effective_mode
from s3ntinel.modes.sniper.scanner import scan_onchain_token

STATE_ALERTED = "alerted"
STATE_STARRED = "starred"
STATE_SKIPPED = "skipped"
STATE_ARCHIVED = "archived"
VALID_STATES = (STATE_ALERTED, STATE_STARRED, STATE_SKIPPED, STATE_ARCHIVED)

MILESTONE_MULTIPLES = (10, 5, 3, 2)
REALERT_COOLDOWN_SECONDS = 3600
MAX_CALLBACK_TEXT = 200

# Batched Neon sync: local JSON is primary (instant writes); dirty
# records push to Neon every MEME_TRACK_SYNC_SECONDS (default 10 min).
# The spacing must exceed Neon's 5-minute idle autosuspend so the free
# compute sleeps between syncs instead of burning CU-hours 24/7 from
# the hunter's 25s cycle. Operator decisions (star/skip/stop) sync
# immediately — they are rare and human-paced.
SYNC_INTERVAL_ENV = "MEME_TRACK_SYNC_SECONDS"
DEFAULT_SYNC_INTERVAL_SECONDS = 600
MIN_SYNC_INTERVAL_SECONDS = 60
MAX_SYNC_INTERVAL_SECONDS = 3600


def parse_sync_interval(raw) -> int:
    """Validated MEME_TRACK_SYNC_SECONDS: garbage/empty ⇒ default,
    clamped to [MIN, MAX] so syncs stay batched yet timely."""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = DEFAULT_SYNC_INTERVAL_SECONDS
    return max(MIN_SYNC_INTERVAL_SECONDS, min(MAX_SYNC_INTERVAL_SECONDS, value))


def _recency(record: "MemeTokenRecord") -> float:
    """Freshness key for Neon↔local merges: latest lifecycle timestamp."""
    return max(
        record.last_seen_at or 0.0,
        record.starred_at or 0.0,
        record.skipped_at or 0.0,
        record.archived_at or 0.0,
        record.last_alert_at or 0.0,
        record.last_realert_attempt_at or 0.0,
        record.first_seen_at or 0.0,
    )


# ---------------------------------------------------------------------
# Record
# ---------------------------------------------------------------------

@dataclass
class MemeTokenRecord:
    address: str
    state: str = STATE_ALERTED
    name: str = ""
    symbol: str = ""
    chain: str = ""
    dex_id: str = ""
    pair_address: str = ""
    # Prices / liquidity / risk are floats or ints; None means unknown.
    first_seen_price: float | None = None
    baseline_price: float | None = None   # price when starred (2x anchor)
    last_price: float | None = None
    peak_price: float | None = None
    first_liquidity_usd: float | None = None
    last_liquidity_usd: float | None = None
    first_risk_score: int | None = None
    last_risk_score: int | None = None
    # Frozen snapshot at skip time — the re-alert baseline.
    skip_price: float | None = None
    skip_liquidity_usd: float | None = None
    skip_risk_score: int | None = None
    alert_count: int = 1
    ai_realert_count: int = 0
    milestones: list[str] = field(default_factory=list)
    first_seen_at: float | None = None
    last_seen_at: float | None = None
    last_alert_at: float | None = None
    starred_at: float | None = None
    skipped_at: float | None = None
    archived_at: float | None = None
    last_realert_attempt_at: float | None = None
    execution_mode: str = "paper"
    audit_details: dict[str, Any] = field(default_factory=dict)

    # -- constructors / conversions ------------------------------------
    @classmethod
    def create_from_report(cls, report, state: str = STATE_ALERTED, now: float | None = None) -> "MemeTokenRecord":
        now = time.time() if now is None else now
        try:
            audit = report.to_dict() if hasattr(report, "to_dict") else {}
        except Exception:
            audit = {}
        price = _as_float(getattr(report, "price_usd", None))
        liquidity = _as_float(getattr(report, "liquidity_usd", None))
        risk = _as_int(getattr(report, "risk_score", None))
        return cls(
            address=str(report.address),
            state=state,
            name=str(getattr(report, "name", "") or ""),
            symbol=str(getattr(report, "symbol", "") or ""),
            chain=str(getattr(report, "chain", "") or ""),
            dex_id=str(getattr(report, "dex_id", "") or ""),
            pair_address=str(getattr(report, "pair_address", "") or ""),
            first_seen_price=price,
            baseline_price=price,
            last_price=price,
            peak_price=price,
            first_liquidity_usd=liquidity,
            last_liquidity_usd=liquidity,
            first_risk_score=risk,
            last_risk_score=risk,
            first_seen_at=now,
            last_seen_at=now,
            last_alert_at=now,
            execution_mode=get_effective_mode(),
            audit_details=audit if isinstance(audit, dict) else {},
        )

    def touch_from_report(self, report, now: float | None = None) -> None:
        """Silently refresh last-known values from a fresh audit."""
        now = time.time() if now is None else now
        for attr, field_name in (("name", "name"), ("symbol", "symbol"), ("chain", "chain"),
                                 ("dex_id", "dex_id"), ("pair_address", "pair_address")):
            value = getattr(report, attr, None)
            if value:
                setattr(self, field_name, str(value))
        price = _as_float(getattr(report, "price_usd", None))
        if price is not None:
            self.last_price = price
            if self.first_seen_price is None:
                self.first_seen_price = price
            self.peak_price = max(self.peak_price or 0.0, price)
        liquidity = _as_float(getattr(report, "liquidity_usd", None))
        if liquidity is not None:
            self.last_liquidity_usd = liquidity
            if self.first_liquidity_usd is None:
                self.first_liquidity_usd = liquidity
        risk = _as_int(getattr(report, "risk_score", None))
        if risk is not None:
            self.last_risk_score = risk
            if self.first_risk_score is None:
                self.first_risk_score = risk
        try:
            audit = report.to_dict() if hasattr(report, "to_dict") else None
            if isinstance(audit, dict) and audit:
                self.audit_details = audit
        except Exception:
            pass
        self.last_seen_at = now

    def multiple(self) -> float | None:
        base = self.baseline_price or self.first_seen_price
        if base and self.last_price:
            return self.last_price / base
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "address": self.address, "state": self.state,
            "name": self.name, "symbol": self.symbol, "chain": self.chain,
            "dex_id": self.dex_id, "pair_address": self.pair_address,
            "first_seen_price": self.first_seen_price,
            "baseline_price": self.baseline_price,
            "last_price": self.last_price, "peak_price": self.peak_price,
            "first_liquidity_usd": self.first_liquidity_usd,
            "last_liquidity_usd": self.last_liquidity_usd,
            "first_risk_score": self.first_risk_score,
            "last_risk_score": self.last_risk_score,
            "skip_price": self.skip_price,
            "skip_liquidity_usd": self.skip_liquidity_usd,
            "skip_risk_score": self.skip_risk_score,
            "alert_count": self.alert_count,
            "ai_realert_count": self.ai_realert_count,
            "milestones": list(self.milestones),
            "first_seen_at": self.first_seen_at, "last_seen_at": self.last_seen_at,
            "last_alert_at": self.last_alert_at, "starred_at": self.starred_at,
            "skipped_at": self.skipped_at, "archived_at": self.archived_at,
            "last_realert_attempt_at": self.last_realert_attempt_at,
            "execution_mode": self.execution_mode,
            "audit_details": self.audit_details,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MemeTokenRecord":
        # Normalize every field type here — this is the single choke
        # point for both persisted JSON and Neon rows. Neon NUMERIC
        # columns come back as Decimal (psycopg) and TIMESTAMPTZ as
        # datetime; leaving them raw crashes json.dumps in local
        # backfill saves and API serialization (the /api/tokens/
        # tracked 500). _as_float/_as_int/_epoch are defined below
        # (runtime-resolved).
        allowed = {f for f in cls.__dataclass_fields__}  # noqa: SLF001
        values = {k: v for k, v in (data or {}).items() if k in allowed}
        for f in _FLOAT_FIELDS:
            if f in values:
                values[f] = _as_float(values[f])
        for f in _INT_FIELDS:
            if f in values:
                values[f] = _as_int(values[f])
        for f in _TIME_FIELDS:
            if f in values:
                values[f] = _epoch(values[f])
        if "milestones" in values and not isinstance(values["milestones"], list):
            # Drivers may hand back tuples for array-ish columns;
            # preserve them losslessly instead of resetting to [].
            # Strings/other junk still safely reset (never list("2x")).
            values["milestones"] = (
                list(values["milestones"])
                if isinstance(values["milestones"], tuple) else []
            )
        if "audit_details" in values and not isinstance(values["audit_details"], dict):
            values["audit_details"] = {}
        return cls(**values)


def _as_float(value) -> float | None:
    try:
        f = float(value) if value is not None else None
    except (TypeError, ValueError, OverflowError):
        return None
    # Neon NUMERIC can hold Infinity/NaN: a non-finite value written
    # to local JSON emits bare Infinity/NaN tokens (invalid strict
    # JSON — browsers reject them) and poisons every later read.
    # Non-finite degrades to unknown (None), never a stored lie.
    return f if (f is None or math.isfinite(f)) else None


def _as_int(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError, OverflowError):
        # int(Decimal('Infinity')) raises OverflowError (not caught
        # by the old handler): an infinite risk score must degrade
        # to None, never crash the read path.
        return None


def _dt(epoch: float | None):
    if not epoch:
        return None
    try:
        return datetime.fromtimestamp(epoch, tz=timezone.utc)
    except (OverflowError, ValueError, OSError):
        return None


def _epoch(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.timestamp()
    return _as_float(value)


# ---------------------------------------------------------------------
# Registry storage (Neon primary, JSON fallback)
# ---------------------------------------------------------------------

_COLUMNS = [
    "address", "state", "name", "symbol", "chain", "dex_id", "pair_address",
    "first_seen_price", "baseline_price", "last_price", "peak_price",
    "first_liquidity_usd", "last_liquidity_usd",
    "first_risk_score", "last_risk_score",
    "skip_price", "skip_liquidity_usd", "skip_risk_score",
    "alert_count", "ai_realert_count", "milestones",
    "first_seen_at", "last_seen_at", "last_alert_at",
    "starred_at", "skipped_at", "archived_at", "last_realert_attempt_at",
    "execution_mode", "audit_json",
]
_SELECT_COLS = ", ".join(_COLUMNS)
_TIME_FIELDS = {
    "first_seen_at", "last_seen_at", "last_alert_at", "starred_at",
    "skipped_at", "archived_at", "last_realert_attempt_at",
}
_FLOAT_FIELDS = {
    "first_seen_price", "baseline_price", "last_price", "peak_price",
    "first_liquidity_usd", "last_liquidity_usd",
    "skip_price", "skip_liquidity_usd",
}
_INT_FIELDS = {
    "first_risk_score", "last_risk_score", "skip_risk_score",
    "alert_count", "ai_realert_count",
}


class MemeTokenRegistry:
    """Durable token registry: local JSON primary + batched Neon sync.

    Every write lands locally first (instant, outage-proof); dirty
    addresses are pushed to Neon by ``sync_now`` (worker every
    MEME_TRACK_SYNC_SECONDS, plus immediately on operator decisions),
    and ``pull_from_neon`` merges Neon → local by recency (startup
    reload + periodic heal). Without Neon configured this behaves
    exactly like the previous local-only fallback.
    """

    def __init__(self, neon_client=None, local_path=None):
        self._neon = neon_client if neon_client is not None else get_neon_client()
        self.local_path = (
            Path(local_path) if local_path is not None
            else settings.state_dir / "meme_tokens.json"
        )
        self._dirty: set[str] = set()

    # -- backend selection ----------------------------------------------
    def _use_neon(self) -> bool:
        try:
            return bool(
                self._neon is not None
                and getattr(self._neon, "is_configured", False)
                and callable(getattr(self._neon, "init_schema", None))
                and callable(getattr(self._neon, "connection", None))
            )
        except Exception:
            return False

    def _ensure_neon_schema(self) -> None:
        try:
            if not getattr(self._neon, "_schema_initialized", False):
                self._neon.init_schema()
        except Exception:
            pass

    # -- public API -------------------------------------------------------
    # Local JSON is PRIMARY: reads/writes hit it first (instant, works
    # through Neon outages). Neon is the durable backup/restore source:
    # dirty records batch-sync via sync_now(), remote-only records are
    # read through and backfilled clean. A Neon failure anywhere must
    # never crash the caller or resurrect spam.
    def get(self, address: str) -> MemeTokenRecord | None:
        if not address:
            return None
        local = self._local_get(address)
        if local is not None:
            return local
        remote = self._neon_get(address)
        if remote is not None:
            try:
                self._local_upsert(remote)  # backfill; clean (Neon has it)
            except Exception:
                pass  # a failed backfill must never crash a read
        return remote

    def upsert(self, record: MemeTokenRecord, sync: bool = False) -> None:
        """Write locally now; mark dirty for the next batched Neon sync.
        With ``sync=True`` (operator decisions) also push immediately —
        failures are tolerated (record stays dirty for the next sync)."""
        self._local_upsert(record)
        self._dirty.add(record.address)
        if sync:
            self.sync_now(only={record.address})

    def list_by_state(self, state: str) -> list[MemeTokenRecord]:
        merged: dict[str, MemeTokenRecord] = {
            r.address: r for r in self._local_list_by_state(state)
        }
        backfill: list[MemeTokenRecord] = []
        for remote in self._neon_list_by_state(state):
            local = merged.get(remote.address)
            if local is None or _recency(remote) > _recency(local):
                merged[remote.address] = remote
                backfill.append(remote)
        if backfill:
            # Batch backfill: one load + one save for all records
            # (per-record _local_upsert was O(n²) whole-file rewrites
            # on a populated Neon; mirrors pull_from_neon).
            try:
                self._local_upsert_many(backfill)  # backfill; clean
            except Exception:
                pass  # backfill failure never breaks listing
        out = [r for r in merged.values() if r.state == state]
        out.sort(key=lambda r: r.first_seen_at or 0.0, reverse=True)
        return out

    # -- Neon sync ---------------------------------------------------------
    def sync_now(self, only: set[str] | None = None) -> int:
        """Push dirty records to Neon; returns how many were pushed.
        No-op (0) when Neon is unconfigured. On failure the remaining
        records stay dirty for the next sync window."""
        if not self._use_neon():
            return 0
        targets = list(only) if only is not None else list(self._dirty)
        if not targets:
            return 0
        pushed = 0
        try:
            self._ensure_neon_schema()
            with self._neon.connection() as conn:
                if conn is None:
                    return 0
                with conn.cursor() as cur:
                    for address in targets:
                        record = self._local_get(address)
                        if record is None:
                            self._dirty.discard(address)
                            continue
                        params = self._record_params(record)
                        placeholders = ", ".join(["%s"] * len(_COLUMNS))
                        updates = ", ".join(
                            f"{c} = EXCLUDED.{c}" for c in _COLUMNS if c != "address"
                        )
                        cur.execute(
                            f"INSERT INTO meme_token_tracking ({_SELECT_COLS}) "
                            f"VALUES ({placeholders}) "
                            f"ON CONFLICT (address) DO UPDATE SET {updates};",
                            params,
                        )
                        self._dirty.discard(address)
                        pushed += 1
        except Exception:
            return pushed
        return pushed

    def pull_from_neon(self) -> int:
        """Merge every Neon record into local by recency; returns how
        many local records were added/updated. Local-newer records are
        kept and marked dirty (they will sync up). No-op without Neon."""
        remotes = self._neon_list_all()
        if not remotes:
            return 0
        records = self._local_load()
        changed = 0
        for remote in remotes:
            local_data = records.get(remote.address)
            if local_data is None:
                records[remote.address] = remote.to_dict()
                changed += 1
                continue
            local = MemeTokenRecord.from_dict(local_data)
            if _recency(remote) > _recency(local):
                records[remote.address] = remote.to_dict()
                self._dirty.discard(remote.address)
                changed += 1
            elif _recency(local) > _recency(remote):
                self._dirty.add(remote.address)
        if changed:
            self._local_save(records)
        return changed

    # -- Neon read helpers (fail-quiet) -------------------------------------
    def _neon_get(self, address: str) -> MemeTokenRecord | None:
        if not self._use_neon():
            return None
        try:
            self._ensure_neon_schema()
            with self._neon.connection() as conn:
                if conn is None:
                    return None
                with conn.cursor() as cur:
                    cur.execute(
                        f"SELECT {_SELECT_COLS} FROM meme_token_tracking WHERE address = %s;",
                        (address,),
                    )
                    row = cur.fetchone()
            return self._row_to_record(row) if row else None
        except Exception:
            return None

    def _neon_list_by_state(self, state: str) -> list[MemeTokenRecord]:
        if not self._use_neon():
            return []
        try:
            self._ensure_neon_schema()
            with self._neon.connection() as conn:
                if conn is None:
                    return []
                with conn.cursor() as cur:
                    cur.execute(
                        f"SELECT {_SELECT_COLS} FROM meme_token_tracking "
                        "WHERE state = %s ORDER BY first_seen_at DESC;",
                        (state,),
                    )
                    rows = cur.fetchall() or []
            return [r for r in (self._row_to_record(row) for row in rows) if r]
        except Exception:
            return []

    def _neon_list_all(self) -> list[MemeTokenRecord]:
        if not self._use_neon():
            return []
        try:
            self._ensure_neon_schema()
            with self._neon.connection() as conn:
                if conn is None:
                    return []
                with conn.cursor() as cur:
                    cur.execute(
                        f"SELECT {_SELECT_COLS} FROM meme_token_tracking "
                        "ORDER BY first_seen_at DESC;"
                    )
                    rows = cur.fetchall() or []
            return [r for r in (self._row_to_record(row) for row in rows) if r]
        except Exception:
            return []

    # -- Neon row mapping ---------------------------------------------------
    def _record_params(self, record: MemeTokenRecord) -> tuple:
        data = record.to_dict()
        params = []
        for col in _COLUMNS:
            if col in _TIME_FIELDS:
                params.append(_dt(data.get(col)))
            elif col == "milestones":
                params.append(json.dumps(record.milestones or []))
            elif col == "audit_json":
                params.append(json.dumps(record.audit_details or {}))
            else:
                params.append(data.get(col))
        return tuple(params)

    def _row_to_record(self, row) -> MemeTokenRecord | None:
        if row is None:
            return None
        values = dict(zip(_COLUMNS, row))
        for col in _TIME_FIELDS:
            values[col] = _epoch(values.get(col))
        for col in ("milestones", "audit_json"):
            raw = values.get(col)
            if isinstance(raw, str):
                try:
                    values[col] = json.loads(raw)
                except Exception:
                    values[col] = [] if col == "milestones" else {}
        if "audit_json" in values:
            values["audit_details"] = values.pop("audit_json")
        return MemeTokenRecord.from_dict(values)

    # -- JSON fallback --------------------------------------------------------
    def _local_load(self) -> dict[str, dict]:
        try:
            raw = self.local_path.read_text(encoding="utf-8")
            data = json.loads(raw)
            records = data.get("records", {}) if isinstance(data, dict) else {}
            return records if isinstance(records, dict) else {}
        except Exception:
            return {}

    def _local_save(self, records: dict[str, dict]) -> None:
        self.local_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.local_path.with_name(self.local_path.name + ".tmp")
        tmp.write_text(json.dumps({"version": 1, "records": records}, indent=2), encoding="utf-8")
        tmp.replace(self.local_path)

    def _local_get(self, address: str) -> MemeTokenRecord | None:
        data = self._local_load().get(address)
        return MemeTokenRecord.from_dict(data) if data else None

    def _local_upsert(self, record: MemeTokenRecord) -> None:
        records = self._local_load()
        records[record.address] = record.to_dict()
        self._local_save(records)

    def _local_upsert_many(self, to_store) -> None:
        """Batch _local_upsert: a single load + save for many records.
        Empty input is a no-op (no file read or write)."""
        items = list(to_store)
        if not items:
            return
        records = self._local_load()
        for record in items:
            records[record.address] = record.to_dict()
        self._local_save(records)

    def _local_list_by_state(self, state: str) -> list[MemeTokenRecord]:
        out = [MemeTokenRecord.from_dict(d) for d in self._local_load().values()]
        out = [r for r in out if r.state == state]
        out.sort(key=lambda r: r.first_seen_at or 0.0, reverse=True)
        return out


_REGISTRY: MemeTokenRegistry | None = None


def get_meme_registry() -> MemeTokenRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = MemeTokenRegistry()
    return _REGISTRY


def reset_meme_registry_cache() -> None:
    global _REGISTRY
    _REGISTRY = None


# ---------------------------------------------------------------------
# Milestones & re-alert gate (pure logic — unit tested)
# ---------------------------------------------------------------------

def detect_milestones(
    record: MemeTokenRecord,
    price: float | None,
    liquidity_usd: float | None,
    risk_score: int | None,
    is_honeypot: bool = False,
) -> list[str]:
    """Newly-hit tracking milestones, highest first. Pure: no I/O.

    ``death`` (rug/drain/honeypot) takes priority and is returned alone.
    On a multi-milestone jump (e.g. 1x → 5x) all newly-hit multiples are
    returned so the caller can mark them sent after one combined update.
    """
    if "death" in record.milestones:
        return []
    price = _as_float(price) or 0.0
    liquidity = _as_float(liquidity_usd) or 0.0
    baseline = record.baseline_price or record.first_seen_price or 0.0
    first_liq = record.first_liquidity_usd or 0.0

    if (
        is_honeypot
        or (risk_score is not None and risk_score >= 80)
        or (first_liq > 0 and liquidity <= max(500.0, 0.05 * first_liq))
        or (baseline > 0 and price <= 0.1 * baseline)
    ):
        return ["death"]

    events: list[str] = []
    if baseline > 0 and price > 0:
        for mult in MILESTONE_MULTIPLES:
            label = f"{mult}x"
            if price >= baseline * mult and label not in record.milestones:
                events.append(label)
        if price <= 0.5 * baseline and "drawdown_50" not in record.milestones:
            events.append("drawdown_50")
    return events


def quantitative_realert_reasons(record: MemeTokenRecord, gem) -> list[str]:
    """Cheap pre-filter: has a skipped token *materially* improved?"""
    reasons: list[str] = []
    risk = _as_int(getattr(gem, "risk_score", None))
    liquidity = _as_float(getattr(gem, "liquidity_usd", None)) or 0.0
    price = _as_float(getattr(gem, "price_usd", None)) or 0.0

    if record.skip_risk_score is not None and risk is not None and risk <= record.skip_risk_score - 15:
        reasons.append(f"Rug risk improved {record.skip_risk_score} → {risk}")
    if record.skip_liquidity_usd and liquidity >= max(50_000.0, 2 * record.skip_liquidity_usd):
        reasons.append(f"Liquidity ${record.skip_liquidity_usd:,.0f} → ${liquidity:,.0f}")
    if record.skip_price and price >= 2 * record.skip_price:
        reasons.append(f"Price doubled since you skipped it (${record.skip_price:.8f} → ${price:.8f}) with risk still safe")
    return reasons


def evaluate_realert(
    record: MemeTokenRecord,
    gem,
    ai_approve: bool | None = None,
    now: float | None = None,
) -> tuple[bool, list[str], str]:
    """Decide whether a skipped token earns exactly one re-alert.

    Requires: hunter-grade safety (risk ≤ 25, enforced by caller), a
    material quantitative improvement, hourly cooldown, and — when a real
    LLM brain is configured — brain approval (``ai_approve is False``
    vetoes; ``None`` means deterministic criteria only). Returns
    ``(worth_it, reasons, note)``.
    """
    now = time.time() if now is None else now
    reasons = quantitative_realert_reasons(record, gem)
    if not reasons:
        return False, reasons, "no material improvement"
    if record.last_realert_attempt_at and (now - record.last_realert_attempt_at) < REALERT_COOLDOWN_SECONDS:
        return False, reasons, "cooldown"
    if ai_approve is False:
        return False, reasons, "brain veto"
    return True, reasons, ""


# ---------------------------------------------------------------------
# Telegram cards
# ---------------------------------------------------------------------

def meme_callback_data(action: str, address: str) -> str:
    return f"meme:{action}:{address}"


def parse_meme_callback(data: str) -> tuple[str, str] | None:
    parts = str(data or "").split(":", 2)
    if len(parts) == 3 and parts[0] == "meme" and parts[1] in ("star", "skip", "stop") and parts[2]:
        return parts[1], parts[2]
    return None


def _esc(value) -> str:
    return html.escape(str(value))


def build_meme_card(gem, execution_mode: str, kind: str = "new", reasons: list[str] | None = None):
    """Discovery / re-alert card with ⭐ Star and ⏭ Skip callback buttons."""
    risk = _as_int(getattr(gem, "risk_score", None))
    safety_pct = max(0, min(100, 100 - risk)) if risk is not None else 0
    name = _esc(getattr(gem, "name", "") or "Unknown Token")
    symbol = _esc(getattr(gem, "symbol", "") or "MEME")
    dex_id = _esc(str(getattr(gem, "dex_id", None) or "unknown").upper())
    passed = [_esc(f) for f in (getattr(gem, "green_flags", []) or [])[:3]]
    checks_block = "".join(f"✅ {f}\n" for f in passed)
    mode_line = (
        "<b>Mode:</b> LIVE\n"
        if execution_mode == "live"
        else "<b>Mode:</b> PAPER — simulation only, no trade executed.\n"
    )
    if kind == "realert":
        header = "🔁 <b>S3NTINEL MEME RADAR: REVISIT — SKIPPED TOKEN RE-FLAGGED</b>"
        why = ""
        if reasons:
            why = "<b>Why now:</b>\n" + "".join(f"• {_esc(r)}\n" for r in reasons) + "\n"
    else:
        header = "🚀 <b>S3NTINEL MEME RADAR: GEM DISCOVERED</b>"
        why = ""
    # C1 safety probes (getattr-guarded: older gem shapes omit them).
    probe_lines = ""
    _sim = str(getattr(gem, "sell_sim_status", "") or "").lower()
    if _sim == "pass":
        _rt = getattr(gem, "sell_sim_roundtrip_pct", None)
        probe_lines += (f"<b>Sell-sim:</b> PASS — round trip returns {_rt:.0f}%\n"
                        if isinstance(_rt, (int, float)) else "<b>Sell-sim:</b> PASS\n")
    elif _sim == "fail":
        probe_lines += "<b>Sell-sim:</b> FAIL — exit looks blocked\n"
    elif _sim == "unknown":
        probe_lines += "<b>Sell-sim:</b> UNKNOWN — exit unverified\n"
    if getattr(gem, "token_2022_danger", None) is True:
        probe_lines += "<b>Token-2022:</b> DANGEROUS extension detected\n"
    _t10 = getattr(gem, "top10_holder_pct", None)
    _ch = getattr(gem, "creator_holdings_pct", None)
    _holder_bits = []
    if isinstance(_t10, (int, float)):
        _holder_bits.append(f"top-10 {_t10:.0f}%")
    if isinstance(_ch, (int, float)):
        _holder_bits.append(f"creator {_ch:.1f}%")
    if _holder_bits:
        probe_lines += "<b>Holders:</b> " + " · ".join(_holder_bits) + "\n"

    tg_text = (
        f"{header}\n\n"
        f"<b>Token:</b> {name} (<code>${symbol}</code>)\n"
        f"<b>Safety Score:</b> 🟢 <b>{safety_pct}% SAFE</b> (rug risk {risk}/100)\n"
        f"<b>Liquidity:</b> ${_as_float(getattr(gem, 'liquidity_usd', None)) or 0.0:,.2f} USD\n"
        f"<b>24h Volume:</b> ${_as_float(getattr(gem, 'volume_24h_usd', None)) or 0.0:,.2f}\n"
        f"<b>DEX:</b> {dex_id}\n"
        f"<b>Price:</b> ${_as_float(getattr(gem, 'price_usd', None)) or 0.0:.8f}\n"
        f"{mode_line}"
        f"{probe_lines}"
        f"{why}"
        f"{checks_block}"
        f"<i>⭐ Star to track 2x/3x/5x/10x, -50%, and rug-death. "
        f"⏭ Skip hides this token unless it materially improves.</i>"
    )
    address = str(getattr(gem, "address", "") or "")
    token_param = urllib.parse.quote(address, safe="")
    plain_symbol = str(getattr(gem, "symbol", "") or "TOKEN")[:32]
    inspect_label = (
        f"⚡ Open ${plain_symbol} Sniper" if execution_mode == "live"
        else f"🧪 Inspect ${plain_symbol} in Paper Sniper"
    )
    keyboard = {
        "inline_keyboard": [
            [
                {"text": "⭐ Star & Track", "callback_data": meme_callback_data("star", address)},
                {"text": "⏭ Skip", "callback_data": meme_callback_data("skip", address)},
            ],
            [
                {"text": inspect_label, "url": f"https://s3ntinel.vercel.app/?tab=sniper&token={token_param}"},
            ],
            [
                {"text": "📈 DexScreener Live Chart", "url": f"https://dexscreener.com/solana/{token_param}"},
            ],
        ]
    }
    return tg_text, keyboard


def build_tracking_card(record: MemeTokenRecord, milestone: str, price: float | None):
    """Milestone update for a starred token."""
    baseline = record.baseline_price or record.first_seen_price or 0.0
    price = _as_float(price) or 0.0
    mult = (price / baseline) if baseline > 0 and price > 0 else None
    peak_mult = None
    if baseline > 0 and record.peak_price:
        peak_mult = record.peak_price / baseline
    symbol = _esc(record.symbol or "TOKEN")
    name = _esc(record.name or "Unknown Token")

    if milestone == "death":
        header = "☠️ <b>TRACKED TOKEN LIKELY DEAD / RUGGED</b>"
        hint = "<i>Marked archived — no further alerts for this token. Star a different gem to resume tracking.</i>"
    elif milestone == "drawdown_50":
        header = "📉 <b>TRACKED TOKEN DOWN -50%</b>"
    elif milestone == "2x":
        header = "🎉 <b>TRACKED TOKEN HIT 2x</b>"
        hint = "<i>Moonbag Law check: at 2x, recovering your initial capital (50% sold) leaves the rest a free trailing bag.</i>"
    else:
        header = f"🚀 <b>TRACKED TOKEN HIT {milestone.upper()}</b>"
        hint = "<i>Consider ratcheting protection — trailing stops lock in gains after 2x.</i>" if milestone != "drawdown_50" else ""

    lines = [
        header,
        "",
        f"<b>Token:</b> {name} (<code>${symbol}</code>)",
        f"<b>Starred at:</b> ${_as_float(baseline) or 0.0:.8f} → <b>Now:</b> ${price:.8f}"
        + (f" (<b>{mult:.2f}x</b>)" if mult else ""),
    ]
    if peak_mult:
        lines.append(f"<b>Peak multiple:</b> {peak_mult:.2f}x")
    lines.append(f"<b>Liquidity:</b> ${_as_float(record.last_liquidity_usd) or 0.0:,.2f} USD · <b>Rug risk:</b> {record.last_risk_score}/100")
    if hint:
        lines.append(hint)
    text = "\n".join(lines)
    token_param = urllib.parse.quote(record.address, safe="")
    keyboard = {
        "inline_keyboard": [
            [
                {"text": "⏭ Stop tracking", "callback_data": meme_callback_data("stop", record.address)},
                {"text": "📈 DexScreener Live Chart", "url": f"https://dexscreener.com/solana/{token_param}"},
            ],
        ]
    }
    return text, keyboard


def build_dev_sell_card(symbol, name, address, watch_wallet, watch_reason,
                        sells, current_price_usd=None) -> str:
    """C4 emergency advisory (vision §13.4): the watched wallet
    (creator / insider / largest holder) SOLD the held token after
    entry. Advisory ONLY in C4 — the Moonbag Law still governs
    exits; enforcement is decided after a shadow observation
    period over accumulated DEV_SELL_ADVISORY evidence."""
    symbol = _esc(symbol or "TOKEN")
    name = _esc(name or "Unknown Token")
    wallet = str(watch_wallet or "")
    wallet_short = _esc(f"{wallet[:6]}…" if wallet else "unknown")
    reason = _esc(watch_reason or "watch wallet")
    lines = [
        "🚨 <b>DEV SELL DETECTED — ADVISORY</b>",
        "",
        f"<b>Token:</b> {name} (<code>${symbol}</code>)",
        f"<b>Watched wallet ({reason}):</b> <code>{wallet_short}</code> sold this token after your entry.",
    ]
    for s in (sells or [])[:5]:
        amt = s.get("amount") if isinstance(s, dict) else None
        amt_s = f"{amt:,.2f}" if isinstance(amt, (int, float)) \
            and not isinstance(amt, bool) else "?"
        stype = _esc(s.get("type") or "SELL") if isinstance(s, dict) else "SELL"
        lines.append(f"• {stype} {amt_s} tokens")
    price = _as_float(current_price_usd)
    if price:
        lines.append(f"<b>Current price:</b> ${price:.8f}")
    lines.append("<i>Advisory only (C4 shadow observation) — your Moonbag "
                 "exits still govern. Enforcement is decided on "
                 "accumulated evidence.</i>")
    lines.append(f"<b>Token address:</b> <code>{_esc(address or '')}</code>")
    return "\n".join(lines)


# ---------------------------------------------------------------------
# Callback handling (shared by the worker loop and telegram_bot)
# ---------------------------------------------------------------------

def handle_meme_callback(callback: dict, registry: MemeTokenRegistry, dispatcher, now: float | None = None) -> dict:
    """Process one Telegram callback_query for a meme tracking button.

    Fail-closed: only the configured operator chat may star/skip/stop.
    Idempotent: replayed updates (after a restart) re-apply the same
    transition harmlessly. ``dispatcher`` needs ``answer_callback_query``
    and ``edit_message_text`` (AlertDispatcher satisfies this).
    """
    now = time.time() if now is None else now
    callback_id = str(callback.get("id", "") or "")
    message = callback.get("message") or {}
    chat_id = str((message.get("chat") or {}).get("id", "") or "")
    message_id = message.get("message_id")
    expected_chat = str(settings.telegram_chat_id or "").strip()

    def _answer(text: str) -> None:
        try:
            dispatcher.answer_callback_query(callback_id, text)
        except Exception:
            pass

    if not expected_chat or chat_id != expected_chat:
        _answer("Unauthorized chat.")
        return {"ok": False, "reason": "unauthorized"}

    parsed = parse_meme_callback(str(callback.get("data", "") or ""))
    if not parsed:
        _answer("Unknown button.")
        return {"ok": False, "reason": "unknown_callback"}
    action, address = parsed

    record = registry.get(address)
    if record is None:
        # Button pressed for a token we have no record of (e.g. from the
        # bot's manual audit card): audit it now to create the record.
        try:
            report = scan_onchain_token(address)
        except Exception:
            _answer("Audit failed — token not recorded.")
            return {"ok": False, "reason": "audit_failed"}
        record = MemeTokenRecord.create_from_report(report, now=now)

    previous_state = record.state
    if action == "star":
        if previous_state != STATE_STARRED:
            # Tracking anchors at the price when the star decision is made.
            record.baseline_price = record.last_price or record.first_seen_price
            record.milestones = []
        record.state = STATE_STARRED
        record.starred_at = now
        toast = f"⭐ Tracking {record.symbol or 'token'} — alerts at 2x/3x/5x/10x, -50%, rug-death."
        decision = "\n\n<b>⭐ STARRED — tracking milestones. Send /tracked anytime for progress.</b>"
    elif action == "skip":
        record.state = STATE_SKIPPED
        record.skipped_at = now
        record.skip_price = record.last_price
        record.skip_liquidity_usd = record.last_liquidity_usd
        record.skip_risk_score = record.last_risk_score
        toast = "⏭ Skipped — hidden unless it materially improves and the brain re-flags it."
        decision = "\n\n<b>⏭ SKIPPED — won't be shown again unless it materially improves and the brain re-flags it.</b>"
    else:  # stop
        record.state = STATE_ARCHIVED
        record.archived_at = now
        toast = "⏭ Tracking stopped — archived, no further alerts."
        decision = "\n\n<b>⏭ TRACKING STOPPED — archived.</b>"

    # Operator decision: persist locally now AND push to Neon immediately
    # (rare/human-paced; failure-tolerant — stays dirty for next sync).
    registry.upsert(record, sync=True)
    _answer(toast)

    original_text = message.get("text") or ""
    if message_id and original_text:
        try:
            dispatcher.edit_message_text(
                chat_id, int(message_id), original_text + decision,
                reply_markup={"inline_keyboard": []},
            )
        except Exception:
            pass

    return {"ok": True, "action": action, "address": address, "state": record.state}
