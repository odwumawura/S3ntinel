"""Neon writer SQL-shape tests (docs §9.2) using a fake connection.

No live database: a recording fake cursor asserts every INSERT's ``%s``
placeholder count matches its parameter tuple, and that the execution
mode lands in the expected parameter position. This catches the class of
bug where a new column is added to the column list but not the values.
"""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from s3ntinel.db.neon import PSYCOPG2_AVAILABLE, NeonClient


class _FakeCursor:
    def __init__(self, records):
        self._records = records

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params=None):
        self._records.append((query, params))

    def fetchone(self):
        return (0,)


class _FakeConn:
    def __init__(self, records):
        self._records = records

    def cursor(self):
        return _FakeCursor(self._records)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class _FakeConnCM:
    def __init__(self, conn):
        self._conn = conn

    def __enter__(self):
        return self._conn

    def __exit__(self, *args):
        return False


@unittest.skipUnless(PSYCOPG2_AVAILABLE, "psycopg2 not installed")
class TestNeonWriters(unittest.TestCase):
    def setUp(self):
        self.records = []
        self.client = NeonClient(database_url="postgresql://fake.invalid/db")
        self.client._schema_initialized = True  # skip DDL; writers only
        conn = _FakeConn(self.records)
        self.client.connection = lambda: _FakeConnCM(conn)

    def _inserts(self):
        return [(q, p) for q, p in self.records if "INSERT INTO" in q]

    def _assert_shapes(self, expected_first_params):
        inserts = self._inserts()
        self.assertEqual(len(inserts), len(expected_first_params))
        for (query, params), expected_first in zip(inserts, expected_first_params):
            self.assertIsNotNone(params, query)
            self.assertEqual(query.count("%s"), len(params), query)
            self.assertEqual(params[0], expected_first)

    def test_log_cron_tick_carries_execution_mode(self):
        ok = self.client.log_cron_tick(
            duration_seconds=1.5, status="HEALTHY", mode="ALL",
            feeds_synced=18, btc_price=44000.0, active_positions=0,
            wallet_balance=100.0, summary="tick", execution_mode="paper",
        )
        self.assertTrue(ok)
        [(query, params)] = self._inserts()
        self.assertEqual(query.count("%s"), len(params))
        self.assertIn("execution_mode", query)
        # (duration, status, run-mode, execution_mode, feeds, ...)
        self.assertEqual(params[2], "ALL")
        self.assertEqual(params[3], "paper")

    def test_record_radar_snapshot_carries_mode(self):
        ok = self.client.record_radar_snapshot(
            btc_price=1.0, eth_price=2.0, sol_price=3.0, fng_value=50,
            fng_classification="Neutral", funding_rate_pct=0.1,
            ust10y_yield=4.0, dxy_index=100.0, macro_alignment="NEUTRAL",
            all_metrics={}, execution_mode="paper",
        )
        self.assertTrue(ok)
        self._assert_shapes(["paper"])

    def test_record_token_audit_carries_mode(self):
        ok = self.client.record_token_audit(
            address="A1", symbol="GOOD", name="Good", chain="solana",
            dex_id="raydium", price_usd=0.01, liquidity_usd=20000.0,
            volume_24h_usd=9000.0, risk_score=10, risk_level="SAFE",
            is_honeypot=False, audit_details={"x": 1}, execution_mode="paper",
        )
        self.assertTrue(ok)
        self._assert_shapes(["paper"])

    def test_record_journal_entry_carries_mode(self):
        ok = self.client.record_journal_entry(
            event_type="POSITION_OPENED", symbol="BTCUSDT",
            details={"a": 1}, execution_mode="paper",
        )
        self.assertTrue(ok)
        self._assert_shapes(["paper"])

    def test_schema_sql_file_mirrors_init_schema(self):
        """The paste-able neon_schema.sql must not drift from init_schema()."""
        sql_path = Path(__file__).resolve().parent.parent / "s3ntinel" / "db" / "neon_schema.sql"
        self.assertTrue(sql_path.exists(), f"missing {sql_path}")
        sql = " ".join(sql_path.read_text(encoding="utf-8").lower().split())
        for fragment in [
            "create table if not exists cron_telemetry",
            "create table if not exists radar_snapshots",
            "create table if not exists trade_journal",
            "create table if not exists token_audits",
            "create table if not exists meme_token_tracking",
            "alter table cron_telemetry add column if not exists execution_mode varchar(16) not null default 'paper'",
            "alter table radar_snapshots add column if not exists mode varchar(16) not null default 'paper'",
            "alter table trade_journal add column if not exists mode varchar(16) not null default 'paper'",
            "alter table token_audits add column if not exists mode varchar(16) not null default 'paper'",
        ]:
            self.assertIn(" ".join(fragment.split()), sql)

    def test_sync_journal_file_stamps_row_modes(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            path.write_text(
                json.dumps({"event": "A", "mode": "live", "data": {"symbol": "X"}}) + "\n"
                + json.dumps({"event": "B", "data": {"symbol": "Y"}}) + "\n",  # legacy row
                encoding="utf-8",
            )
            synced = self.client.sync_journal_file(str(path))
        self.assertEqual(synced, 2)
        # INSERT params are (mode, event, symbol, details); legacy = paper.
        self._assert_shapes(["live", "paper"])


if __name__ == "__main__":
    unittest.main()
