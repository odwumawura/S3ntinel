"""Evidence review (shadow evidence vs promotion gates) tests.

Deterministic roll-up over journal rows: empty journal claims
nothing, sleeve verdicts reuse the research kill/graduate rules,
time-stop/dev-sell pairings match on address + timestamp, corrupt
rows are skipped, and the endpoint is fail-soft read-only.
"""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from s3ntinel import api
from s3ntinel.execution.evidence_review import build_evidence_review


def _row(event, data=None, ts="2026-12-31T00:00:00+00:00"):
    return {"event": event, "timestamp": ts, "data": data or {}}


def _shadow_exits(detector, n, pnl):
    return [_row("SHADOW_EXITED", {"shadow_sleeve": detector,
                                  "net_profit_usd": pnl})
            for _ in range(n)]


def _review(entries, **kw):
    return build_evidence_review(entries, generated_at="2026-12-31T00:00:00+00:00", **kw)


class TestEmptyAndCorrupt(unittest.TestCase):
    def test_empty_journal_claims_nothing(self):
        review = _review([])
        self.assertEqual(review["decision_ready"], [])
        self.assertEqual(review["kill_candidates"], [])
        for name in ("meme_gate", "time_stop_shadow", "dev_sell_advisory",
                     "futures_paper", "wash_suspect"):
            sec = review["sections"][name]
            self.assertEqual(sec["verdict"], "INSUFFICIENT_EVIDENCE", name)
            self.assertEqual(sec["samples"], 0, name)
        self.assertFalse(review["sections"]["wash_suspect"]["metrics"]["journaled"])

    def test_wash_section_aggregates_journaled_incidence(self):
        entries = [
            _row("WASH_SUSPECT", {"address": "A1", "wash_suspect": True},
                 ts="2026-12-30T00:00:00+00:00"),
            _row("WASH_SUSPECT", {"address": "A1", "wash_suspect": True},
                 ts="2026-12-31T00:00:00+00:00"),
            _row("WASH_SUSPECT", {"address": "B2", "wash_suspect": True},
                 ts="2026-12-31T12:00:00+00:00"),
            _row("SOME_EVENT", {"address": "C3", "wash_suspect": False}),
        ]
        sec = _review(entries)["sections"]["wash_suspect"]
        self.assertTrue(sec["metrics"]["journaled"])
        self.assertEqual(sec["metrics"]["flagged_audits"], 3)
        self.assertEqual(sec["metrics"]["distinct_tokens"], 2)
        self.assertEqual(sec["samples"], 2)
        self.assertEqual(sec["metrics"]["first_at"], "2026-12-30T00:00:00+00:00")
        self.assertEqual(sec["metrics"]["last_at"], "2026-12-31T12:00:00+00:00")
        # Incidence only: thresholds stay unscored regardless of count.
        self.assertEqual(sec["verdict"], "INSUFFICIENT_EVIDENCE")

    def test_corrupt_rows_skipped_without_raising(self):
        entries = [None, "junk", 42, {"event": "SHADOW_EXITED"},
                   _row("SHADOW_EXITED", {"shadow_sleeve": "copy_trade",
                                          "net_profit_usd": float("nan")}),
                   _row("MOONBAG_TIME_STOP_SHADOW",
                        {"address": "A", "hypothetical_net_profit_usd": "bad"})]
        review = _review(entries)  # must not raise
        sleeve = review["sections"]["research_sleeve:copy_trade"]
        self.assertEqual(sleeve["samples"], 0)


class TestSleeveVerdicts(unittest.TestCase):
    def test_negative_expectancy_is_kill_candidate(self):
        review = _review(_shadow_exits("copy_trade", 20, -1.0))
        sec = review["sections"]["research_sleeve:copy_trade"]
        self.assertEqual(sec["verdict"], "KILL_CANDIDATE")
        self.assertEqual(sec["metrics"]["kill_reason"], "negative_expectancy")
        self.assertIn("research_sleeve:copy_trade", review["kill_candidates"])

    def test_graduate_rules_make_decision_ready(self):
        review = _review(_shadow_exits("migration", 50, 1.0))
        sec = review["sections"]["research_sleeve:migration"]
        self.assertEqual(sec["verdict"], "DECISION_READY")
        self.assertIn("research_sleeve:migration", review["decision_ready"])

    def test_below_kill_samples_is_insufficient_not_kill(self):
        review = _review(_shadow_exits("bonding_curve", 5, -10.0))
        sec = review["sections"]["research_sleeve:bonding_curve"]
        self.assertEqual(sec["verdict"], "INSUFFICIENT_EVIDENCE")

    def test_state_prior_counts_when_window_scrolled(self):
        state = {"sleeves": {"copy_trade": {
            "status": "shadow_active",
            "stats_prior": {"closed": 30, "total_pnl_usd": -150.0,
                            "peak_equity_usd": 1000.0}}}}
        review = _review([], research_state=state)
        sec = review["sections"]["research_sleeve:copy_trade"]
        self.assertEqual(sec["samples"], 30)
        self.assertEqual(sec["verdict"], "KILL_CANDIDATE")


class TestTimeStopPairing(unittest.TestCase):
    def _paired(self, n, hyp, eventual):
        entries = []
        for i in range(n):
            addr = f"Addr{i}"
            entries.append(_row("MOONBAG_TIME_STOP_SHADOW",
                                {"address": addr, "hypothetical_net_profit_usd": hyp},
                                ts="2026-12-31T00:00:00+00:00"))
            entries.append(_row("MOONBAG_EXITED",
                                {"address": addr, "net_profit_usd": eventual},
                                ts="2026-12-31T01:00:00+00:00"))
        return entries

    def test_shadow_beats_reality_is_decision_ready(self):
        sec = _review(self._paired(20, hyp=10.0, eventual=-5.0))["sections"]["time_stop_shadow"]
        self.assertEqual(sec["verdict"], "DECISION_READY")
        self.assertEqual(sec["samples"], 20)
        self.assertEqual(sec["metrics"]["mean_hypothetical_minus_eventual_usd"], 15.0)

    def test_shadow_hurts_is_hold_and_unpaired_not_counted(self):
        entries = self._paired(20, hyp=-20.0, eventual=30.0)
        entries.append(_row("MOONBAG_TIME_STOP_SHADOW",
                            {"address": "Lonely", "hypothetical_net_profit_usd": 5.0}))
        sec = _review(entries)["sections"]["time_stop_shadow"]
        self.assertEqual(sec["verdict"], "HOLD")
        self.assertEqual(sec["samples"], 20)
        self.assertEqual(sec["metrics"]["shadow_fired"], 21)
        self.assertEqual(
            sec["metrics"]["mean_hypothetical_minus_eventual_usd"], -50.0)

    def test_exit_before_shadow_does_not_pair(self):
        entries = [
            _row("MOONBAG_EXITED", {"address": "A", "net_profit_usd": -1.0},
                 ts="2026-12-30T00:00:00+00:00"),
            _row("MOONBAG_TIME_STOP_SHADOW",
                 {"address": "A", "hypothetical_net_profit_usd": 3.0},
                 ts="2026-12-31T00:00:00+00:00"),
        ]
        sec = _review(entries)["sections"]["time_stop_shadow"]
        self.assertEqual(sec["samples"], 0)


class TestDevSellAndFutures(unittest.TestCase):
    def test_advisory_observation_gate(self):
        entries = [_row("DEV_SELL_ADVISORY", {"address": f"A{i}"}) for i in range(20)]
        entries.append(_row("MOONBAG_EXITED",
                            {"address": "A0", "net_profit_usd": -3.0},
                            ts="2026-12-31T02:00:00+00:00"))
        sec = _review(entries)["sections"]["dev_sell_advisory"]
        self.assertEqual(sec["verdict"], "DECISION_READY")
        self.assertEqual(sec["samples"], 20)
        self.assertEqual(sec["metrics"]["paired_governed_exits"], 1)
        self.assertEqual(sec["metrics"]["paired_exit_net_sum_usd"], -3.0)

    def test_futures_expectancy_verdicts(self):
        def fut(n, net):
            return [_row("FUTURES_CLOSED",
                         {"net_pnl_usd": net, "price_pnl_usd": net,
                          "fees_usd": 0.5, "funding_usd": 0.1,
                          "instrument": "BTC"},
                         ) | {"futures_paper": True} for _ in range(n)]
        sec = _review(fut(20, 2.0))["sections"]["futures_paper"]
        self.assertEqual(sec["verdict"], "DECISION_READY")
        self.assertEqual(sec["metrics"]["expectancy_usd"], 2.0)
        sec = _review(fut(20, -1.0))["sections"]["futures_paper"]
        self.assertEqual(sec["verdict"], "HOLD")
        sec = _review(fut(3, 5.0))["sections"]["futures_paper"]
        self.assertEqual(sec["verdict"], "INSUFFICIENT_EVIDENCE")


class TestMemeGateSection(unittest.TestCase):
    def test_criteria_met_is_decision_ready(self):
        gate = {"phase": "CRITERIA_MET", "gate_days_elapsed": 20.0,
                "counters": {"closes_with_pnl": 60},
                "expectancy": {"expectancy_usd": 1.5, "total_pnl_usd": 90.0},
                "criteria": {"all_met": True, "gate_days_ok": True},
                "blockers": []}
        sec = _review([], gate_report=gate)["sections"]["meme_gate"]
        self.assertEqual(sec["verdict"], "DECISION_READY")
        self.assertEqual(sec["samples"], 60)

    def test_missing_gate_report_is_honest_zero(self):
        sec = _review([])["sections"]["meme_gate"]
        self.assertEqual(sec["samples"], 0)
        self.assertEqual(sec["verdict"], "INSUFFICIENT_EVIDENCE")


class TestHardening(unittest.TestCase):
    """Reproduce-first audit of the evidence-review diff."""

    def test_corrupt_gate_report_shapes_do_not_crash(self):
        for gate in ({"counters": [1, 2], "criteria": {}, "expectancy": {}},
                     {"counters": {}, "criteria": "x", "expectancy": "x"},
                     {"counters": None, "criteria": None, "expectancy": None}):
            review = _review([], gate_report=gate)
            sec = review["sections"]["meme_gate"]
            self.assertEqual(sec["verdict"], "INSUFFICIENT_EVIDENCE")
            self.assertEqual(sec["samples"], 0)

    def test_owner_killed_sleeve_never_decision_ready(self):
        entries = _shadow_exits("copy_trade", 50, 1.0)
        state = {"sleeves": {"copy_trade": {"status": "killed",
                                            "stats_prior": None}}}
        sec = _review(entries, research_state=state)["sections"]["research_sleeve:copy_trade"]
        self.assertEqual(sec["verdict"], "KILL_CANDIDATE")

    def test_tuple_entries_accepted(self):
        entries = tuple(_shadow_exits("copy_trade", 3, 1.0))
        review = _review(entries)
        self.assertEqual(review["journal_rows_scanned"], 3)
        self.assertEqual(
            review["sections"]["research_sleeve:copy_trade"]["samples"], 3)

    def test_duplicate_shadow_rows_counted_once(self):
        shadow = _row("MOONBAG_TIME_STOP_SHADOW",
                      {"address": "A", "hypothetical_net_profit_usd": 10.0})
        entries = [shadow, dict(shadow),
                   _row("MOONBAG_EXITED", {"address": "A", "net_profit_usd": -5.0},
                        ts="2026-12-31T01:00:00+00:00")]
        sec = _review(entries)["sections"]["time_stop_shadow"]
        self.assertEqual(sec["metrics"]["shadow_fired"], 1)
        self.assertEqual(sec["metrics"]["duplicate_shadow_rows_skipped"], 1)
        self.assertEqual(sec["samples"], 1)


class TestEndpoint(unittest.TestCase):
    def test_endpoint_failsoft_envelope(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/evidence-review", timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        finally:
            server.shutdown()
            server.server_close()
        self.assertTrue(body["available"])
        self.assertIn("meme_gate", body["review"]["sections"])
        self.assertIn("note", body["review"])


if __name__ == "__main__":
    unittest.main()
