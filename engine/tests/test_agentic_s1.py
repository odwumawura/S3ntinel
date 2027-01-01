"""Agentic S1 shadow Reviewer tests (vision §12 step 3).

The reviewer must: abstain silently on MockProvider, see only the
claim + evidence bundle (never the fused rationale/decision),
record verdicts without ever raising into the caller, flag
invalid citations/confidence, and — wired into the paper engine —
log REVIEWER_SHADOW while changing no behaviour (a shadow VETO
must not block the entry the fused brain + risk gate approved).
"""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from s3ntinel.brain.analyst import AnalystAgent
from s3ntinel.brain.provider import MockProvider
from s3ntinel.brain.reviewer import (
    build_evidence_bundle, evaluate_shadow_reviews, run_shadow_review,
    summarize_shadow_reviews,
)
from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.execution.paper import PaperEngine


class FakeProvider:
    """Records every call; returns a canned payload or raises."""
    name = "fake-real"

    def __init__(self, payload=None, exc=None):
        self.payload = payload or {
            "decision": "VETO", "confidence": 0.7,
            "rationale": "contradiction unresolved",
            "cited_evidence_ids": ["contradiction:0"],
        }
        self.exc = exc
        self.calls = []

    def complete_json(self, system, user):
        self.calls.append((system, user))
        if self.exc is not None:
            raise self.exc
        return self.payload


def _run(provider, **kw):
    args = dict(strategy="momentum_breakout", signal=1, regime="strong_uptrend",
                candle_stats={"close": 100.0, "rsi": 61.0, "zscore": 1.2,
                              "vol_spike": 1.8},
                contradictions=[{"pair": "funding vs trend",
                                 "conflict": "Funding extremes against the move"}],
                fused_decision="APPROVE", fused_confidence=0.66)
    args.update(kw)
    return run_shadow_review(provider, **args)


class TestBundle(unittest.TestCase):
    def test_stable_ids_and_contradiction_numbering(self):
        bundle = build_evidence_bundle(
            "trend_following", -1, "range",
            {"close": 50.0, "rsi": float("nan"), "zscore": 0.5},
            [{"conflict": "a"}, "plain string conflict"])
        self.assertEqual(bundle["evidence_ids"],
                         ["regime", "close", "zscore", "contradiction:0",
                          "contradiction:1"])
        self.assertEqual(bundle["claim"]["signal_side"], "SELL_SHORT")
        self.assertEqual(bundle["evidence"][3]["value"], "a")
        self.assertEqual(bundle["evidence"][4]["value"], "plain string conflict")


class TestShadowReview(unittest.TestCase):
    def test_veto_recorded_with_agreement_false(self):
        row = _run(FakeProvider())
        self.assertEqual(row["reviewer_decision"], "VETO")
        self.assertFalse(row["agreement"])
        self.assertTrue(row["validator_ok"])
        self.assertEqual(row["cited_evidence_ids"], ["contradiction:0"])
        self.assertEqual(row["fused_decision"], "APPROVE")

    def test_reviewer_never_sees_fused_reasoning(self):
        provider = FakeProvider()
        _run(provider)
        self.assertEqual(len(provider.calls), 1)
        _, user = provider.calls[0]
        payload = json.loads(user)
        self.assertEqual(set(payload), {"claim", "evidence"})
        self.assertNotIn("fused", user.lower())
        self.assertNotIn("rationale", user.lower())

    def test_mock_provider_abstains_without_calling(self):
        self.assertIsNone(_run(MockProvider()))
        duck = SimpleNamespace(name="mock", complete_json=lambda s, u: {"decision": "VETO"})
        self.assertIsNone(_run(duck))

    def test_provider_failure_records_unavailable_never_raises(self):
        row = _run(FakeProvider(exc=RuntimeError("boom")))
        self.assertEqual(row["reviewer_decision"], "UNAVAILABLE")
        self.assertEqual(row["error_type"], "RuntimeError")
        self.assertIsNone(row["agreement"])
        self.assertFalse(row["validator_ok"])

    def test_invalid_decision_and_citations_flagged(self):
        provider = FakeProvider(payload={
            "decision": "SHRUG", "confidence": 0.5, "rationale": "x",
            "cited_evidence_ids": ["contradiction:9", "regime"]})
        row = _run(provider)
        self.assertEqual(row["reviewer_decision"], "UNAVAILABLE")
        self.assertEqual(row["invalid_citations"], ["contradiction:9"])
        self.assertFalse(row["validator_ok"])

    def test_garbage_signal_never_raises(self):
        for bad in ("BUY", None, [1], {"x": 1}):
            row = _run(FakeProvider(), signal=bad)
            self.assertEqual(row["signal"], 0, bad)
            self.assertEqual(row["signal_side"], "FLAT", bad)

    def test_malformed_citation_shapes_fail_validation(self):
        for bad_cited in ("regime", 42, ["regime", 7], None):
            provider = FakeProvider(payload={
                "decision": "APPROVE", "confidence": 0.7, "rationale": "x",
                "cited_evidence_ids": bad_cited})
            row = _run(provider)
            self.assertFalse(row["validator_ok"], bad_cited)
            self.assertEqual(row["reviewer_decision"], "APPROVE", bad_cited)

    def test_contradiction_records_capped(self):
        many = [{"conflict": "x"} for _ in range(500)]
        bundle = build_evidence_bundle("s", 1, "range", {}, many)
        contra = [r for r in bundle["evidence"] if r["kind"] == "contradiction"]
        self.assertEqual(len(contra), 50)
        self.assertEqual(contra[-1]["id"], "contradiction:49")

    def test_non_finite_or_out_of_range_confidence_voided(self):
        for bad in (float("nan"), float("inf"), 1.5, -0.2, "high"):
            provider = FakeProvider(payload={
                "decision": "APPROVE", "confidence": bad, "rationale": "x",
                "cited_evidence_ids": []})
            row = _run(provider)
            self.assertIsNone(row["reviewer_confidence"], bad)
            self.assertFalse(row["validator_ok"], bad)
            self.assertEqual(row["reviewer_decision"], "APPROVE", bad)


class TestSummarizer(unittest.TestCase):
    def test_counts_and_agreement_rate(self):
        def row(dec, agreement, valid=True):
            return {"event": "REVIEWER_SHADOW", "data": {
                "reviewer_decision": dec, "agreement": agreement,
                "validator_ok": valid}}
        entries = [row("APPROVE", True), row("VETO", False),
                   row("VETO", False, valid=False),
                   row("UNAVAILABLE", None, valid=False),
                   {"event": "BRAIN_REVIEW", "data": {}},
                   None, {"event": "REVIEWER_SHADOW", "data": "junk"}]
        summary = summarize_shadow_reviews(entries)
        self.assertEqual(summary["total"], 4)
        self.assertEqual(summary["reviewer_veto"], 2)
        self.assertEqual(summary["unavailable"], 1)
        self.assertEqual(summary["invalid_outputs"], 2)
        self.assertEqual(summary["agreement_rate_pct"], 33.3)

    def test_empty_and_garbage_inputs(self):
        self.assertEqual(summarize_shadow_reviews([])["total"], 0)
        self.assertIsNone(summarize_shadow_reviews([])["agreement_rate_pct"])
        self.assertEqual(summarize_shadow_reviews("junk")["total"], 0)


class _DualProvider:
    """Answers the fused analyst prompt APPROVE and the reviewer VETO."""
    name = "fake-real"

    def __init__(self):
        self.reviewer_users = []

    def complete_json(self, system, user):
        if "Reviewer" in system:
            self.reviewer_users.append(user)
            return {"decision": "VETO", "confidence": 0.72,
                    "rationale": "funding contradiction unresolved",
                    "cited_evidence_ids": ["contradiction:0"]}
        return {"decision": "APPROVE", "confidence": 0.8,
                "rationale": "FUSED_SENTINEL_RATIONALE"}


class TestPaperEngineWiring(unittest.TestCase):
    def test_shadow_veto_logged_but_entry_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            journal = ExecutionJournal(Path(td) / "journal.jsonl")
            provider = _DualProvider()
            engine = PaperEngine(
                strategy=SimpleNamespace(name="trend_following"),
                analyst=AnalystAgent(provider),
                journal=journal,
            )
            ts = pd.Timestamp("2026-12-31 12:00:00", tz="UTC")
            row = pd.Series({
                "datetime": ts, "close": 100.0, "atr": 1.5, "rsi": 61.0,
                "zscore": 1.2, "vol_spike": 1.8, "signal": 1,
                "regime": "strong_uptrend",
            })
            engine.process_bar(row, row, contradictions=[{
                "pair": "funding vs trend",
                "conflict": "Funding extremes against the move",
            }])
            entries = [json.loads(l) for l in
                       journal.path.read_text().splitlines() if l.strip()]
            events = [e["event"] for e in entries]
            self.assertIn("BRAIN_REVIEW", events)
            self.assertIn("REVIEWER_SHADOW", events)
            shadow = next(e["data"] for e in entries if e["event"] == "REVIEWER_SHADOW")
            self.assertEqual(shadow["reviewer_decision"], "VETO")
            self.assertFalse(shadow["agreement"])
            # Behaviour unchanged: fused APPROVE + risk pass still enters.
            self.assertIsNotNone(engine.position)
            # Fresh context: fused rationale never reached the reviewer.
            self.assertEqual(len(provider.reviewer_users), 1)
            self.assertNotIn("FUSED_SENTINEL_RATIONALE", provider.reviewer_users[0])


class TestOutcomeEvaluation(unittest.TestCase):
    """S1 evaluation: shadow verdicts joined FIFO to later closes."""

    def _shadow(self, i, decision, symbol="BTCUSDT", valid=True, strategy=None):
        data = {"reviewer_decision": decision, "validator_ok": valid,
                "strategy": strategy or "momentum_breakout"}
        if symbol:
            data["symbol"] = symbol
        return {"event": "REVIEWER_SHADOW",
                "timestamp": f"2026-12-31T00:{i:02d}:00+00:00", "data": data}

    def _close(self, i, pnl, symbol="BTCUSDT", strategy=None, **stamps):
        data = {"pnl_usd": pnl}
        if symbol:
            data["symbol"] = symbol
        if strategy:
            data["strategy"] = strategy
        row = {"event": "POSITION_CLOSED",
               "timestamp": f"2026-12-31T01:{i:02d}:00+00:00", "data": data}
        row.update(stamps)
        return row

    def test_veto_cohort_losing_signals_vetoes_help(self):
        entries = []
        for i in range(10):
            entries.append(self._shadow(i, "APPROVE"))
            entries.append(self._close(i, 2.0))
        for i in range(10, 20):
            entries.append(self._shadow(i, "VETO"))
            entries.append(self._close(i, -3.0))
        ev = evaluate_shadow_reviews(entries)
        self.assertEqual(ev["joined"], 20)
        self.assertEqual(ev["cohorts"]["approve"]["expectancy_usd"], 2.0)
        self.assertEqual(ev["cohorts"]["veto"]["expectancy_usd"], -3.0)
        self.assertEqual(ev["cohorts"]["veto"]["win_rate_pct"], 0.0)
        self.assertEqual(ev["signal"], "vetoes_help")

    def test_veto_cohort_doing_fine_signals_no_signal(self):
        entries = []
        for i in range(10):
            entries.append(self._shadow(i, "APPROVE"))
            entries.append(self._close(i, -1.0))
        for i in range(10, 20):
            entries.append(self._shadow(i, "VETO"))
            entries.append(self._close(i, 4.0))
        self.assertEqual(evaluate_shadow_reviews(entries)["signal"], "no_signal")

    def test_below_cohort_floor_is_insufficient(self):
        entries = [self._shadow(0, "VETO"), self._close(0, -5.0)]
        ev = evaluate_shadow_reviews(entries)
        self.assertEqual(ev["joined"], 1)
        self.assertEqual(ev["signal"], "insufficient_evidence")

    def test_unavailable_and_invalid_never_pair(self):
        entries = [
            self._shadow(0, "UNAVAILABLE", valid=False),
            self._shadow(1, "VETO", valid=False),
            self._close(0, -9.0),
        ]
        ev = evaluate_shadow_reviews(entries)
        self.assertEqual(ev["joined"], 0)
        self.assertEqual(ev["unavailable"], 1)
        self.assertEqual(ev["invalid_decisioned"], 1)

    def test_fifo_one_close_consumed_once_and_lane_keys(self):
        entries = [
            self._shadow(0, "APPROVE", symbol="BTCUSDT"),
            self._shadow(1, "VETO", symbol="BTCUSDT"),
            self._close(0, 5.0),                      # pairs FIRST shadow
            self._shadow(2, "VETO", symbol=None, strategy="trend_following"),
            self._close(1, -8.0, symbol=None, strategy="trend_following"),
            self._close(2, 99.0, symbol="ETHUSDT"),   # no pending ETH shadow
        ]
        ev = evaluate_shadow_reviews(entries)
        self.assertEqual(ev["cohorts"]["approve"]["n"], 1)
        self.assertEqual(ev["cohorts"]["veto"]["n"], 1)  # paper-lane veto
        self.assertEqual(ev["cohorts"]["veto"]["total_pnl_usd"], -8.0)

    def test_stamped_and_corrupt_closes_excluded(self):
        entries = [
            self._shadow(0, "VETO"),
            self._close(0, -9.0, season=True),
            self._close(1, "junk"),
            self._close(2, float("nan")),
            self._close(3, -2.0),
        ]
        ev = evaluate_shadow_reviews(entries)
        self.assertEqual(ev["joined"], 1)
        self.assertEqual(ev["cohorts"]["veto"]["total_pnl_usd"], -2.0)

    def test_string_pnl_and_lowercase_decision_strictness(self):
        # Numeric-string PnL is a corrupt row (journal stats reject
        # strings); decision case must not matter.
        ev = evaluate_shadow_reviews([
            self._shadow(0, "VETO"), self._close(0, "2.50")])
        self.assertEqual(ev["joined"], 0)
        ev = evaluate_shadow_reviews([
            self._shadow(0, "veto"), self._close(0, -1.0)])
        self.assertEqual(ev["joined"], 1)
        self.assertEqual(ev["cohorts"]["veto"]["n"], 1)

    def test_garbage_entries_do_not_crash(self):
        ev = evaluate_shadow_reviews([None, "x", {"event": "REVIEWER_SHADOW"},
                                      {"event": "POSITION_CLOSED", "data": None}])
        self.assertEqual(ev["joined"], 0)
        self.assertEqual(evaluate_shadow_reviews("junk")["signal"],
                         "insufficient_evidence")


class TestEvidenceReviewSection(unittest.TestCase):
    def test_reviewer_section_maps_signal_to_verdict(self):
        from s3ntinel.execution.evidence_review import build_evidence_review

        def seq(dec, pnl, n, start):
            out = []
            for i in range(start, start + n):
                out.append({"event": "REVIEWER_SHADOW",
                            "timestamp": f"2026-12-31T00:{i:02d}:00+00:00",
                            "data": {"symbol": "BTCUSDT",
                                     "reviewer_decision": dec,
                                     "validator_ok": True}})
                out.append({"event": "POSITION_CLOSED",
                            "timestamp": f"2026-12-31T01:{i:02d}:00+00:00",
                            "data": {"symbol": "BTCUSDT", "pnl_usd": pnl}})
            return out

        help_entries = seq("APPROVE", 2.0, 10, 0) + seq("VETO", -3.0, 10, 10)
        sec = build_evidence_review(help_entries)["sections"]["reviewer_shadow"]
        self.assertEqual(sec["verdict"], "DECISION_READY")
        self.assertEqual(sec["samples"], 10)  # min cohort (10 approve / 10 veto)
        self.assertEqual(sec["metrics"]["joined_outcomes"], 20)
        self.assertEqual(sec["metrics"]["evaluation_signal"], "vetoes_help")

        lopsided = seq("APPROVE", 1.0, 19, 0) + seq("VETO", -1.0, 1, 19)
        sec = build_evidence_review(lopsided)["sections"]["reviewer_shadow"]
        self.assertEqual(sec["verdict"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(sec["samples"], 1)  # min cohort, not total joined
        self.assertEqual(sec["required_samples"], 10)
        self.assertEqual(sec["metrics"]["joined_outcomes"], 20)

        empty = build_evidence_review([])["sections"]["reviewer_shadow"]
        self.assertEqual(empty["verdict"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(empty["samples"], 0)


if __name__ == "__main__":
    unittest.main()
