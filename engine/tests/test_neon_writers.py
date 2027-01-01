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
        self.rowcount = 1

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
        inserts = self._inserts()
        self.assertEqual(len(inserts), 2)
        for query, params in inserts:
            self.assertEqual(query.count("%s"), len(params), query)
            self.assertIn("ON CONFLICT", query)
            self.assertEqual(len(params[0]), 64)  # client_id sha256 hex
        # Params are (client_id, timestamp, mode, event, symbol, details);
        # legacy row (no mode field) stamps paper.
        self.assertEqual([p[2] for _, p in inserts], ["live", "paper"])
        self.assertEqual([p[3] for _, p in inserts], ["A", "B"])

    def test_journal_client_id_stable_and_content_sensitive(self):
        from s3ntinel.db.neon import _journal_client_id
        row = {"event": "A", "timestamp": "2026-12-31T00:00:00+00:00", "data": {"x": 1}}
        same = {"data": {"x": 1}, "timestamp": "2026-12-31T00:00:00+00:00", "event": "A"}
        diff = {"event": "A", "timestamp": "2026-12-31T00:00:01+00:00", "data": {"x": 1}}
        self.assertEqual(_journal_client_id(row), _journal_client_id(same))
        self.assertNotEqual(_journal_client_id(row), _journal_client_id(diff))

    def test_restore_journal_rebuilds_union_sorted(self):
        from contextlib import contextmanager
        from s3ntinel.db.neon import _journal_client_id

        r1 = {"event": "A", "timestamp": "2026-12-31T00:00:00+00:00", "data": {"i": 1}}
        r2 = {"event": "B", "timestamp": "2026-12-31T01:00:00+00:00", "data": {"i": 2}}
        r3 = {"event": "C", "timestamp": "2026-12-31T02:00:00+00:00", "data": {"i": 3}}
        remote_rows = [(_journal_client_id(r), r) for r in (r1, r2)]

        class _Cur:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, query, params=None):
                pass

            def fetchall(self):
                return list(remote_rows)

        class _Conn:
            def cursor(self, **kw):
                return _Cur()

        @contextmanager
        def fake_connection():
            yield _Conn()

        self.client.connection = fake_connection
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            # Local has r3 (newer, unsynced) + a torn line.
            path.write_text(json.dumps(r3) + "\n{corrupt\n", encoding="utf-8")
            added = self.client.restore_journal_file(str(path))
            self.assertEqual(added, 2)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(l)["event"] for l in lines], ["A", "B", "C"])
            # Second restore is a no-op (byte-identical file).
            before = path.read_bytes()
            self.assertEqual(self.client.restore_journal_file(str(path)), 0)
            self.assertEqual(path.read_bytes(), before)

    def test_recent_ticks_rows_are_json_safe(self):
        # Regression sweep after the /api/tokens/tracked Decimal 500:
        # get_recent_ticks must not leak Decimal/datetime row values
        # to API serialization.
        from contextlib import contextmanager
        from datetime import datetime, timezone
        from decimal import Decimal

        rows_in = [{
            "id": 7,
            "timestamp_utc": datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc),
            "duration_seconds": Decimal("1.50"), "status": "success",
            "mode": "paper", "feeds_synced": 4,
            "btc_price": Decimal("97400.25"), "summary": "ok",
        }]

        class _Cur:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, query, params=None):
                pass

            def fetchall(self):
                return list(rows_in)

        class _Conn:
            def cursor(self, **kwargs):
                return _Cur()

        @contextmanager
        def fake_connection():
            yield _Conn()

        self.client.connection = fake_connection
        rows = self.client.get_recent_ticks(limit=5)
        self.assertEqual(rows[0]["duration_seconds"], 1.5)
        self.assertIsInstance(rows[0]["duration_seconds"], float)
        self.assertEqual(rows[0]["btc_price"], 97400.25)
        self.assertEqual(rows[0]["timestamp_utc"], "2026-12-31T12:00:00+00:00")
        json.dumps(rows)  # must not raise

    def test_json_safe_neutralizes_non_finite_numbers(self):
        # #69/#70 audit: Decimal('Infinity') -> float('inf') still
        # emits bare Infinity/NaN tokens that strict JSON parsers
        # (browsers) reject. Non-finite degrades to None everywhere.
        from decimal import Decimal
        from s3ntinel.db.neon import _json_safe

        for poisoned in (Decimal("Infinity"), Decimal("-Infinity"),
                         Decimal("NaN"), Decimal("1e999"),
                         float("inf"), float("-inf"), float("nan")):
            self.assertIsNone(_json_safe(poisoned), poisoned)
        self.assertEqual(_json_safe(Decimal("2.5")), 2.5)
        self.assertEqual(_json_safe({"a": [Decimal("Infinity"), 3]}),
                         {"a": [None, 3]})
        json.dumps(_json_safe({"x": Decimal("NaN")}), allow_nan=False)


if __name__ == "__main__":
    unittest.main()
