"""Phase 2 entry eligibility (owner decisions 2026-12-31).

Autonomous ceiling $2M market cap, top-10 holders <=30%,
momentum confirmed >=0. Unknown inputs fail closed (detector
ethos). The governed lane warns with the same reasons via
prepare_snipe but is never blocked by eligibility. Thresholds
are provisional, tuned only on paper/shadow evidence.
"""
import unittest
from types import SimpleNamespace
from unittest import mock

from s3ntinel.modes.sniper.eligibility import assess_eligibility


def _report(**kw):
    base = {"market_cap_usd": 500_000.0, "fdv_usd": 600_000.0,
            "top10_holder_pct": 10.0, "momentum_score": 12.0}
    base.update(kw)
    return base


class TestAssessEligibility(unittest.TestCase):
    def test_baseline_eligible_dict_and_object(self):
        self.assertTrue(assess_eligibility(_report())["eligible"])
        obj = SimpleNamespace(market_cap_usd=500_000.0, fdv_usd=None,
                              top10_holder_pct=10.0, momentum_score=12.0)
        self.assertTrue(assess_eligibility(obj)["eligible"])

    def test_boundaries_pass(self):
        self.assertTrue(assess_eligibility(_report(
            market_cap_usd=2_000_000.0))["eligible"])
        self.assertTrue(assess_eligibility(_report(
            top10_holder_pct=30.0))["eligible"])
        self.assertTrue(assess_eligibility(_report(
            momentum_score=0.0))["eligible"])

    def test_each_refusal_reason(self):
        over = assess_eligibility(_report(market_cap_usd=2_000_001.0))
        self.assertFalse(over["eligible"])
        self.assertTrue(any("ceiling" in r for r in over["reasons"]))
        conc = assess_eligibility(_report(top10_holder_pct=30.1))
        self.assertTrue(any("Top 10" in r for r in conc["reasons"]))
        dump = assess_eligibility(_report(momentum_score=-0.1))
        self.assertTrue(any("dumping" in r for r in dump["reasons"]))

    def test_unknowns_fail_closed(self):
        out = assess_eligibility({"market_cap_usd": None, "fdv_usd": None,
                                  "top10_holder_pct": None,
                                  "momentum_score": None})
        self.assertFalse(out["eligible"])
        self.assertEqual(len(out["reasons"]), 3)

    def test_fdv_fallback_when_market_cap_absent(self):
        ok = assess_eligibility(_report(market_cap_usd=None,
                                        fdv_usd=300_000.0))
        self.assertTrue(ok["eligible"])
        bad = assess_eligibility(_report(market_cap_usd=None,
                                         fdv_usd=9_000_000.0))
        self.assertTrue(any("ceiling" in r for r in bad["reasons"]))

    def test_non_finite_inputs_are_unknown(self):
        out = assess_eligibility(_report(momentum_score=float("nan"),
                                         top10_holder_pct=float("inf")))
        self.assertFalse(out["eligible"])
        self.assertTrue(any("Momentum unknown" in r for r in out["reasons"]))
        self.assertTrue(any("concentration unknown" in r
                            for r in out["reasons"]))

    def test_negative_and_zero_market_cap_are_unknown(self):
        # Hardening repro: garbage payload values must fail closed,
        # never pass the ceiling by being <= the limit.
        neg = assess_eligibility(_report(market_cap_usd=-5_000_000.0,
                                         fdv_usd=None))
        self.assertFalse(neg["eligible"])
        self.assertTrue(any("Market cap unknown" in r for r in neg["reasons"]))
        zero_fdv = assess_eligibility(_report(market_cap_usd=0.0,
                                              fdv_usd=9_000_000.0))
        self.assertTrue(any("ceiling" in r for r in zero_fdv["reasons"]))
        zero_none = assess_eligibility(_report(market_cap_usd=0.0,
                                               fdv_usd=None))
        self.assertTrue(any("Market cap unknown" in r
                            for r in zero_none["reasons"]))

    def test_out_of_range_holder_pct_is_unknown(self):
        for bad in (-3.0, 140.0):
            out = assess_eligibility(_report(top10_holder_pct=bad))
            self.assertFalse(out["eligible"])
            self.assertTrue(any("concentration unknown" in r
                                for r in out["reasons"]))


class TestPrepareCarriesEligibilityWarnings(unittest.TestCase):
    def test_governed_prep_warns_but_still_approves(self):
        from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor
        report = SimpleNamespace(
            address="addr-x", name="X", symbol="XXX", chain="solana",
            price_usd=0.01, dex_id="pumpswap", is_honeypot=False,
            risk_score=10, liquidity_usd=50_000.0,
            market_cap_usd=9_000_000.0, fdv_usd=9_000_000.0,
            top10_holder_pct=45.0, momentum_score=-3.0,
            creator_address=None, insider_address=None,
            top_holder_address=None,
            to_dict=lambda: {"symbol": "XXX"})
        ex = MoonbagSniperExecutor()
        with mock.patch("s3ntinel.modes.sniper.executor.scan_onchain_token",
                        return_value=report), \
             mock.patch.object(MoonbagSniperExecutor, "_resolve_fill_costs",
                               return_value=(0.0, 0.0, "fallback")):
            prep = ex.prepare_snipe("addr-x", 10.0)
        self.assertTrue(prep["approved"])  # governed lane never blocks
        self.assertFalse(prep["eligibility"]["eligible"])
        self.assertEqual(len(prep["eligibility"]["reasons"]), 3)


if __name__ == "__main__":
    unittest.main()
