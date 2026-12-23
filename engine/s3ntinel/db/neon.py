from __future__ import annotations
import json
import os
from datetime import datetime, timezone
from typing import Any

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False


class NeonClient:
    """
    Serverless PostgreSQL Client for Neon Database.
    Stores market radar snapshots, cron cycle telemetry, and trade journals.
    Ensures non-custodial safety: NEVER stores private keys or wallet credentials.
    """

    def __init__(self, database_url: str | None = None):
        self.db_url = database_url or os.getenv("DATABASE_URL") or os.getenv("NEON_DATABASE_URL") or ""
        self._schema_initialized = False

    @property
    def is_configured(self) -> bool:
        return bool(self.db_url and PSYCOPG2_AVAILABLE)

    def get_connection(self):
        if not self.is_configured:
            return None
        return psycopg2.connect(self.db_url, sslmode="require")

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
            CREATE TABLE IF NOT EXISTS token_audits (
                id SERIAL PRIMARY KEY,
                timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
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
            """
        ]

        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    for q in queries:
                        cur.execute(q)
                conn.commit()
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
    ) -> bool:
        """Records a completed 30-minute cloud runner cycle into Neon."""
        if not self.is_configured:
            return False
        try:
            if not self._schema_initialized:
                self.init_schema()

            query = """
            INSERT INTO cron_telemetry (
                timestamp_utc, duration_seconds, status, mode,
                feeds_synced, btc_price, active_positions, wallet_balance, summary
            ) VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s);
            """
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        query,
                        (duration_seconds, status, mode, feeds_synced, btc_price, active_positions, wallet_balance, summary)
                    )
                conn.commit()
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
    ) -> bool:
        """Stores an 18-feed multidimensional market radar snapshot."""
        if not self.is_configured:
            return False
        try:
            if not self._schema_initialized:
                self.init_schema()

            query = """
            INSERT INTO radar_snapshots (
                timestamp_utc, btc_price, eth_price, sol_price,
                fng_value, fng_classification, funding_rate_pct,
                ust10y_yield, dxy_index, macro_alignment, metrics_json
            ) VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        query,
                        (
                            btc_price, eth_price, sol_price,
                            fng_value, fng_classification, funding_rate_pct,
                            ust10y_yield, dxy_index, macro_alignment,
                            json.dumps(all_metrics)
                        )
                    )
                conn.commit()
            return True
        except Exception as e:
            print(f"[neon error] Could not save radar snapshot: {e}")
            return False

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
            with self.get_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(query, (limit,))
                    rows = cur.fetchall()
            return [dict(r) for r in rows]
        except Exception as e:
            print(f"[neon error] Could not fetch recent ticks: {e}")
            return []


_neon_client: NeonClient | None = None


def get_neon_client() -> NeonClient:
    global _neon_client
    if _neon_client is None:
        _neon_client = NeonClient()
    return _neon_client
