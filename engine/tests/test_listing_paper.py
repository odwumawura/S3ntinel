"""M6.2 listing paper tests: haircut math, exits, cycle integration, judge report.

All prices/feeds are injected fakes — no live network (GitHub-hosted
feed probe + reachable-host watcher cycles are the live evidence).
"""
import tempfile
import types
import unittest
from pathlib import Path

from s3ntinel.modes.listing.announcements import Announcement, parse_listed_symbols
from s3ntinel.modes.listing.paper import (
    PaperTracker,
    exit_proceeds,
    parse_max_hold_days,
    parse_positive_pct,
    parse_stake,
    tokens_for_stake,
)
from s3ntinel.modes.listing.report import build_listing_report
from s3ntinel.modes.listing.watcher import CandidateLog, run_cycle

BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
RULES = {"stake_usd": 10.0, "slippage_pct": 2.5, "fee_pct": 1.0,
         "tp_pct": 50.0, "sl_pct": 30.0, "max_hold_days": 7,
         "ruleset_version": "test-v1"}


class _FakeJournal:
    def __init__(self):
        self.events = []

    def log(self, event_type, data):
        self.events.append((event_type, data))


def _cand(cid="binance:abc123"):
    return {"candidate_id": cid, "venue": "binance", "mint": BONK_MINT,
            "pair_address": "pair-bonk", "symbol": "BONK"}


class TestRules(unittest.TestCase):
    def test_parsers_fail_safe(self):
        self.assertEqual(parse_stake("garbage"), 10.0)
        self.assertEqual(parse_stake("-3"), 10.0)
        self.assertEqual(parse_positive_pct("-30", 30.0), 30.0)
        self.assertEqual(parse_positive_pct("0", 50.0), 50.0)
        self.assertEqual(parse_max_hold_days("nope"), 7)


class TestHaircutMath(unittest.TestCase):
    def test_entry_and_exit_match_executor_formulas(self):
        tokens = tokens_for_stake(10.0, 2.0, 2.5, 1.0)
        self.assertAlmostEqual(tokens, 10.0 * 0.99 / (2.0 * 1.025))
        proceeds = exit_proceeds(tokens, 2.0, 2.5, 1.0)
        self.assertAlmostEqual(proceeds, tokens * 2.0 * 0.975 * 0.99)
        self.assertLess(proceeds, 10.0)  # flat price loses the cost drag


class TestTracker(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "paper.json"
        self.journal = _FakeJournal()
        self.tracker = PaperTracker(self.path, journal_obj=self.journal, rules=dict(RULES))

    def tearDown(self):
        self.dir.cleanup()

    def test_open_once_per_candidate(self):
        pos = self.tracker.open_position(_cand(), 2.0, now=1000.0)
        self.assertIsNotNone(pos)
        self.assertIsNone(self.tracker.open_position(_cand(), 2.0, now=1001.0))
        self.assertIn("LISTING_PAPER_ENTERED", [e for e, _ in self.journal.events])

    def test_tp_sl_time_and_listing_window_exits(self):
        cases = [
            ("tp", 3.3, 1001.0, "TP"),
            ("sl", 1.0, 1001.0, "SL"),
            ("time", 2.0, 1000.0 + 8 * 86400, "TIME"),
        ]
        for name, price, when, reason in cases:
            with self.subTest(case=name):
                tracker = PaperTracker(Path(self.dir.name) / f"{name}.json",
                                       journal_obj=_FakeJournal(), rules=dict(RULES))
                tracker.open_position(_cand(f"c-{name}"), 2.0, now=1000.0)
                closed = tracker.evaluate_exits(lambda p, price=price: price, now=when)
                self.assertEqual(len(closed), 1)
                self.assertEqual(closed[0].exit_reason, reason)
                self.assertIsNotNone(closed[0].pnl_usd)

        tracker = PaperTracker(Path(self.dir.name) / "win.json",
                               journal_obj=_FakeJournal(), rules=dict(RULES))
        tracker.open_position(_cand("c-win"), 2.0, now=1000.0)
        tracker.mark_listing_detected("c-win", 1100.0)
        closed = tracker.evaluate_exits(lambda p: 2.05, now=1100.0 + 25 * 3600)
        self.assertEqual(closed[0].exit_reason, "LISTING_WINDOW")

    def test_no_price_no_exit_and_persistence(self):
        self.tracker.open_position(_cand(), 2.0, now=1000.0)
        self.assertEqual(self.tracker.evaluate_exits(lambda p: None, now=2000.0), [])
        self.assertEqual(len(self.tracker.open_positions()), 1)
        reloaded = PaperTracker(self.path, journal_obj=_FakeJournal(), rules=dict(RULES))
        self.assertTrue(reloaded.has_position("binance:abc123"))


class TestOutcomeParsers(unittest.TestCase):
    def test_binance_okx_bitget_symbol_sets(self):
        b = parse_listed_symbols("binance", {"symbols": [
            {"symbol": "BONKUSDT"}, {"symbol": "1000PEPEUSDT"}]})
        self.assertIn("BONK", b)
        self.assertIn("1000PEPE", b)
        o = parse_listed_symbols("okx", {"data": [
            {"instId": "BONK-USDT"}, {"instId": "SOL-USDC"}]})
        self.assertEqual(o, {"BONK", "SOL"})
        g = parse_listed_symbols("bitget", {"data": [{"symbol": "WIFUSDT"}]})
        self.assertEqual(g, {"WIF"})


def _pair():
    return {"chainId": "solana", "priceUsd": "0.00002", "pairAddress": "pair-bonk",
            "baseToken": {"name": "Bonk", "symbol": "BONK", "address": BONK_MINT},
            "quoteToken": {"name": "SOL", "symbol": "SOL", "address": "So111"},
            "liquidity": {"usd": 800000}, "dexId": "raydium"}


def _report():
    return types.SimpleNamespace(authorities_verified=True, is_honeypot=False,
                                 risk_score=10, liquidity_usd=50000.0,
                                 red_flags=[], green_flags=[])


class TestCycleIntegration(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.log = CandidateLog(Path(self.dir.name) / "candidates.jsonl")
        self.journal = _FakeJournal()
        self.tracker = PaperTracker(Path(self.dir.name) / "paper.json",
                                    journal_obj=self.journal, rules=dict(RULES))
        self.cfg = {"enabled": True, "poll_interval_seconds": 30,
                    "min_liquidity_usd": 10_000.0, "venues": ["binance"],
                    "paper_enabled": True, "outcome_check_seconds": 3600}

    def tearDown(self):
        self.dir.cleanup()

    def _run(self, anns, price, **kw):
        return run_cycle(
            announce_fetch=lambda v: (anns, "https://example.test/x"),
            pair_fetch=lambda q: [_pair()], audit=lambda m: _report(),
            log=self.log, journal_obj=self.journal, config=self.cfg,
            tracker=self.tracker, price_fetch=lambda mint, pair=None: price,
            listed_fetch=lambda venue: set(), **kw)

    def test_entry_next_cycle_then_tp_exit(self):
        anns = [Announcement("binance", "abc123", "Binance Will List Bonk (BONK)")]
        s1 = self._run(anns, 0.00002)
        self.assertEqual(s1["audit_pass"], 1)
        self.assertEqual(s1["entered"], 0)  # next-tick semantics
        self.assertEqual(self.tracker.open_positions(), [])

        s2 = self._run([], 0.00002)
        self.assertEqual(s2["entered"], 1)
        self.assertIn("LISTING_PAPER_ENTERED", [e for e, _ in self.journal.events])

        s3 = self._run([], 0.000035)  # +75% raw spike
        self.assertEqual(s3["exits"], 1)
        closed = self.tracker.closed_positions()
        self.assertEqual(closed[0].exit_reason, "TP")
        events = [r["event"] for r in self.log.records()]
        self.assertIn("PAPER_ENTERED", events)
        self.assertIn("EXITED", events)

    def test_kill_switch_blocks_entry(self):
        anns = [Announcement("binance", "abc123", "Binance Will List Bonk (BONK)")]
        self._run(anns, 0.00002)
        s2 = self._run([], 0.00002, kill_switch_active=True)
        self.assertEqual(s2["entered"], 0)
        self.assertGreaterEqual(s2["entries_skipped_kill"], 1)
        self.assertEqual(self.tracker.open_positions(), [])


class TestReport(unittest.TestCase):
    def _positions(self, n, pnl):
        return [{"candidate_id": f"c{i}", "venue": "binance", "state": "closed",
                 "pnl_usd": pnl, "entry_ts": 1000.0 + i, "exit_ts": 2000.0 + i}
                for i in range(n)]

    def test_phases_and_binding_kill(self):
        empty = build_listing_report([], [], RULES)
        self.assertEqual(empty["phase"], "NOT_STARTED")
        self.assertTrue(empty["pilot_blocked"])

        collecting = build_listing_report([], self._positions(29, 5.0), RULES)
        self.assertEqual(collecting["phase"], "COLLECTING")

        passed = build_listing_report([], self._positions(30, 10.0), RULES)
        self.assertEqual(passed["phase"], "PASS")
        self.assertEqual(passed["expectancy_usd_per_trade"], 10.0)
        self.assertTrue(passed["judge"]["criteria_met"])
        self.assertTrue(passed["pilot_blocked"])  # still needs owner approval

        killed = build_listing_report([], self._positions(30, -1.0), RULES)
        self.assertEqual(killed["phase"], "KILLED")
        self.assertTrue(killed["judge"]["kill_criteria_triggered"])

    def test_hit_rate_from_outcome_records(self):
        records = [
            {"candidate_id": "binance:a", "event": "DETECTED", "ts": "2026-01-01T00:00:00Z"},
            {"candidate_id": "binance:a", "event": "LISTING_OUTCOME_DETECTED", "ts": "2026-01-05T00:00:00Z"},
            {"candidate_id": "binance:b", "event": "DETECTED", "ts": "2026-01-01T00:00:00Z"},
        ]
        positions = [{"candidate_id": "binance:a", "venue": "binance", "state": "open",
                      "entry_ts": 1767225600.0, "pnl_usd": None},
                     {"candidate_id": "binance:b", "venue": "binance", "state": "open",
                      "entry_ts": 1767225600.0, "pnl_usd": None}]
        report = build_listing_report(records, positions, RULES)
        self.assertEqual(report["listed_hit_rate"], 0.5)
        self.assertEqual(report["listed_hits_within_30d"], 1)


if __name__ == "__main__":
    unittest.main()
