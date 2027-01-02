"""M5 meme-gate tests: shakedown + paper-evidence gate from journal data.

Pure-builder cases use synthetic journal entries (journal rows are our
own records, not market data). Epoch rule proven: pre-approval-era
trades (old accounting) neither start the clock nor count. Worker
moonbag-update wiring proven with a mocked price scan.
"""
import json
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

from s3ntinel.modes.sniper.gate import build_meme_gate_report, read_journal_entries

NOW = datetime(2027, 1, 31, 12, 0, 0, tzinfo=timezone.utc).timestamp()
DAY = 86400.0


def _ts(days_ago: float) -> str:
    return datetime.fromtimestamp(NOW - days_ago * DAY, tz=timezone.utc).isoformat()


def _entry(event, days_ago, data=None):
    return {"timestamp": _ts(days_ago), "event": event, "mode": "paper", "data": data or {}}


def _token_open(days_ago):
    return _entry("MOONBAG_SNIPE_OPENED", days_ago,
                  {"address": "MintA", "amount_usd": 5.0, "approval_source": "USER_APPROVAL_TOKEN"})


def _exit(days_ago, pnl="omit"):
    data = {"action": "MOONBAG_EXITED"}
    if pnl != "omit":
        data["net_profit_usd"] = pnl
    return _entry("MOONBAG_EXITED", days_ago, data)


def _closes(n, pnl_each, days_ago=1.0):
    return [_exit(days_ago, pnl_each) for _ in range(n)]


class TestGatePhases(unittest.TestCase):
    def test_not_started_without_approval_era_open(self):
        # Old-style entries (pre-approval accounting) must not start the clock.
        entries = [
            _entry("MEME_SNIPE_ENTERED", 5, {"token": "Bonk", "size_usd": 10.0}),
            _exit(5, 13.65),
        ]
        report = build_meme_gate_report(entries, now=NOW)
        self.assertEqual(report["phase"], "NOT_STARTED")
        self.assertIsNone(report["epoch"])
        self.assertEqual(report["counters"]["closed_trades"], 0)
        self.assertTrue(report["pilot"]["blocked"])
        self.assertTrue(any("clock not started" in b.lower() for b in report["blockers"]))

    def test_empty_journal_not_started(self):
        report = build_meme_gate_report([], now=NOW)
        self.assertEqual(report["phase"], "NOT_STARTED")

    def test_shakedown_phase_and_checklist(self):
        entries = [
            _entry("MEME_APPROVAL_GRANTED", 3),
            _token_open(3),
        ]
        report = build_meme_gate_report(entries, now=NOW)
        self.assertEqual(report["phase"], "SHAKEDOWN")
        self.assertEqual(report["days_since_epoch"], 3.0)
        self.assertFalse(report["shakedown_complete"])
        self.assertTrue(report["checklist"]["approval_flow_exercised"])
        self.assertFalse(report["checklist"]["moonbag_2x_sale_fired"])
        self.assertFalse(report["shakedown_checklist_complete"])

    def test_gate_in_progress_counts_and_expectancy(self):
        entries = [_token_open(10)]
        entries += [_exit(1, p) for p in (2.0, -1.0, 3.0, -0.5, 1.5)]
        report = build_meme_gate_report(entries, now=NOW)
        self.assertEqual(report["phase"], "GATE_IN_PROGRESS")
        self.assertTrue(report["shakedown_complete"])
        self.assertEqual(report["gate_days_elapsed"], 3.0)
        self.assertEqual(report["expectancy"]["closed_trades_with_pnl"], 5)
        self.assertEqual(report["expectancy"]["expectancy_usd"], 1.0)
        self.assertEqual(report["expectancy"]["total_pnl_usd"], 5.0)
        self.assertFalse(report["criteria"]["closed_trades_ok"])
        self.assertTrue(report["criteria"]["expectancy_ok"])
        self.assertTrue(any("5 of 50" in b for b in report["blockers"]))

    def test_criteria_met_phase_but_pilot_still_blocked(self):
        entries = [_token_open(25)] + _closes(55, 0.2)
        entries.append(_entry("MOONBAG_CAPITAL_RECOVERED", 20, {"recovered_usd": 5.0}))
        report = build_meme_gate_report(entries, now=NOW)
        self.assertEqual(report["phase"], "CRITERIA_MET")
        self.assertTrue(report["criteria"]["all_met"])
        self.assertEqual(report["gate_days_elapsed"], 18.0)
        # Instrumentation only: pilot remains blocked on owner approval.
        self.assertTrue(report["pilot"]["blocked"])
        self.assertIn("owner approval", report["pilot"]["reason"].lower())

    def test_negative_expectancy_blocks(self):
        entries = [_token_open(25)] + _closes(55, -0.1)
        report = build_meme_gate_report(entries, now=NOW)
        self.assertFalse(report["criteria"]["expectancy_ok"])
        self.assertNotEqual(report["phase"], "CRITERIA_MET")
        self.assertTrue(any("expectancy" in b.lower() for b in report["blockers"]))

    def test_close_without_pnl_excluded_and_flagged(self):
        entries = [_token_open(10), _exit(1, 2.0), _exit(1)]  # second close: no pnl
        report = build_meme_gate_report(entries, now=NOW)
        self.assertEqual(report["counters"]["closed_trades"], 2)
        self.assertEqual(report["counters"]["closes_with_pnl"], 1)
        self.assertEqual(report["counters"]["closes_without_pnl"], 1)
        self.assertFalse(report["checklist"]["exit_pnl_recorded"])
        self.assertTrue(report["checklist"]["exit_management_exercised"])

    def test_pre_epoch_and_major_trades_ignored(self):
        entries = [
            _exit(40, 99.0),          # before epoch: must not count
            _token_open(10),          # epoch
            _entry("POSITION_CLOSED", 1, {"pnl_usd": 50.0, "trade_type": "spot"}),
            _exit(1, 1.0),
        ]
        report = build_meme_gate_report(entries, now=NOW)
        self.assertEqual(report["counters"]["closes_with_pnl"], 1)
        self.assertEqual(report["expectancy"]["total_pnl_usd"], 1.0)

    def test_season_stamped_open_never_starts_epoch(self):
        # Hardening (reproduce-first): the journal auto-stamps
        # season=true during a Training Season, dashboard opens
        # included. Excluded-lane rows must not start the clock or
        # credit gate days (the counting window already excludes
        # them; the epoch search must match).
        season_open = _token_open(20)
        season_open["season"] = True
        entries = [season_open, _token_open(10)]  # real epoch 10d ago
        report = build_meme_gate_report(entries, now=NOW)
        self.assertEqual(report["days_since_epoch"], 10.0)
        self.assertEqual(report["counters"]["paper_trades_opened"], 1)
        # Season-only history: clock never started at all.
        report2 = build_meme_gate_report([season_open], now=NOW)
        self.assertEqual(report2["phase"], "NOT_STARTED")
        self.assertIsNone(report2["epoch"])

    def test_approval_granted_before_open_satisfies_checklist(self):
        # Real flow: MEME_APPROVAL_GRANTED precedes the token open
        # (pre-epoch by minutes). One complete flow must satisfy the
        # checklist item — the counted open proves grant+consume.
        entries = [
            _entry("MEME_APPROVAL_GRANTED", 3.002),
            _token_open(3),
        ]
        report = build_meme_gate_report(entries, now=NOW)
        self.assertTrue(report["checklist"]["approval_flow_exercised"])
        self.assertEqual(report["counters"]["paper_trades_opened"], 1)

    def test_nonfinite_pnl_never_counts(self):
        # Strict journal discipline: inf/nan PnL rows are corrupt,
        # excluded from expectancy like missing PnL — never counted
        # toward the 50 or allowed to fake positive expectancy.
        entries = [_token_open(10)]
        entries += [_exit(1, float("inf")) for _ in range(50)]
        entries += [_exit(1, float("nan")) for _ in range(5)]
        report = build_meme_gate_report(entries, now=NOW)
        self.assertEqual(report["counters"]["closes_with_pnl"], 0)
        self.assertEqual(report["counters"]["closes_without_pnl"], 55)
        self.assertFalse(report["criteria"]["expectancy_ok"])
        self.assertFalse(report["checklist"]["exit_pnl_recorded"])

    def test_unparseable_timestamps_excluded_not_fatal(self):
        entries = [_token_open(10), {"timestamp": "not-a-date", "event": "MOONBAG_EXITED", "data": {"net_profit_usd": 5.0}}]
        report = build_meme_gate_report(entries, now=NOW)
        self.assertEqual(report["journal"]["excluded_unparseable_timestamp"], 1)
        self.assertEqual(report["counters"]["closes_with_pnl"], 0)


class TestGateJournalReader(unittest.TestCase):
    def test_corrupt_lines_tolerated_and_counted(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            good = _entry("MOONBAG_SNIPE_OPENED", 1, {"approval_source": "USER_APPROVAL_TOKEN"})
            path.write_text("\n".join([json.dumps(good), "{torn", json.dumps(_exit(0, 1.0))]) + "\n",
                            encoding="utf-8")
            entries, corrupt = read_journal_entries(path)
            self.assertEqual(corrupt, 1)
            self.assertEqual(len(entries), 2)


class TestGateAPI(unittest.TestCase):
    def setUp(self):
        from s3ntinel import api
        from s3ntinel.config import settings

        self.api = api
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._orig_output_dir = settings.output_dir
        settings.output_dir = Path(self.tmp.name)
        self.addCleanup(setattr, settings, "output_dir", self._orig_output_dir)
        entries = [
            _entry("MEME_APPROVAL_GRANTED", 2),
            _entry("MOONBAG_SNIPE_OPENED", 2, {"approval_source": "USER_APPROVAL_TOKEN"}),
        ]
        # Re-stamp fixture entries relative to wall-clock now for the live API.
        real_now = datetime.now(timezone.utc)
        stamped = []
        for e in entries:
            e = dict(e)
            e["timestamp"] = (real_now - timedelta(days=2)).isoformat()
            stamped.append(e)
        (settings.output_dir / "journal.jsonl").write_text(
            "\n".join(json.dumps(e) for e in stamped) + "\n", encoding="utf-8")
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def test_gate_endpoint_reports_shakedown(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/meme/gate", method="GET")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = json.loads(resp.read().decode())
                status = resp.status
        except urllib.error.HTTPError as e:
            status, payload = e.code, json.loads(e.read().decode())
        self.assertEqual(status, 200)
        self.assertEqual(payload["phase"], "SHAKEDOWN")
        self.assertTrue(payload["pilot"]["blocked"])


class TestWorkerMoonbagWiring(unittest.TestCase):
    """_update_active_moonbag: production caller for the Exit Law."""

    def setUp(self):
        from s3ntinel import api
        from s3ntinel.modes.sniper import worker

        self.api = api
        self.worker = worker
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state_file = Path(self.tmp.name) / "engine_state.json"
        self._orig_state_file = api.STATE_FILE
        api.STATE_FILE = self.state_file
        self.addCleanup(setattr, api, "STATE_FILE", self._orig_state_file)

    def _seed_moonbag(self, status="ACTIVE", price=4.4):
        from s3ntinel.modes.sniper.executor import MoonbagPosition
        pos = MoonbagPosition(
            token_address="MintA", name="Gate Token", symbol="GATE",
            entry_price_usd=2.0, current_price_usd=2.0, initial_amount_usd=10.0,
            tokens_total=5.0, tokens_remaining=5.0, capital_recovered=False,
            highest_price_usd=2.0, trailing_stop_usd=1.5,
            entry_time="2027-01-01T00:00:00+00:00", status=status,
        )
        self.state_file.write_text(json.dumps({
            "kill_switch": False, "wallet_balance": 100.0,
            "active_moonbag": pos.to_dict(),
        }), encoding="utf-8")
        return pos

    def _state(self):
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def test_2x_price_fires_half_sale_and_persists(self):
        self._seed_moonbag()
        report = SimpleNamespace(price_usd=4.4, address="MintA")
        with mock.patch.object(self.worker, "scan_onchain_token", return_value=report) as scan:
            self.worker._update_active_moonbag()
        scan.assert_called_once_with("MintA")
        updated = self._state()["active_moonbag"]
        self.assertTrue(updated["capital_recovered"])  # 2.2x clears haircut proceeds >= $10
        self.assertEqual(updated["status"], "FREE_MOONBAG")
        self.assertAlmostEqual(updated["tokens_remaining"], 2.5)

    def test_closed_position_skips_scan(self):
        self._seed_moonbag(status="CLOSED")
        with mock.patch.object(self.worker, "scan_onchain_token") as scan:
            self.worker._update_active_moonbag()
        scan.assert_not_called()

    def test_no_moonbag_is_noop(self):
        self.state_file.write_text(json.dumps({"kill_switch": False}), encoding="utf-8")
        with mock.patch.object(self.worker, "scan_onchain_token") as scan:
            self.worker._update_active_moonbag()
        scan.assert_not_called()

    def test_scan_failure_skips_cycle_without_raising(self):
        self._seed_moonbag()
        with mock.patch.object(self.worker, "scan_onchain_token",
                                 side_effect=RuntimeError("dex down")):
            self.worker._update_active_moonbag()  # must not raise
        self.assertEqual(self._state()["active_moonbag"]["status"], "ACTIVE")

    def _seed_stagnant_moonbag(self):
        from s3ntinel.modes.sniper.executor import MoonbagPosition
        opened = (datetime.now(timezone.utc) - timedelta(hours=5)).strftime(
            "%Y-%m-%d %H:%M:%S UTC")
        pos = MoonbagPosition(
            token_address="MintA", name="Gate Token", symbol="GATE",
            entry_price_usd=2.0, current_price_usd=2.0, initial_amount_usd=10.0,
            tokens_total=5.0, tokens_remaining=5.0, capital_recovered=False,
            highest_price_usd=2.0, trailing_stop_usd=1.5,
            entry_time=opened, status="ACTIVE",
        )
        self.state_file.write_text(json.dumps({
            "kill_switch": False, "wallet_balance": 100.0,
            "active_moonbag": pos.to_dict(),
        }), encoding="utf-8")
        return pos

    @staticmethod
    def _fake_journal():
        class FakeJournal:
            def __init__(self):
                self.rows = []

            def log(self, event, data):
                self.rows.append((event, data))
        return FakeJournal()

    def test_shadow_journalled_after_state_save(self):
        from s3ntinel.modes.sniper import executor as ex_mod
        self._seed_stagnant_moonbag()
        fake_journal = self._fake_journal()
        report = SimpleNamespace(price_usd=1.8, momentum_score=-3.0,
                                 volume_5m_usd=42.0)
        with mock.patch.object(ex_mod, "journal", fake_journal), \
             mock.patch.object(self.worker, "scan_onchain_token",
                               return_value=report):
            self.worker._update_active_moonbag()
        updated = self._state()["active_moonbag"]
        self.assertTrue(updated["time_stop_shadow_fired"])
        shadow = [r for r in fake_journal.rows
                  if r[0] == "MOONBAG_TIME_STOP_SHADOW"]
        self.assertEqual(len(shadow), 1)
        self.assertEqual(shadow[0][1]["momentum_score"], -3.0)
        self.assertEqual(shadow[0][1]["volume_5m_usd"], 42.0)

    def test_shadow_not_journalled_when_state_save_fails(self):
        # State-first ordering: a failed save must leave the stored
        # position not-fired and write NO shadow row, so the next
        # cycle retries cleanly instead of duplicating evidence.
        from s3ntinel.modes.sniper import executor as ex_mod
        self._seed_stagnant_moonbag()
        fake_journal = self._fake_journal()
        report = SimpleNamespace(price_usd=1.8, momentum_score=-3.0,
                                 volume_5m_usd=42.0)
        with mock.patch.object(ex_mod, "journal", fake_journal), \
             mock.patch.object(self.worker, "scan_onchain_token",
                               return_value=report), \
             mock.patch.object(self.api, "save_engine_state",
                               side_effect=RuntimeError("disk full")):
            self.worker._update_active_moonbag()  # must not raise
        self.assertEqual(fake_journal.rows, [])
        self.assertFalse(
            self._state()["active_moonbag"]["time_stop_shadow_fired"])

    def test_nonfinite_scan_price_skips_cycle(self):
        from s3ntinel.modes.sniper import executor as ex_mod
        for bad in (float("nan"), float("inf")):
            with self.subTest(price=bad):
                self._seed_stagnant_moonbag()
                fake_journal = self._fake_journal()
                report = SimpleNamespace(price_usd=bad, momentum_score=1.0,
                                         volume_5m_usd=10.0)
                with mock.patch.object(ex_mod, "journal", fake_journal), \
                     mock.patch.object(self.worker, "scan_onchain_token",
                                       return_value=report):
                    self.worker._update_active_moonbag()
                updated = self._state()["active_moonbag"]
                self.assertEqual(updated["status"], "ACTIVE")
                self.assertEqual(updated["recovered_usd"], 0.0)
                self.assertFalse(updated["time_stop_shadow_fired"])
                self.assertEqual(fake_journal.rows, [])


class TestReadJournalTail(unittest.TestCase):
    """Tail-read equivalence: last-N semantics, corrupt tolerance."""

    def _write(self, td, lines: list[str], trailing_newline=True):
        p = Path(td) / "journal.jsonl"
        text = "\n".join(lines) + ("\n" if trailing_newline and lines else "")
        p.write_text(text, encoding="utf-8")
        return p

    def _row(self, i):
        return json.dumps({"event": "X", "data": {"i": i}})

    def test_last_n_exact_with_corrupt_counted_in_slice(self):
        with TemporaryDirectory() as td:
            lines = [self._row(i) for i in range(50)]
            lines[47] = "CORRUPT{"
            p = self._write(td, lines)
            entries, corrupt = read_journal_entries(p, max_lines=5)
            self.assertEqual([e["data"]["i"] for e in entries], [45, 46, 48, 49])
            self.assertEqual(corrupt, 1)

    def test_fewer_lines_than_limit_and_no_trailing_newline(self):
        with TemporaryDirectory() as td:
            p = self._write(td, [self._row(0), self._row(1)], trailing_newline=False)
            entries, corrupt = read_journal_entries(p, max_lines=20)
            self.assertEqual([e["data"]["i"] for e in entries], [0, 1])
            self.assertEqual(corrupt, 0)

    def test_empty_and_missing_files(self):
        with TemporaryDirectory() as td:
            p = self._write(td, [])
            self.assertEqual(read_journal_entries(p), ([], 0))
            self.assertEqual(read_journal_entries(Path(td) / "nope.jsonl"), ([], 0))

    def test_nonpositive_limit_returns_nothing(self):
        with TemporaryDirectory() as td:
            p = self._write(td, [self._row(0)])
            self.assertEqual(read_journal_entries(p, max_lines=0), ([], 0))
            self.assertEqual(read_journal_entries(p, max_lines=-3), ([], 0))

    def test_large_journal_tail_matches_whole_file_slice(self):
        with TemporaryDirectory() as td:
            lines = [self._row(i) for i in range(5000)]
            lines[100] = "{bad json"
            p = self._write(td, lines)
            entries, corrupt = read_journal_entries(p, max_lines=2000)
            self.assertEqual(len(entries), 2000)
            self.assertEqual(corrupt, 0)  # corrupt line is outside the slice
            self.assertEqual(entries[0]["data"]["i"], 3000)
            self.assertEqual(entries[-1]["data"]["i"], 4999)


if __name__ == "__main__":
    unittest.main()
