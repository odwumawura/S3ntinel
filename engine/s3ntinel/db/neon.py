from __future__ import annotations
import hashlib
import json
import math
import os
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False

from s3ntinel.execution.mode import VALID_MODES, get_effective_mode


def _resolve_execution_mode(explicit: str | None) -> str:
    """Mode stamped on a Neon row (docs §9.2): the writer's explicit value
    when valid (``paper``/``live``), otherwise the engine's effective mode
    at write time. Historical rows default to ``paper`` in DDL, which is
    truthful for everything written before execution mode existed."""
    if isinstance(explicit, str) and explicit.strip().lower() in VALID_MODES:
        return explicit.strip().lower()
    try:
        return get_effective_mode()
    except Exception:
        return "paper"


def _json_safe(value: Any) -> Any:
    """Coerce psycopg row values to JSON-safe types at the client
    boundary: NUMERIC → float (Decimal), TIMESTAMPTZ → ISO string.
    Anything else passes through. This is the same Decimal trap
    that 500'd /api/tokens/tracked (tracking.py now normalizes on
    its side too); readers here must never leak raw types.
    Non-finite numbers (Infinity/NaN stored in NUMERIC/FLOAT
    columns) become None: json.dumps would otherwise emit bare
    Infinity/NaN tokens that strict JSON parsers (browsers)
    reject — the same failure class, one layer deeper."""
    if isinstance(value, Decimal):
        try:
            f = float(value)
        except (OverflowError, ValueError):
            return None
        return f if math.isfinite(f) else None
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def _journal_client_id(row: dict[str, Any]) -> str:
    """Stable content identity for a journal row (sha256 of its
    canonical JSON). Journal sync/restore dedupe on this — unlike
    the old COUNT(*) offset, it survives file wipes and divergent
    local histories."""
    canonical = json.dumps(row, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _journal_ts_iso(row: dict[str, Any]) -> str:
    """Row timestamp as ISO for the TIMESTAMPTZ column; falls back
    to now for missing/unparseable stamps (never NULL — the column
    is NOT NULL)."""
    raw = row.get("timestamp") if isinstance(row, dict) else None
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except ValueError:
            pass
    return datetime.now(timezone.utc).isoformat()


class NeonClient:
    """
    Serverless PostgreSQL Client for Neon Database.
    Hardened against connection leaks with strict context-managed auto-closing connections.
    Ensures non-custodial safety: NEVER stores private keys or wallet credentials.
    """

    def __init__(self, database_url: str | None = None):
        self.db_url = database_url or os.getenv("DATABASE_URL") or os.getenv("NEON_DATABASE_URL") or ""
        self._schema_initialized = False

    @property
    def is_configured(self) -> bool:
        return bool(self.db_url and PSYCOPG2_AVAILABLE)

    @contextmanager
    def connection(self):
        """Yields an active database connection and guarantees tcp connection closure."""
        if not self.is_configured:
            yield None
            return
        conn = None
        try:
            conn = psycopg2.connect(self.db_url, sslmode="require", connect_timeout=8)
            yield conn
            conn.commit()
        except Exception:
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def init_schema(self) -> bool:
        """Creates required relational tables in Neon if they do not exist."""
        if not self.is_configured:
            return False

        queries = [
            """
            CREATE TABLE IF NOT EXISTS cron_telemetry (
                id SERIAL PRIMARY KEY,
                timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                duration_seconds NUMERIC(6, 2) NOT NULL DEFAULT 0.0,
                status VARCHAR(32) NOT NULL DEFAULT 'HEALTHY',
                mode VARCHAR(32) NOT NULL DEFAULT 'ALL',
                execution_mode VARCHAR(16) NOT NULL DEFAULT 'paper',
                feeds_synced INTEGER NOT NULL DEFAULT 18,
                btc_price NUMERIC(14, 2) NOT NULL DEFAULT 0.0,
                active_positions INTEGER NOT NULL DEFAULT 0,
                wallet_balance NUMERIC(14, 2) NOT NULL DEFAULT 100.0,
                summary TEXT
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS radar_snapshots (
                id SERIAL PRIMARY KEY,
                timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                mode VARCHAR(16) NOT NULL DEFAULT 'paper',
                btc_price NUMERIC(14, 2),
                eth_price NUMERIC(14, 2),
                sol_price NUMERIC(14, 2),
                fng_value INTEGER,
                fng_classification VARCHAR(32),
                funding_rate_pct NUMERIC(10, 6),
                ust10y_yield NUMERIC(6, 3),
                dxy_index NUMERIC(8, 3),
                macro_alignment VARCHAR(32),
                metrics_json JSONB
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS trade_journal (
                id SERIAL PRIMARY KEY,
                timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                mode VARCHAR(16) NOT NULL DEFAULT 'paper',
                event_type VARCHAR(64) NOT NULL,
                symbol VARCHAR(32),
                size_usd NUMERIC(14, 2),
                entry_price NUMERIC(16, 8),
                exit_price NUMERIC(16, 8),
                pnl_usd NUMERIC(14, 2),
                r_multiple NUMERIC(8, 2),
                details JSONB
            );
            """,
            """
            ALTER TABLE trade_journal ADD COLUMN IF NOT EXISTS client_id VARCHAR(64);
            """,
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_trade_journal_client_id
                ON trade_journal(client_id) WHERE client_id IS NOT NULL;
            """,
            """
            CREATE TABLE IF NOT EXISTS token_audits (
                id SERIAL PRIMARY KEY,
                timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                mode VARCHAR(16) NOT NULL DEFAULT 'paper',
                address VARCHAR(128) NOT NULL,
                symbol VARCHAR(32),
                name VARCHAR(128),
                chain VARCHAR(32),
                dex_id VARCHAR(32),
                price_usd NUMERIC(20, 10),
                liquidity_usd NUMERIC(16, 2),
                volume_24h_usd NUMERIC(16, 2),
                risk_score INTEGER,
                risk_level VARCHAR(32),
                is_honeypot BOOLEAN DEFAULT FALSE,
                audit_json JSONB
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS meme_token_tracking (
                address VARCHAR(128) PRIMARY KEY,
                state VARCHAR(16) NOT NULL DEFAULT 'alerted',
                name VARCHAR(128),
                symbol VARCHAR(32),
                chain VARCHAR(32),
                dex_id VARCHAR(32),
                pair_address VARCHAR(128),
                first_seen_price NUMERIC(20, 10),
                baseline_price NUMERIC(20, 10),
                last_price NUMERIC(20, 10),
                peak_price NUMERIC(20, 10),
                first_liquidity_usd NUMERIC(16, 2),
                last_liquidity_usd NUMERIC(16, 2),
                first_risk_score INTEGER,
                last_risk_score INTEGER,
                skip_price NUMERIC(20, 10),
                skip_liquidity_usd NUMERIC(16, 2),
                skip_risk_score INTEGER,
                alert_count INTEGER NOT NULL DEFAULT 1,
                ai_realert_count INTEGER NOT NULL DEFAULT 0,
                milestones JSONB,
                first_seen_at TIMESTAMPTZ,
                last_seen_at TIMESTAMPTZ,
                last_alert_at TIMESTAMPTZ,
                starred_at TIMESTAMPTZ,
                skipped_at TIMESTAMPTZ,
                archived_at TIMESTAMPTZ,
                last_realert_attempt_at TIMESTAMPTZ,
                execution_mode VARCHAR(16) NOT NULL DEFAULT 'paper',
                audit_json JSONB
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS engine_settings (
                key VARCHAR(64) PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_meme_token_tracking_state ON meme_token_tracking (state);",
            # Idempotent migrations for tables created before execution
            # mode existed (docs §9.2). cron_telemetry.mode is the *run
            # task* (ALL/lite/...), so its execution mode lives in
            # execution_mode; the other tables take plain `mode`.
            "ALTER TABLE cron_telemetry ADD COLUMN IF NOT EXISTS execution_mode VARCHAR(16) NOT NULL DEFAULT 'paper';",
            "ALTER TABLE radar_snapshots ADD COLUMN IF NOT EXISTS mode VARCHAR(16) NOT NULL DEFAULT 'paper';",
            "ALTER TABLE trade_journal ADD COLUMN IF NOT EXISTS mode VARCHAR(16) NOT NULL DEFAULT 'paper';",
            "ALTER TABLE token_audits ADD COLUMN IF NOT EXISTS mode VARCHAR(16) NOT NULL DEFAULT 'paper';",
        ]

        try:
            with self.connection() as conn:
                if conn is None:
                    return False
                with conn.cursor() as cur:
                    for q in queries:
                        cur.execute(q)
            self._schema_initialized = True
            print("[neon] Database tables verified and initialized.")
            return True
        except Exception as e:
            print(f"[neon error] Failed to initialize schema: {e}")
            return False

    def log_cron_tick(
        self,
        duration_seconds: float,
        status: str,
        mode: str,
        feeds_synced: int,
        btc_price: float,
        active_positions: int,
        wallet_balance: float,
        summary: str,
        execution_mode: str | None = None,
    ) -> bool:
        """Records a completed 30-minute cloud runner cycle into Neon.

        ``mode`` stores the run task (ALL/lite/...); ``execution_mode``
        stores paper/live and defaults to the engine's effective mode.
        """
        if not self.is_configured:
            return False
        try:
            if not self._schema_initialized:
                self.init_schema()

            query = """
            INSERT INTO cron_telemetry (
                timestamp_utc, duration_seconds, status, mode, execution_mode,
                feeds_synced, btc_price, active_positions, wallet_balance, summary
            ) VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """
            with self.connection() as conn:
                if conn is None:
                    return False
                with conn.cursor() as cur:
                    cur.execute(
                        query,
                        (duration_seconds, status, mode, _resolve_execution_mode(execution_mode), feeds_synced, btc_price, active_positions, wallet_balance, summary)
                    )
            return True
        except Exception as e:
            print(f"[neon error] Could not log cron telemetry: {e}")
            return False

    def record_radar_snapshot(
        self,
        btc_price: float,
        eth_price: float,
        sol_price: float,
        fng_value: int,
        fng_classification: str,
        funding_rate_pct: float,
        ust10y_yield: float,
        dxy_index: float,
        macro_alignment: str,
        all_metrics: dict[str, Any],
        execution_mode: str | None = None,
    ) -> bool:
        """Stores an 18-feed multidimensional market radar snapshot."""
        if not self.is_configured:
            return False
        try:
            if not self._schema_initialized:
                self.init_schema()

            query = """
            INSERT INTO radar_snapshots (
                timestamp_utc, mode, btc_price, eth_price, sol_price,
                fng_value, fng_classification, funding_rate_pct,
                ust10y_yield, dxy_index, macro_alignment, metrics_json
            ) VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """
            with self.connection() as conn:
                if conn is None:
                    return False
                with conn.cursor() as cur:
                    cur.execute(
                        query,
                        (
                            _resolve_execution_mode(execution_mode),
                            btc_price, eth_price, sol_price,
                            fng_value, fng_classification, funding_rate_pct,
                            ust10y_yield, dxy_index, macro_alignment,
                            json.dumps(all_metrics)
                        )
                    )
            return True
        except Exception as e:
            print(f"[neon error] Could not save radar snapshot: {e}")
            return False

    def record_token_audit(
        self,
        address: str,
        symbol: str,
        name: str,
        chain: str,
        dex_id: str,
        price_usd: float,
        liquidity_usd: float,
        volume_24h_usd: float,
        risk_score: int,
        risk_level: str,
        is_honeypot: bool,
        audit_details: dict[str, Any],
        execution_mode: str | None = None,
    ) -> bool:
        """Stores an on-chain token audit record in Neon."""
        if not self.is_configured:
            return False
        try:
            if not self._schema_initialized:
                self.init_schema()

            query = """
            INSERT INTO token_audits (
                timestamp_utc, mode, address, symbol, name, chain, dex_id,
                price_usd, liquidity_usd, volume_24h_usd, risk_score,
                risk_level, is_honeypot, audit_json
            ) VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """
            with self.connection() as conn:
                if conn is None:
                    return False
                with conn.cursor() as cur:
                    cur.execute(
                        query,
                        (
                            _resolve_execution_mode(execution_mode),
                            address, symbol, name, chain, dex_id,
                            price_usd, liquidity_usd, volume_24h_usd,
                            risk_score, risk_level, is_honeypot,
                            json.dumps(audit_details)
                        )
                    )
            return True
        except Exception as e:
            print(f"[neon error] Could not save token audit: {e}")
            return False

    def record_journal_entry(
        self,
        event_type: str,
        symbol: str | None = None,
        size_usd: float | None = None,
        entry_price: float | None = None,
        exit_price: float | None = None,
        pnl_usd: float | None = None,
        r_multiple: float | None = None,
        details: dict[str, Any] | None = None,
        execution_mode: str | None = None,
    ) -> bool:
        """Stores an immutable trade execution receipt in Neon."""
        if not self.is_configured:
            return False
        try:
            if not self._schema_initialized:
                self.init_schema()

            query = """
            INSERT INTO trade_journal (
                timestamp_utc, mode, event_type, symbol, size_usd,
                entry_price, exit_price, pnl_usd, r_multiple, details
            ) VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """
            with self.connection() as conn:
                if conn is None:
                    return False
                with conn.cursor() as cur:
                    cur.execute(
                        query,
                        (_resolve_execution_mode(execution_mode), event_type, symbol, size_usd, entry_price, exit_price, pnl_usd, r_multiple, json.dumps(details or {}))
                    )
            return True
        except Exception as e:
            print(f"[neon error] Could not record journal entry: {e}")
            return False

    def sync_journal_file(self, journal_path: str) -> int:
        """Push local journal rows into Neon, deduped by content hash.

        Each row's ``client_id`` (sha256 of its canonical JSON) is
        unique-indexed, so re-syncs and post-wipe divergent files
        converge instead of the old COUNT(*) offset (which stopped
        syncing entirely once Neon held more rows than a restarted
        local file). ``details`` stores the FULL journal row so
        :meth:`restore_journal_file` can rebuild the file exactly.
        Returns rows actually inserted. Fail-quiet: 0 on any error.
        """
        if not self.is_configured or not os.path.exists(journal_path):
            return 0
        try:
            if not self._schema_initialized:
                self.init_schema()

            rows: list[tuple[str, dict[str, Any]]] = []
            seen: set[str] = set()
            with open(journal_path, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                    except Exception:
                        continue  # torn line: no durable content to sync
                    if not isinstance(row, dict):
                        continue
                    cid = _journal_client_id(row)
                    if cid in seen:
                        continue
                    seen.add(cid)
                    rows.append((cid, row))
            if not rows:
                return 0

            inserted = 0
            with self.connection() as conn:
                if conn is None:
                    return 0
                with conn.cursor() as cur:
                    for cid, row in rows:
                        data = row.get("data") if isinstance(row.get("data"), dict) else {}
                        sym = data.get("symbol") or data.get("token") or None
                        # Journal rows stamp mode at write time; rows from
                        # before that field existed are implicitly paper.
                        row_mode = row.get("mode") if row.get("mode") in VALID_MODES else "paper"
                        cur.execute(
                            """
                            INSERT INTO trade_journal
                                (client_id, timestamp_utc, mode, event_type, symbol, details)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            ON CONFLICT (client_id) WHERE client_id IS NOT NULL DO NOTHING;
                            """,
                            (cid, _journal_ts_iso(row), row_mode,
                             str(row.get("event") or "UNKNOWN"),
                             str(sym)[:32] if sym else None,
                             json.dumps(row)),
                        )
                        if getattr(cur, "rowcount", 0):
                            inserted += 1
            return inserted
        except Exception as e:
            print(f"[neon error] Could not sync journal file: {e}")
            return 0

    def restore_journal_file(self, journal_path: str, limit: int = 100000) -> int:
        """Rebuild/merge the local journal from Neon-archived rows.

        Startup counterpart to :meth:`sync_journal_file` (Render's
        disk is ephemeral; without this, deploys wipe trade history
        and all journal-derived evidence). Union by content hash —
        local rows always survive (they may be newer than the last
        sync), corrupt local lines are dropped on rewrite (they
        carried no parseable data). Rows archived before client_id
        existed (NULL) are not restored. Returns rows added locally.
        Atomic tmp+replace; intended for startup before writers run.
        Fail-quiet: 0 on any error.
        """
        if not self.is_configured:
            return 0
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            return 0
        if limit <= 0:
            return 0
        try:
            if not self._schema_initialized:
                self.init_schema()

            remote: dict[str, dict[str, Any]] = {}
            with self.connection() as conn:
                if conn is None:
                    return 0
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT client_id, details FROM trade_journal
                        WHERE client_id IS NOT NULL
                        ORDER BY timestamp_utc ASC, id ASC
                        LIMIT %s;
                        """,
                        (limit,),
                    )
                    fetched = cur.fetchall() or []
            for fetched_row in fetched:
                try:
                    cid, details = fetched_row[0], fetched_row[1]
                except Exception:
                    continue
                row = details
                if isinstance(row, str):
                    try:
                        row = json.loads(row)
                    except Exception:
                        continue
                if not isinstance(row, dict):
                    continue
                remote[str(cid) if cid else _journal_client_id(row)] = row
            if not remote:
                return 0

            local: dict[str, dict[str, Any]] = {}
            path = Path(journal_path)
            if path.exists():
                for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                    except Exception:
                        continue
                    if isinstance(row, dict):
                        local.setdefault(_journal_client_id(row), row)

            added = sum(1 for cid in remote if cid not in local)
            if not added:
                return 0
            merged = {**remote, **local}
            ordered = sorted(
                merged.values(),
                key=lambda r: (str(r.get("timestamp") or ""), _journal_client_id(r)),
            )
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".restore.tmp")
            tmp.write_text(
                "".join(json.dumps(r) + "\n" for r in ordered), encoding="utf-8")
            tmp.replace(path)
            return added
        except Exception as e:
            print(f"[neon error] Could not restore journal file: {e}")
            return 0

    def get_table_counts(self) -> dict[str, int]:
        """Returns the row counts for all S3ntinel tables in Neon."""
        if not self.is_configured:
            return {"cron_telemetry": 0, "radar_snapshots": 0, "trade_journal": 0, "token_audits": 0}
        try:
            counts = {}
            tables = ["cron_telemetry", "radar_snapshots", "trade_journal", "token_audits"]
            with self.connection() as conn:
                if conn is None:
                    return {"cron_telemetry": 0, "radar_snapshots": 0, "trade_journal": 0, "token_audits": 0}
                with conn.cursor() as cur:
                    for t in tables:
                        try:
                            cur.execute(f"SELECT COUNT(*) FROM {t};")
                            counts[t] = int(cur.fetchone()[0])
                        except Exception:
                            counts[t] = 0
            return counts
        except Exception as e:
            print(f"[neon error] Could not get table counts: {e}")
            return {"cron_telemetry": 0, "radar_snapshots": 0, "trade_journal": 0, "token_audits": 0}

    def get_recent_ticks(self, limit: int = 10) -> list[dict[str, Any]]:
        """Retrieves recent cron runs for the web dashboard."""
        if not self.is_configured:
            return []
        try:
            query = """
            SELECT id, timestamp_utc, duration_seconds, status, mode, feeds_synced, btc_price, summary
            FROM cron_telemetry
            ORDER BY timestamp_utc DESC
            LIMIT %s;
            """
            with self.connection() as conn:
                if conn is None:
                    return []
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query, (limit,))
                    rows = cur.fetchall()
            return [{k: _json_safe(v) for k, v in dict(r).items()} for r in rows]
        except Exception as e:
            print(f"[neon error] Could not fetch recent ticks: {e}")
            return []


    def get_engine_setting(self, key: str) -> str | None:
        """Reads one shared engine setting (M4.1 cross-deployment state).

        Returns None when unconfigured, when the key was never written,
        or on any database error — callers treat all three as "fall back
        to the local file" and never see an exception from here.
        """
        if not self.is_configured:
            return None
        try:
            if not self._schema_initialized:
                self.init_schema()
            with self.connection() as conn:
                if conn is None:
                    return None
                with conn.cursor() as cur:
                    cur.execute("SELECT value FROM engine_settings WHERE key = %s;", (key,))
                    row = cur.fetchone()
                    return row[0] if row else None
        except Exception as e:
            print(f"[neon error] Could not read engine setting {key}: {e}")
            return None

    def set_engine_setting(self, key: str, value: str) -> bool:
        """Writes one shared engine setting (upsert, last-write-wins).

        Returns False when unconfigured or on any database error; the
        caller decides how to degrade (operating_mode keeps the local
        write and reports neon_sync honestly).
        """
        if not self.is_configured:
            return False
        try:
            if not self._schema_initialized:
                self.init_schema()
            with self.connection() as conn:
                if conn is None:
                    return False
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO engine_settings (key, value, updated_at)
                        VALUES (%s, %s, NOW())
                        ON CONFLICT (key) DO UPDATE
                        SET value = EXCLUDED.value, updated_at = NOW();
                        """,
                        (key, value),
                    )
            return True
        except Exception as e:
            print(f"[neon error] Could not write engine setting {key}: {e}")
            return False


_neon_client: NeonClient | None = None


def get_neon_client() -> NeonClient:
    global _neon_client
    if _neon_client is None:
        _neon_client = NeonClient()
    return _neon_client
