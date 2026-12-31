"""Phase C3 Research Plane tests (vision §13.3/§9/§14):

- research.py: hypothesis ledger state machine (seeds, create,
  transitions, detector gating, sleeve busy/kill latch), sleeve
  accounting + kill/graduate rules from journal rows.
- Evidence hygiene: shadow_sleeve-stamped rows never pollute
  wallet summaries, the meme gate, or Reflection (season parity).
- Worker research pass: detector entry → TP exit → auto-kill,
  throttled, fail-soft, journal-stamped.
- API over real HTTP: status/create/transition with 409 guards;
  adoption is owner-recorded ONLY (no-self-apply).
"""
import copy
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

from s3ntinel.config import settings
from s3ntinel.execution import research
from s3ntinel.execution.journal import (ExecutionJournal,
                                        merge_journal_summary,
                                        summarize_journal)
from s3ntinel.execution.reflection import build_postmortems
from s3ntinel.modes.sniper import worker
from s3ntinel.modes.sniper.gate import build_meme_gate_report


class TestLedgerStateMachine(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "research_state.json"

    def test_seeds_present_and_proposed(self):
        st = research.get_research_state(self.path)
        self.assertEqual(set(st["hypotheses"]), {
            "bonding-curve-solana", "graduation-migration-solana",
            "momentum-trending", "copy-trade-smart-money"})
        for hyp in st["hypotheses"].values():
            self.assertEqual(hyp["status"], "proposed")
        self.assertIn("not ported", st["hypotheses"]["momentum-trending"]["note"])
        self.assertEqual(st["sleeves"], {})

    def test_corrupt_state_reads_as_seeded_ledger(self):
        self.path.write_text("{garbage", encoding="utf-8")
        st = research.get_research_state(self.path)
        self.assertIn("bonding-curve-solana", st["hypotheses"])

    def test_create_hypothesis(self):
        with self.assertRaises(ValueError):
            research.create_hypothesis("  ", state_path=self.path)
        hyp = research.create_hypothesis("Funding extremes revert",
                                         detector="momentum",
                                         state_path=self.path)
        self.assertEqual(hyp["status"], "proposed")
        hyp2 = research.create_hypothesis("Another", state_path=self.path)
        self.assertNotEqual(hyp["id"], hyp2["id"])

    def test_start_shadow_binds_sleeve(self):
        hyp = research.transition_hypothesis(
            "bonding-curve-solana", "start_shadow", state_path=self.path)
        self.assertEqual(hyp["status"], "shadow_active")
        st = research.get_research_state(self.path)
        self.assertEqual(st["sleeves"]["bonding_curve"]["status"], "active")
        self.assertEqual(st["sleeves"]["bonding_curve"]["positions"], {})

    def test_assessed_detectors_cannot_start_shadow(self):
        # Momentum stays assessment-only (C3). copy_trade became
        # detector-backed in Phase 4 (smartmoney.py signals), so its
        # sleeve can now start — still shadow-only, still inert
        # without a Helius key at the feed layer.
        with self.assertRaises(ValueError) as ctx:
            research.transition_hypothesis("momentum-trending", "start_shadow",
                                           state_path=self.path)
        self.assertEqual(str(ctx.exception), "detector_not_available")
        hyp = research.transition_hypothesis("copy-trade-smart-money", "start_shadow",
                                             state_path=self.path)
        self.assertEqual(hyp["status"], "shadow_active")

    def test_second_hypothesis_same_detector_is_busy(self):
        research.transition_hypothesis("bonding-curve-solana", "start_shadow",
                                       state_path=self.path)
        hyp = research.create_hypothesis("BC variant", detector="bonding_curve",
                                         state_path=self.path)
        with self.assertRaises(ValueError) as ctx:
            research.transition_hypothesis(hyp["id"], "start_shadow",
                                           state_path=self.path)
        self.assertEqual(str(ctx.exception), "detector_sleeve_busy")

    def test_pause_resume_adopt_reject_kill_flow(self):
        p = self.path
        research.transition_hypothesis("graduation-migration-solana",
                                       "start_shadow", state_path=p)
        hyp = research.transition_hypothesis("graduation-migration-solana",
                                             "pause", state_path=p)
        self.assertEqual(hyp["status"], "paused")
        hyp = research.transition_hypothesis("graduation-migration-solana",
                                             "start_shadow", state_path=p)
        self.assertEqual(hyp["status"], "shadow_active")
        hyp = research.transition_hypothesis("graduation-migration-solana",
                                             "adopt", state_path=p)
        self.assertEqual(hyp["status"], "adopted")
        # changelog recorded
        self.assertEqual([t["action"] for t in hyp["transitions"]],
                         ["start_shadow", "pause", "start_shadow", "adopt"])
        hyp = research.transition_hypothesis("graduation-migration-solana",
                                             "kill", state_path=p)
        self.assertEqual(hyp["status"], "killed")
        st = research.get_research_state(p)
        self.assertEqual(st["sleeves"]["migration"]["status"], "killed")
        self.assertEqual(st["sleeves"]["migration"]["killed_reason"], "owner_kill")

    def test_invalid_transitions_refuse(self):
        p = self.path
        with self.assertRaises(ValueError) as ctx:
            research.transition_hypothesis("bonding-curve-solana", "adopt",
                                           state_path=p)
        self.assertTrue(str(ctx.exception).startswith("invalid_transition:"))
        with self.assertRaises(ValueError):
            research.transition_hypothesis("nope", "adopt", state_path=p)
        with self.assertRaises(ValueError):
            research.transition_hypothesis("bonding-curve-solana", "explode",
                                           state_path=p)
        # killed is terminal
        research.transition_hypothesis("bonding-curve-solana", "kill", state_path=p)
        with self.assertRaises(ValueError):
            research.transition_hypothesis("bonding-curve-solana", "start_shadow",
                                           state_path=p)


def _exit(pnl, sleeve="bonding_curve"):
    return {"event": "SHADOW_EXITED",
            "data": {"shadow_sleeve": sleeve, "net_profit_usd": pnl}}


class TestSleeveStatsAndHealth(unittest.TestCase):
    def test_empty_stats(self):
        s = research.sleeve_stats([], "bonding_curve")
        self.assertEqual(s["closed_trades"], 0)
        self.assertEqual(s["equity_usd"], 1000.0)
        self.assertEqual(s["expectancy_usd"], 0.0)
        self.assertIsNone(research.evaluate_sleeve_health(s))

    def test_expectancy_equity_drawdown(self):
        s = research.sleeve_stats([_exit(100.0), _exit(-50.0),
                                   _exit(999.0, sleeve="migration")],
                                  "bonding_curve")
        self.assertEqual(s["closed_trades"], 2)
        self.assertAlmostEqual(s["expectancy_usd"], 25.0)
        self.assertAlmostEqual(s["equity_usd"], 1050.0)
        self.assertAlmostEqual(s["max_drawdown_usd"], 50.0)
        self.assertAlmostEqual(s["max_drawdown_pct"], 50 / 1100 * 100, places=2)

    def test_loss_limit_kill(self):
        s = research.sleeve_stats([_exit(-260.0)], "bonding_curve")
        self.assertEqual(research.evaluate_sleeve_health(s), "loss_limit")

    def test_drawdown_limit_kill(self):
        s = research.sleeve_stats([_exit(200.0), _exit(-350.0)], "bonding_curve")
        self.assertEqual(research.evaluate_sleeve_health(s), "drawdown_limit")

    def test_negative_expectancy_kill_needs_20_trades(self):
        s19 = research.sleeve_stats([_exit(-1.0)] * 19, "bonding_curve")
        self.assertIsNone(research.evaluate_sleeve_health(s19))
        s20 = research.sleeve_stats([_exit(-1.0)] * 20, "bonding_curve")
        self.assertEqual(research.evaluate_sleeve_health(s20), "negative_expectancy")

    def test_graduate_candidate_needs_50_positive(self):
        s49 = research.sleeve_stats([_exit(0.5)] * 49, "bonding_curve")
        self.assertFalse(research.is_graduate_candidate(s49))
        s50 = research.sleeve_stats([_exit(0.5)] * 50, "bonding_curve")
        self.assertTrue(research.is_graduate_candidate(s50))


class TestShadowMath(unittest.TestCase):
    def test_entry_costs_cpmm(self):
        slip, fee = research.shadow_entry_costs(10.0, 100_000.0)
        self.assertAlmostEqual(slip, 0.33, places=6)
        self.assertEqual(fee, 1.0)

    def test_exit_decisions(self):
        pos = {"entry_price_usd": 2.0, "opened_ts": 1000.0}
        self.assertEqual(research.shadow_exit_decision(pos, 4.1, 2000.0),
                         (True, "take_profit"))
        self.assertEqual(research.shadow_exit_decision(pos, 1.3, 2000.0),
                         (True, "stop_loss"))
        self.assertEqual(research.shadow_exit_decision(
            pos, 2.1, 1000.0 + research.MAX_HOLD_SECONDS), (True, "max_hold"))
        self.assertEqual(research.shadow_exit_decision(pos, 2.1, 2000.0),
                         (False, ""))

    def test_exit_proceeds(self):
        pos = {"tokens": 5.0}
        proceeds, slip = research.shadow_exit_proceeds(pos, 4.0, 50_000.0)
        self.assertAlmostEqual(slip, 0.42, places=6)
        self.assertAlmostEqual(proceeds, 20.0 * (1 - 0.0042) * 0.99, places=6)


class TestShadowExclusions(unittest.TestCase):
    """Shadow rows must never pollute governed stats (season parity)."""

    def test_summarize_excludes_shadow(self):
        entries = [
            {"event": "POSITION_CLOSED", "shadow_sleeve": "bonding_curve",
             "data": {"pnl_usd": 10.0}},
            {"event": "POSITION_CLOSED", "data": {"pnl_usd": 5.0}},
        ]
        s = summarize_journal(entries)
        self.assertEqual(s["closed_trades"], 1)

    def test_merge_excludes_shadow_meme_exits(self):
        entries = [
            {"event": "MOONBAG_EXITED", "timestamp": "t1",
             "shadow_sleeve": "bonding_curve", "data": {"net_profit_usd": 7.0}},
            {"event": "MOONBAG_EXITED", "timestamp": "t2",
             "data": {"net_profit_usd": 3.0}},
        ]
        merged = merge_journal_summary({}, entries)
        self.assertEqual(merged["meme_closed_trades"], 1)
        self.assertEqual(merged["meme_pnl_usd"], 3.0)

    def test_reflection_excludes_shadow(self):
        pair = [
            {"timestamp": "2026-12-30T10:00:00+00:00", "event": "POSITION_OPENED",
             "data": {"symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
                      "current_stop": 98.0, "size_usd": 50.0, "risk_usd": 1.0}},
            {"timestamp": "2026-12-30T12:00:00+00:00", "event": "POSITION_CLOSED",
             "data": {"symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
                      "exit_price": 103.0, "pnl_usd": 1.5, "pnl_r": 1.5,
                      "exit_reason": "trailing_stop"}},
        ]
        self.assertEqual(len(build_postmortems(pair)), 1)
        stamped = [dict(e, shadow_sleeve="bonding_curve") for e in pair]
        self.assertEqual(build_postmortems(stamped), [])

    def test_gate_excludes_shadow_exits(self):
        t0 = "2026-12-30T10:00:00+00:00"
        open_row = {"timestamp": t0, "event": "MOONBAG_SNIPE_OPENED",
                    "data": {"approval_source": "USER_APPROVAL_TOKEN"}}
        plain_exit = {"timestamp": "2026-12-30T11:00:00+00:00",
                      "event": "MOONBAG_EXITED", "data": {"net_profit_usd": 5.0}}
        shadow_exit = dict(plain_exit, shadow_sleeve="bonding_curve")
        plain = build_meme_gate_report([open_row, plain_exit])
        self.assertEqual(plain["counters"]["closed_trades"], 1)
        shadowed = build_meme_gate_report([open_row, shadow_exit])
        self.assertEqual(shadowed["counters"]["closed_trades"], 0)


def _gem(**over):
    base = dict(
        address="MintBC11111111111111111111111111111111", symbol="BC",
        name="BondCurve", chain="solana", dex_id="pumpfun",
        price_usd=0.5, fdv_usd=200_000.0, liquidity_usd=30_000.0,
        pair_age_seconds=600.0, buys_5m=30, sells_5m=10,
        volume_5m_usd=3_000.0, price_change_1h_pct=5.0,
        risk_score=10, is_honeypot=False,
    )
    base.update(over)
    return SimpleNamespace(**base)


class TestWorkerResearchPass(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.state_dir = root / "state"
        self.out_dir = root / "out"
        self.state_dir.mkdir()
        self.out_dir.mkdir()
        self.journal_path = self.out_dir / "journal.jsonl"
        for p in [
            mock.patch.object(settings, "state_dir", self.state_dir),
            mock.patch.object(settings, "output_dir", self.out_dir),
            mock.patch.object(worker, "_research_last_run_at", 0.0),
        ]:
            p.start()
            self.addCleanup(p.stop)

    def _journal_rows(self):
        if not self.journal_path.exists():
            return []
        return [json.loads(x) for x in
                self.journal_path.read_text(encoding="utf-8").splitlines() if x.strip()]

    def test_entry_then_take_profit_exit(self):
        research.transition_hypothesis("bonding-curve-solana", "start_shadow")
        worker._run_research_pass([_gem()], 1000.0)
        rows = self._journal_rows()
        entered = [r for r in rows if r["event"] == "SHADOW_ENTERED"]
        self.assertEqual(len(entered), 1)
        self.assertEqual(entered[0]["shadow_sleeve"], "bonding_curve")
        self.assertEqual(entered[0]["data"]["shadow_sleeve"], "bonding_curve")
        st = research.get_research_state()
        pos = st["sleeves"]["bonding_curve"]["positions"][
            "MintBC11111111111111111111111111111111"]
        # Throttle: immediate rerun does nothing new.
        worker._run_research_pass([_gem()], 1030.0)
        self.assertEqual(len([r for r in self._journal_rows()
                              if r["event"] == "SHADOW_ENTERED"]), 1)
        # Exit at 2.2x effective entry on the next eligible pass.
        exit_report = SimpleNamespace(
            price_usd=pos["entry_price_usd"] * 2.2, liquidity_usd=30_000.0)
        with mock.patch.object(worker, "scan_onchain_token",
                               return_value=exit_report):
            worker._run_research_pass([], 2000.0)
        rows = self._journal_rows()
        exited = [r for r in rows if r["event"] == "SHADOW_EXITED"]
        self.assertEqual(len(exited), 1)
        self.assertEqual(exited[0]["data"]["exit_reason"], "take_profit")
        st = research.get_research_state()
        self.assertEqual(st["sleeves"]["bonding_curve"]["positions"], {})

    def test_negative_expectancy_auto_kills_sleeve(self):
        research.transition_hypothesis("bonding-curve-solana", "start_shadow")
        killed_rows = [
            {"timestamp": "2026-12-30T10:00:00+00:00", "event": "SHADOW_EXITED",
             "shadow_sleeve": "bonding_curve",
             "data": {"shadow_sleeve": "bonding_curve", "net_profit_usd": -1.0}}
            for _ in range(20)
        ]
        self.journal_path.write_text(
            "".join(json.dumps(r) + "\n" for r in killed_rows), encoding="utf-8")
        worker._run_research_pass([], 5000.0)
        rows = self._journal_rows()
        kills = [r for r in rows if r["event"] == "RESEARCH_SLEEVE_KILLED"]
        self.assertEqual(len(kills), 1)
        self.assertEqual(kills[0]["data"]["reason"], "negative_expectancy")
        st = research.get_research_state()
        self.assertEqual(st["sleeves"]["bonding_curve"]["status"], "killed")
        self.assertEqual(st["hypotheses"]["bonding-curve-solana"]["status"], "killed")

    def test_honeypot_gem_never_enters_shadow(self):
        research.transition_hypothesis("bonding-curve-solana", "start_shadow")
        worker._run_research_pass([_gem(is_honeypot=True)], 1000.0)
        self.assertEqual([r for r in self._journal_rows()
                          if r["event"] == "SHADOW_ENTERED"], [])


class TestResearchAPI(unittest.TestCase):
    def setUp(self):
        from s3ntinel import api
        self.api = api
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.state_file = root / "engine_state.json"
        self.research_file = root / "research_state.json"
        self.journal_path = root / "journal.jsonl"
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
            mock.patch("s3ntinel.execution.research._state_path",
                       return_value=self.research_file),
            mock.patch.object(settings, "output_dir", root),
        ]
        for p in self._patches:
            p.start()
        self.addCleanup(self._restore)
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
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

    def _request(self, method, path, body=None):
        data = json.dumps(body if body is not None else {}).encode() \
            if method == "POST" else None
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", method=method, data=data,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_status_lists_seeded_ledger(self):
        code, body = self._request("GET", "/api/research/status")
        self.assertEqual(code, 200)
        self.assertTrue(body["available"])
        ids = {h["id"] for h in body["research"]["hypotheses"]}
        self.assertIn("bonding-curve-solana", ids)
        self.assertEqual(body["research"]["available_detectors"],
                         ["bonding_curve", "copy_trade", "migration"])

    def test_transition_flow_and_guards(self):
        code, body = self._request(
            "POST", "/api/research/hypothesis/transition",
            {"id": "bonding-curve-solana", "action": "start_shadow"})
        self.assertEqual(code, 200)
        self.assertEqual(body["hypothesis"]["status"], "shadow_active")
        # assessed-not-ported detector refuses with the machine reason
        code, body = self._request(
            "POST", "/api/research/hypothesis/transition",
            {"id": "momentum-trending", "action": "start_shadow"})
        self.assertEqual(code, 409)
        self.assertEqual(body["error"], "detector_not_available")
        # invalid transition refuses
        code, body = self._request(
            "POST", "/api/research/hypothesis/transition",
            {"id": "copy-trade-smart-money", "action": "adopt"})
        self.assertEqual(code, 409)
        self.assertTrue(body["error"].startswith("invalid_transition:"))

    def test_create_then_busy_guard(self):
        code, body = self._request(
            "POST", "/api/research/hypothesis",
            {"statement": "BC variant", "detector": "bonding_curve"})
        self.assertEqual(code, 200)
        new_id = body["hypothesis"]["id"]
        self._request("POST", "/api/research/hypothesis/transition",
                      {"id": "bonding-curve-solana", "action": "start_shadow"})
        code, body = self._request(
            "POST", "/api/research/hypothesis/transition",
            {"id": new_id, "action": "start_shadow"})
        self.assertEqual(code, 409)
        self.assertEqual(body["error"], "detector_sleeve_busy")

    def test_adopt_is_no_self_apply(self):
        profile_before = copy.deepcopy(settings.get_risk_profile())
        engine_before = self.state_file.read_bytes()
        self._request("POST", "/api/research/hypothesis/transition",
                      {"id": "bonding-curve-solana", "action": "start_shadow"})
        code, body = self._request(
            "POST", "/api/research/hypothesis/transition",
            {"id": "bonding-curve-solana", "action": "adopt"})
        self.assertEqual(code, 200)
        self.assertEqual(body["hypothesis"]["status"], "adopted")
        # Governed lanes untouched: risk profile and engine state
        # byte-identical; journal carries only research rows.
        self.assertEqual(settings.get_risk_profile(), profile_before)
        self.assertEqual(self.state_file.read_bytes(), engine_before)
        rows = [json.loads(x) for x in
                self.journal_path.read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertTrue(rows)
        self.assertTrue(all(r["event"] == "RESEARCH_HYPOTHESIS_TRANSITIONED"
                            for r in rows))


class TestStateNormalization(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "research_state.json"

    def test_corrupt_shapes_repair_instead_of_wedging(self):
        self.path.write_text(json.dumps({
            "hypotheses": {
                "bonding-curve-solana": {"id": "bonding-curve-solana",
                                         "statement": "x", "detector": "bonding_curve",
                                         "status": "banana", "transitions": "nope"},
                "junk": "not-a-dict",
            },
            "sleeves": {
                "bonding_curve": {"status": "weird", "budget_usd": "abc",
                                  "trade_usd": -5, "positions": [1, 2, 3],
                                  "stats_prior": {"closed": "x"}},
                "broken": 42,
            },
        }), encoding="utf-8")
        st = research.get_research_state(self.path)
        hyp = st["hypotheses"]["bonding-curve-solana"]
        self.assertEqual(hyp["status"], "proposed")  # recoverable, not stuck
        self.assertEqual(hyp["transitions"], [])
        self.assertNotIn("junk", st["hypotheses"])
        sleeve = st["sleeves"]["bonding_curve"]
        self.assertEqual(sleeve["status"], "active")
        self.assertEqual(sleeve["budget_usd"], 1000.0)
        self.assertEqual(sleeve["trade_usd"], 10.0)
        self.assertEqual(sleeve["positions"], {})
        self.assertEqual(sleeve["stats_prior"]["closed"], 0)
        self.assertNotIn("broken", st["sleeves"])

    def test_unpersisted_seeds_have_no_fabricated_timestamps(self):
        st = research.get_research_state(self.path)
        self.assertIsNone(st["hypotheses"]["bonding-curve-solana"]["created_at"])


class TestPriorAccounting(unittest.TestCase):
    def test_tail_merges_with_checkpoint(self):
        prior = {"closed": 2, "total_pnl_usd": 10.0, "peak_equity_usd": 1010.0}
        entries = [_exit(1.0), _exit(2.0), _exit(3.0), _exit(-8.0)]
        s = research.sleeve_stats(entries, "bonding_curve", prior=prior)
        self.assertEqual(s["closed_trades"], 4)
        self.assertAlmostEqual(s["total_pnl_usd"], 5.0)
        self.assertAlmostEqual(s["equity_usd"], 1005.0)
        self.assertAlmostEqual(s["peak_equity_usd"], 1013.0)
        self.assertAlmostEqual(s["expectancy_usd"], 1.25)

    def test_kill_survives_journal_truncation(self):
        # Window scrolled: only 2 recent rows visible, checkpoint
        # remembers 50 closed trades at expectancy -2.00.
        prior = {"closed": 50, "total_pnl_usd": -100.0, "peak_equity_usd": 1050.0}
        entries = [_exit(5.0), _exit(5.0)]
        s = research.sleeve_stats(entries, "bonding_curve", prior=prior)
        self.assertEqual(s["closed_trades"], 50)
        self.assertAlmostEqual(s["total_pnl_usd"], -100.0)
        self.assertEqual(research.evaluate_sleeve_health(s), "negative_expectancy")


class TestApplyPoints(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "research_state.json"
        research.transition_hypothesis("bonding-curve-solana", "start_shadow",
                                       state_path=self.path)

    def _pos(self, addr):
        return {"address": addr, "symbol": "BC", "tokens": 5.0,
                "entry_price_usd": 2.0, "size_usd": 10.0, "opened_ts": 1000.0}

    def test_exit_apply_is_idempotent_and_checkpoints(self):
        p = self.path
        self.assertTrue(research.try_apply_shadow_entry(
            "bonding_curve", "MintA", self._pos("MintA"), state_path=p))
        applied = research.apply_shadow_exits(
            [("bonding_curve", "MintA", -3.0)], state_path=p)
        self.assertEqual(applied, [("bonding_curve", "MintA")])
        again = research.apply_shadow_exits(
            [("bonding_curve", "MintA", -3.0)], state_path=p)
        self.assertEqual(again, [])  # never double-counted
        st = research.get_research_state(p)
        prior = st["sleeves"]["bonding_curve"]["stats_prior"]
        self.assertEqual(prior["closed"], 1)
        self.assertAlmostEqual(prior["total_pnl_usd"], -3.0)
        self.assertEqual(st["sleeves"]["bonding_curve"]["positions"], {})

    def test_entry_apply_rechecks_pause_and_cap(self):
        p = self.path
        self.assertTrue(research.try_apply_shadow_entry(
            "bonding_curve", "MintA", self._pos("MintA"), state_path=p))
        self.assertFalse(research.try_apply_shadow_entry(
            "bonding_curve", "MintA", self._pos("MintA"), state_path=p))  # dup
        research.transition_hypothesis("bonding-curve-solana", "pause",
                                       state_path=p)
        self.assertFalse(research.try_apply_shadow_entry(
            "bonding_curve", "MintB", self._pos("MintB"), state_path=p))  # paused

    def test_owner_transition_survives_worker_apply(self):
        # Interleaving: worker loaded a snapshot, owner paused the
        # sleeve, then the worker applies its exit. The pause must
        # survive (reload-fresh apply), and the exit still lands.
        p = self.path
        research.try_apply_shadow_entry("bonding_curve", "MintA",
                                        self._pos("MintA"), state_path=p)
        research.transition_hypothesis("bonding-curve-solana", "pause",
                                       state_path=p)
        applied = research.apply_shadow_exits(
            [("bonding_curve", "MintA", 4.0)], state_path=p)
        self.assertEqual(len(applied), 1)
        st = research.get_research_state(p)
        self.assertEqual(st["hypotheses"]["bonding-curve-solana"]["status"], "paused")
        self.assertEqual(st["sleeves"]["bonding_curve"]["positions"], {})


class TestWorkerJournalFailureOrdering(unittest.TestCase):
    """State-first: a journal write failure mid-pass must not leave
    the position open to be exited (and counted) twice."""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.state_dir = root / "state"
        self.out_dir = root / "out"
        self.state_dir.mkdir()
        self.out_dir.mkdir()
        for p in [
            mock.patch.object(settings, "state_dir", self.state_dir),
            mock.patch.object(settings, "output_dir", self.out_dir),
            mock.patch.object(worker, "_research_last_run_at", 0.0),
        ]:
            p.start()
            self.addCleanup(p.stop)

    def test_exit_applies_despite_journal_failure(self):
        research.transition_hypothesis("bonding-curve-solana", "start_shadow")
        worker._run_research_pass([_gem()], 1000.0)
        st = research.get_research_state()
        pos = st["sleeves"]["bonding_curve"]["positions"][
            "MintBC11111111111111111111111111111111"]
        exit_report = SimpleNamespace(
            price_usd=pos["entry_price_usd"] * 2.2, liquidity_usd=30_000.0)
        with mock.patch.object(worker, "scan_onchain_token",
                               return_value=exit_report), \
                mock.patch.object(ExecutionJournal, "log",
                                  side_effect=RuntimeError("disk on fire")):
            worker._run_research_pass([], 2000.0)
        # State applied BEFORE the journal write that failed:
        st = research.get_research_state()
        self.assertEqual(st["sleeves"]["bonding_curve"]["positions"], {})
        self.assertEqual(st["sleeves"]["bonding_curve"]["stats_prior"]["closed"], 1)
        # Next pass: nothing left to exit, no duplicate accounting.
        with mock.patch.object(worker, "scan_onchain_token",
                               return_value=exit_report):
            worker._run_research_pass([], 3000.0)
        st = research.get_research_state()
        self.assertEqual(st["sleeves"]["bonding_curve"]["stats_prior"]["closed"], 1)


if __name__ == "__main__":
    unittest.main()
