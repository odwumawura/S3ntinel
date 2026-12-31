"""Phase B2 Training Season tests (vision §3/§11/§14):

- season.py: engine-owned state lifecycle (start/day/end, fail-closed
  on missing/corrupt), stamp, sleeve accounting, Day-30 verdicts.
- journal/reflection isolation: season-stamped rows never pollute
  trading-wallet summaries, the meme gate, or Reflection postmortems.
- API over real HTTP: /api/season/status|start|end with 409 guards.
"""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from s3ntinel.execution import season
from s3ntinel.execution.journal import (ExecutionJournal,
                                        merge_journal_summary,
                                        summarize_journal)
from s3ntinel.execution.reflection import build_postmortems

T0 = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)


def _majors_pair(strategy, pnl, *, season_flag=True, symbol="ETHUSDT"):
    stamp = {"season": season_flag, "season_day": 1 if season_flag else None}
    return [
        {"event": "POSITION_OPENED", "timestamp": "2026-12-30T12:00:00+00:00",
         **stamp, "data": {"symbol": symbol, "strategy": strategy}},
        {"event": "POSITION_CLOSED", "timestamp": "2026-12-30T13:00:00+00:00",
         **stamp, "data": {"symbol": symbol, "pnl_usd": pnl, "pnl_r": 1.0}},
    ]


def _meme_close(pnl, *, season_flag=True):
    return {"event": "MOONBAG_EXITED", "timestamp": "2026-12-30T14:00:00+00:00",
            "season": season_flag, "season_day": 1 if season_flag else None,
            "data": {"net_profit_usd": pnl}}


class TestSeasonState(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "season_state.json"

    def test_missing_state_is_inactive_never_invented(self):
        st = season.get_season_state(self.path, now=T0)
        self.assertFalse(st["active"])
        self.assertIsNone(st["day"])
        self.assertIsNone(st["started_at"])
        self.assertEqual(season.season_stamp(self.path, now=T0),
                         {"season": False, "season_day": None})

    def test_corrupt_state_fails_closed(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertFalse(season.get_season_state(self.path, now=T0)["active"])

    def test_start_day_math_and_stamp(self):
        st = season.start_season(self.path, now=T0)
        self.assertTrue(st["active"])
        self.assertEqual(st["day"], 1)
        self.assertEqual(st["days_remaining"], 30)
        self.assertEqual(st["sleeve_usd"], 1000.0)
        day3 = season.get_season_state(
            self.path, now=T0 + timedelta(days=2, hours=3))
        self.assertEqual(day3["day"], 3)
        self.assertEqual(day3["days_remaining"], 28)
        self.assertEqual(
            season.season_stamp(self.path, now=T0 + timedelta(days=2))["season_day"], 3)

    def test_double_start_and_idle_end_raise(self):
        season.start_season(self.path, now=T0)
        with self.assertRaises(ValueError):
            season.start_season(self.path, now=T0)
        ended = season.end_season(self.path, now=T0 + timedelta(days=30),
                                  verdicts={"strategies": {}})
        self.assertFalse(ended["active"])
        self.assertEqual(ended["day"], 31)
        self.assertEqual(ended["verdicts"], {"strategies": {}})
        with self.assertRaises(ValueError):
            season.end_season(self.path, now=T0)

    def test_restart_after_end_allowed(self):
        season.start_season(self.path, now=T0)
        season.end_season(self.path, now=T0 + timedelta(days=30))
        st = season.start_season(self.path, now=T0 + timedelta(days=31))
        self.assertTrue(st["active"])
        self.assertIsNone(st["verdicts"])


class TestSeasonMath(unittest.TestCase):
    def _entries(self):
        rows = []
        rows += _majors_pair("WinnerStrat", 10.0)
        rows += _majors_pair("WinnerStrat", 20.0)
        rows += _majors_pair("LoserStrat", -5.0)
        rows += _majors_pair("LoserStrat", -15.0)
        rows += _majors_pair("OneTrade", 7.0)
        rows += [_meme_close(-3.0), _meme_close(4.0)]
        rows += _majors_pair("TradingWalletStrat", 999.0, season_flag=False)
        rows += [_meme_close(555.0, season_flag=False)]
        return rows

    def test_sleeve_summary_ignores_non_season(self):
        s = season.season_sleeve_summary(self._entries())
        # 10+20-5-15+7-3+4 = 18
        self.assertEqual(s["season_pnl_usd"], 18.0)
        self.assertEqual(s["sleeve_equity_usd"], 1018.0)
        self.assertEqual(s["closed_trades"], 7)
        self.assertEqual(s["by_strategy"]["MoonbagSniper"], 2)
        self.assertNotIn("TradingWalletStrat", s["by_strategy"])

    def test_drawdown_peak_to_trough(self):
        rows = (_majors_pair("S", 50.0) + _majors_pair("S", -80.0)
                + _majors_pair("S", 10.0))
        s = season.season_sleeve_summary(rows)
        self.assertEqual(s["max_drawdown_usd"], 80.0)
        self.assertEqual(s["season_pnl_usd"], -20.0)

    def test_verdict_labels(self):
        v = season.build_season_verdicts(self._entries(), min_trades=2)
        self.assertEqual(v["strategies"]["WinnerStrat"]["verdict"], "graduate")
        self.assertEqual(v["strategies"]["WinnerStrat"]["expectancy_usd"], 15.0)
        self.assertEqual(v["strategies"]["LoserStrat"]["verdict"], "kill")
        self.assertEqual(v["strategies"]["OneTrade"]["verdict"],
                         "insufficient_evidence")
        self.assertEqual(v["strategies"]["MoonbagSniper"]["trades"], 2)
        self.assertEqual(v["sleeve"]["season_pnl_usd"], 18.0)

    def test_boundary_open_before_season_strategy_resolved(self):
        # Hardening: position opened BEFORE the season, closed DURING
        # it — close-time attribution counts it in the sleeve, and the
        # strategy resolves from the open row (not "unknown").
        rows = [
            {"event": "POSITION_OPENED", "timestamp": "2026-12-29T12:00:00+00:00",
             "season": False, "season_day": None,
             "data": {"symbol": "ETHUSDT", "strategy": "BoundaryStrat"}},
            {"event": "POSITION_CLOSED", "timestamp": "2026-12-30T13:00:00+00:00",
             "season": True, "season_day": 1,
             "data": {"symbol": "ETHUSDT", "pnl_usd": 12.0}},
        ]
        s = season.season_sleeve_summary(rows)
        self.assertEqual(s["by_strategy"], {"BoundaryStrat": 1})
        self.assertEqual(s["season_pnl_usd"], 12.0)

    def test_fifo_queue_stays_honest_across_boundary(self):
        # Non-season pair consumes its open; the season close pairs
        # with the season open, not the pre-season leftover.
        rows = (_majors_pair("OldStrat", 1.0, season_flag=False)
                + _majors_pair("NewStrat", 2.0, season_flag=True))
        s = season.season_sleeve_summary(rows)
        self.assertEqual(s["by_strategy"], {"NewStrat": 1})
        # Season open closed AFTER season ends: close not stamped →
        # not a season pair (wallet-side by close attribution).
        rows2 = [
            {"event": "POSITION_OPENED", "timestamp": "2026-12-30T12:00:00+00:00",
             "season": True, "season_day": 3,
             "data": {"symbol": "ETHUSDT", "strategy": "LateStrat"}},
            {"event": "POSITION_CLOSED", "timestamp": "2027-01-31T13:00:00+00:00",
             "season": False, "season_day": None,
             "data": {"symbol": "ETHUSDT", "pnl_usd": 9.0}},
        ]
        self.assertEqual(season.season_sleeve_summary(rows2)["closed_trades"], 0)

    def test_write_state_hygiene(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "season_state.json"
            season.start_season(path, now=T0)
            season.end_season(path, now=T0 + timedelta(days=1))
            season.start_season(path, now=T0 + timedelta(days=2))
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(loaded["active"])
            leftovers = [n for n in os.listdir(td) if n.endswith(".tmp")]
            self.assertEqual(leftovers, [])

    def test_flat_verdict_on_zero_expectancy(self):
        rows = _majors_pair("Flat", 5.0) + _majors_pair("Flat", -5.0)
        v = season.build_season_verdicts(rows, min_trades=2)
        self.assertEqual(v["strategies"]["Flat"]["verdict"], "flat")


class TestSeasonExclusion(unittest.TestCase):
    """Season evidence must never enter trading stats / gate / Reflection."""

    def test_summarize_and_merge_skip_season_rows(self):
        rows = (_majors_pair("S", 999.0, season_flag=False)
                + _majors_pair("S", 50.0, season_flag=True)
                + [_meme_close(777.0, season_flag=False),
                   _meme_close(33.0, season_flag=True)])
        summ = summarize_journal(rows)
        self.assertEqual(summ["closed_trades"], 1)
        self.assertEqual(summ["total_pnl_usd"], 999.0)
        merged = merge_journal_summary(summ, rows)
        self.assertEqual(merged["meme_closed_trades"], 1)
        self.assertEqual(merged["meme_pnl_usd"], 777.0)

    def test_reflection_skips_season_pairs(self):
        rows = (_majors_pair("SeasonStrat", 50.0, season_flag=True,
                             symbol="SEAUSDT")
                + _majors_pair("LiveStrat", 5.0, season_flag=False))
        posts = build_postmortems(rows)
        symbols = [p.get("symbol") for p in posts]
        self.assertEqual(symbols, ["ETHUSDT"])

    def test_gate_window_excludes_season_rows(self):
        from s3ntinel.modes.sniper.gate import build_meme_gate_report
        base = datetime(2026, 12, 1, tzinfo=timezone.utc)
        rows = []
        # epoch opener (non-season approval) then season + real exits
        rows.append({"event": "MEME_APPROVAL_GRANTED",
                     "timestamp": (base + timedelta(days=1)).isoformat(),
                     "season": False, "data": {"address": "A"}})
        rows.append({"event": "MOONBAG_SNIPE_OPENED",
                     "timestamp": (base + timedelta(days=1, hours=1)).isoformat(),
                     "season": False,
                     "data": {"address": "A",
                              "approval_source": "USER_APPROVAL_TOKEN"}})
        rows.append({"event": "MOONBAG_EXITED",
                     "timestamp": (base + timedelta(days=9)).isoformat(),
                     "season": True, "season_day": 2,
                     "data": {"net_profit_usd": -9.0}})
        rows.append({"event": "MOONBAG_EXITED",
                     "timestamp": (base + timedelta(days=9, hours=1)).isoformat(),
                     "season": False, "season_day": None,
                     "data": {"net_profit_usd": 6.0}})
        report = build_meme_gate_report(
            rows, now=(base + timedelta(days=10)).timestamp())
        self.assertEqual(report["expectancy"]["closed_trades_with_pnl"], 1)
        self.assertEqual(report["expectancy"]["expectancy_usd"], 6.0)


class TestSeasonAPI(unittest.TestCase):
    """HTTP lifecycle with temp season state + crafted journal reads."""

    def setUp(self):
        from s3ntinel import api
        self.api = api
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state_file = Path(self.tmp.name) / "engine_state.json"
        self.season_file = Path(self.tmp.name) / "season_state.json"
        self.journal_path = Path(self.tmp.name) / "journal.jsonl"
        self._orig_state_file = api.STATE_FILE
        self._orig_journal = api.journal
        api.STATE_FILE = self.state_file
        api.journal = ExecutionJournal(log_path=self.journal_path)
        self.state_file.write_text(json.dumps({
            "kill_switch": False, "wallet_balance": 1000.0,
            "active_position": None, "active_positions": [],
        }), encoding="utf-8")
        env = dict(os.environ)
        env.pop("EXECUTION_MODE", None)
        self._patches = [
            mock.patch("s3ntinel.execution.operating_mode._state_path",
                       return_value=self.state_file),
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch("s3ntinel.execution.season._state_path",
                       return_value=self.season_file),
            mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                       return_value=(_majors_pair("WinnerStrat", 10.0)
                                     + _majors_pair("WinnerStrat", 30.0), 0)),
        ]
        for p in self._patches:
            p.start()
        self.addCleanup(self._restore)
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _restore(self):
        for p in self._patches:
            p.stop()
        self.api.STATE_FILE = self._orig_state_file
        self.api.journal = self._orig_journal

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def _request(self, method, path):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", method=method,
            data=b"{}" if method == "POST" else None,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_status_starts_inactive(self):
        code, payload = self._request("GET", "/api/season/status")
        self.assertEqual(code, 200, payload)
        self.assertTrue(payload["available"])
        self.assertFalse(payload["season"]["active"])
        self.assertEqual(payload["digest"]["sleeve_equity_usd"], 1040.0)

    def test_start_end_lifecycle_and_guards(self):
        code, payload = self._request("POST", "/api/season/start")
        self.assertEqual(code, 200, payload)
        self.assertTrue(payload["season"]["active"])
        code, payload = self._request("POST", "/api/season/start")
        self.assertEqual(code, 409, payload)
        code, payload = self._request("POST", "/api/season/end")
        self.assertEqual(code, 200, payload)
        self.assertFalse(payload["season"]["active"])
        verdicts = payload["season"]["verdicts"]
        self.assertIsNotNone(verdicts)
        self.assertEqual(verdicts["strategies"]["WinnerStrat"]["trades"], 2)
        code, payload = self._request("POST", "/api/season/end")
        self.assertEqual(code, 409, payload)
        events = [json.loads(l).get("event") for l in
                  self.journal_path.read_text(encoding="utf-8").splitlines() if l]
        self.assertIn("SEASON_STARTED", events)
        self.assertIn("SEASON_VERDICT", events)


if __name__ == "__main__":
    unittest.main()
