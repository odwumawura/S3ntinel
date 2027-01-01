"""Eval harness / scorecards (S5 + §12 #9).

Deterministic per-role evidence gates over recorded journal rows:
fused-brain calibration floor, shadow cohort floor + veto signal,
digest journaling record, strategist adoptions, sidecar job
failure rate; plus the labelled replay set. Promotable is
ADVISORY (evidence floor met) -- nothing auto-promotes.
"""
import json
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from unittest import mock

import s3ntinel.api as api
from s3ntinel.brain.evalharness import build_eval_scorecard, build_replay_set

BASE = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)


def _ts(minutes):
    return (BASE + timedelta(minutes=minutes)).isoformat()


def _pair_entries(n, veto_n=0, veto_pnl=-2.0):
    """n APPROVE reviews (win +1) then veto_n shadow-VETO reviews,
    each followed by a close on its own symbol so FIFO pairing is
    unambiguous."""
    entries = []
    minute = 0
    for i in range(n):
        sym = f"SYM{i}"
        entries.append({"timestamp": _ts(minute), "event": "BRAIN_REVIEW",
                        "data": {"symbol": sym, "decision": "APPROVE",
                                 "confidence": 0.8, "provider": "fake"}})
        minute += 1
        entries.append({"timestamp": _ts(minute), "event": "REVIEWER_SHADOW",
                        "data": {"symbol": sym, "reviewer_decision": "APPROVE",
                                 "validator_ok": True,
                                 "strategy": "test"}})
        minute += 1
        entries.append({"timestamp": _ts(minute), "event": "POSITION_CLOSED",
                        "data": {"symbol": sym, "side": "LONG",
                                 "pnl_usd": 1.0, "pnl_r": 1.0,
                                 "exit_reason": "trailing_stop"}})
        minute += 1
    for i in range(veto_n):
        sym = f"VETO{i}"
        entries.append({"timestamp": _ts(minute), "event": "BRAIN_REVIEW",
                        "data": {"symbol": sym, "decision": "APPROVE",
                                 "confidence": 0.7, "provider": "fake"}})
        minute += 1
        entries.append({"timestamp": _ts(minute), "event": "REVIEWER_SHADOW",
                        "data": {"symbol": sym, "reviewer_decision": "VETO",
                                 "validator_ok": True,
                                 "strategy": "test"}})
        minute += 1
        entries.append({"timestamp": _ts(minute), "event": "POSITION_CLOSED",
                        "data": {"symbol": sym, "side": "LONG",
                                 "pnl_usd": veto_pnl, "pnl_r": veto_pnl,
                                 "exit_reason": "stop_loss"}})
        minute += 1
    return entries


def _digest_rows(n, withheld=0):
    rows = []
    for i in range(n):
        rows.append({"timestamp": _ts(10_000 + i), "event": "DAILY_DIGEST",
                     "data": {"date": f"2026-12-{i + 1:02d}",
                              "validator_ok": i >= withheld,
                              "available": i >= withheld}})
    return rows


class TestReplaySet(unittest.TestCase):
    def test_pairs_consume_once_and_label_outcomes(self):
        entries = _pair_entries(3, veto_n=1)
        cases = build_replay_set(entries)
        self.assertEqual(len(cases), 4)
        by_symbol = {c["symbol"]: c for c in cases}
        self.assertEqual(by_symbol["SYM0"]["outcome"], "win")
        self.assertEqual(by_symbol["SYM0"]["shadow_decision"], "APPROVE")
        self.assertEqual(by_symbol["VETO0"]["outcome"], "loss")
        self.assertEqual(by_symbol["VETO0"]["shadow_decision"], "VETO")
        self.assertTrue(by_symbol["SYM0"]["case_ref"].startswith("SYM0@"))

    def test_symbol_less_and_corrupt_never_pair(self):
        entries = [
            {"timestamp": _ts(0), "event": "BRAIN_REVIEW",
             "data": {"decision": "APPROVE", "confidence": 0.9}},
            {"timestamp": _ts(1), "event": "POSITION_CLOSED",
             "data": {"symbol": "ETHUSDT", "pnl_usd": 1.0}},
            {"timestamp": _ts(2), "event": "BRAIN_REVIEW",
             "data": {"symbol": "ETHUSDT", "decision": "APPROVE",
                      "confidence": 0.9}},
            {"timestamp": _ts(3), "event": "POSITION_CLOSED",
             "data": {"symbol": "ETHUSDT", "pnl_usd": "corrupt"}},
        ]
        self.assertEqual(build_replay_set(entries), [])


class TestScorecardGates(unittest.TestCase):
    def test_floors_met_marks_promotable(self):
        entries = _pair_entries(30, veto_n=10) + _digest_rows(7)
        card = build_eval_scorecard(
            entries,
            proposals=[{"status": "adopted"}, {"status": "rejected"}],
            tasks=[{"status": "done"}, {"status": "done"}])
        roles = card["roles"]
        self.assertTrue(roles["fused_brain"]["promotable"], roles["fused_brain"])
        self.assertEqual(roles["fused_brain"]["paired_outcomes"], 40)
        self.assertTrue(roles["shadow_reviewer"]["promotable"], roles["shadow_reviewer"])
        self.assertEqual(roles["shadow_reviewer"]["evaluation_signal"], "vetoes_help")
        self.assertTrue(roles["reflector_reporter"]["promotable"], roles["reflector_reporter"])
        self.assertTrue(roles["strategist"]["promotable"], roles["strategist"])
        self.assertEqual(roles["strategist"]["adoption_rate_pct"], 50.0)
        self.assertTrue(roles["sidecar_tasks"]["promotable"], roles["sidecar_tasks"])
        self.assertEqual(card["replay_set"]["cases"], 40)
        self.assertEqual(card["replay_set"]["wins"], 30)

    def test_thin_evidence_blocks_everywhere(self):
        entries = _pair_entries(2) + _digest_rows(2, withheld=1)
        card = build_eval_scorecard(entries, proposals=[], tasks=[])
        roles = card["roles"]
        self.assertFalse(roles["fused_brain"]["promotable"])
        self.assertTrue(any("floor" in b for b in roles["fused_brain"]["blockers"]))
        self.assertFalse(roles["shadow_reviewer"]["promotable"])
        self.assertFalse(roles["reflector_reporter"]["promotable"])
        self.assertTrue(any("validator" in b
                            for b in roles["reflector_reporter"]["blockers"]))
        self.assertFalse(roles["strategist"]["promotable"])
        self.assertFalse(roles["sidecar_tasks"]["promotable"])

    def test_vetoes_not_helping_blocks_shadow(self):
        # Vetoed cohort WON money -> signal no_signal, not promotable.
        entries = _pair_entries(10, veto_n=10, veto_pnl=5.0)
        card = build_eval_scorecard(entries)
        shadow = card["roles"]["shadow_reviewer"]
        self.assertEqual(shadow["evaluation_signal"], "no_signal")
        self.assertFalse(shadow["promotable"])

    def test_high_task_failure_rate_blocks(self):
        card = build_eval_scorecard(
            [], tasks=[{"status": "failed"}] * 3 + [{"status": "done"}])
        tasks = card["roles"]["sidecar_tasks"]
        self.assertEqual(tasks["failure_rate_pct"], 75.0)
        self.assertFalse(tasks["promotable"])

    def test_strategist_falls_back_to_journal_events(self):
        entries = [
            {"timestamp": _ts(0), "event": "STRATEGIST_PROPOSED", "data": {}},
            {"timestamp": _ts(1), "event": "STRATEGIST_ADOPTED", "data": {}},
        ]
        card = build_eval_scorecard(entries)
        strat = card["roles"]["strategist"]
        self.assertEqual(strat["proposed"], 1)
        self.assertEqual(strat["adopted"], 1)
        self.assertTrue(strat["promotable"])

    def test_corrupt_input_never_raises(self):
        for bad in (None, "x", [None, {"event": 1}, {"data": []}]):
            card = build_eval_scorecard(bad)
            self.assertIn("roles", card)
            self.assertEqual(card["replay_set"]["cases"], 0)


class _Server:
    def __enter__(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


class TestEvalEndpoint(unittest.TestCase):
    def test_eval_endpoint(self):
        entries = _pair_entries(30, veto_n=10) + _digest_rows(7)
        with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=(entries, 0)), \
             mock.patch("s3ntinel.brain.strategist.list_proposals",
                        return_value=[{"status": "adopted"}]), \
             mock.patch("s3ntinel.brain.tasks.list_jobs",
                        return_value=[{"status": "done"}]):
            with _Server() as srv:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{srv.port}/api/agentic/eval",
                        timeout=10) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(body["available"])
        self.assertTrue(body["eval"]["roles"]["fused_brain"]["promotable"])
        self.assertEqual(body["eval"]["replay_set"]["cases"], 40)


if __name__ == "__main__":
    unittest.main()
