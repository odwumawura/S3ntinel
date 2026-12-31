"""Profit hunt (owner 2026-12-31): safety gates, momentum orders.

The hunt starts from DexScreener trending/boosted tokens, audits
each, and previously returned survivors safest-first — blind to
whether anything was actually moving. Now survivors are ranked by
a capped momentum composite (price trend + volume pace + buy
pressure) computed in the scanner. The safety gates are unchanged
and absolute: a surging honeypot or high-risk token still never
appears. Unknown momentum (no pair data) ranks below every
measured token and is never guessed.
"""
import unittest
from types import SimpleNamespace
from unittest import mock

from s3ntinel.modes.sniper.hunter import hunt_safe_memecoins
from s3ntinel.modes.sniper.scanner import compute_momentum, compute_wash_suspect


class TestComputeMomentum(unittest.TestCase):
    def test_no_inputs_is_unknown(self):
        self.assertIsNone(compute_momentum())
        self.assertIsNone(compute_momentum(None, None, None,
                                           None, None, None, None))

    def test_single_price_component_renormalizes(self):
        self.assertEqual(compute_momentum(price_change_1h_pct=40.0), 40.0)
        self.assertEqual(compute_momentum(price_change_1h_pct=-30.0), -30.0)

    def test_weighted_price_trend(self):
        # (40*.5 + 80*.3 + 20*.2) / 1.0 = 48
        self.assertEqual(
            compute_momentum(price_change_1h_pct=40.0,
                             price_change_6h_pct=80.0,
                             price_change_24h_pct=20.0), 48.0)

    def test_price_components_capped(self):
        self.assertEqual(compute_momentum(price_change_1h_pct=500.0), 120.0)
        self.assertEqual(compute_momentum(price_change_6h_pct=900.0), 200.0)
        self.assertEqual(compute_momentum(price_change_24h_pct=900.0), 300.0)
        self.assertEqual(compute_momentum(price_change_1h_pct=-500.0), -60.0)

    def test_volume_surge(self):
        # 1h pace x24 vs 24h: ratio 10 -> capped +30.
        self.assertEqual(compute_momentum(volume_1h_usd=10_000.0,
                                          volume_24h_usd=24_000.0), 30.0)
        # Steady pace -> ratio 1 -> +0, still a measured zero.
        self.assertEqual(compute_momentum(volume_1h_usd=1_000.0,
                                          volume_24h_usd=24_000.0), 0.0)

    def test_buy_pressure(self):
        self.assertEqual(compute_momentum(buys_1h=90, sells_1h=10), 12.0)
        self.assertEqual(compute_momentum(buys_1h=10, sells_1h=90), -12.0)
        self.assertIsNone(compute_momentum(buys_1h=0, sells_1h=0))

    def test_combined_components_add(self):
        self.assertEqual(
            compute_momentum(price_change_1h_pct=40.0,
                             volume_1h_usd=10_000.0, volume_24h_usd=24_000.0,
                             buys_1h=90, sells_1h=10), 82.0)

    def test_non_finite_inputs_ignored(self):
        self.assertIsNone(compute_momentum(price_change_1h_pct=float("nan")))
        self.assertIsNone(compute_momentum(price_change_1h_pct=float("inf")))
        self.assertIsNone(compute_momentum(price_change_1h_pct="40"))


def _report(symbol, risk, liq, momentum, honeypot=False):
    return SimpleNamespace(
        address=f"addr-{symbol}", symbol=symbol, is_honeypot=honeypot,
        risk_score=risk, liquidity_usd=liq, momentum_score=momentum)


class TestHunterMomentumOrder(unittest.TestCase):
    REPORTS = {
        "MOVER": _report("MOVER", 20, 50_000.0, 80.0),
        "FLAT": _report("FLAT", 5, 200_000.0, 5.0),
        "DUMP": _report("DUMP", 10, 80_000.0, -45.0),
        "UNKNOWN": _report("UNKNOWN", 0, 300_000.0, None),
        "HONEYPOT": _report("HONEYPOT", 0, 100_000.0, 999.0, honeypot=True),
        "RISKYHI": _report("RISKYHI", 60, 100_000.0, 999.0),
        "THINLIQ": _report("THINLIQ", 5, 5_000.0, 999.0),
    }

    def _hunt(self, **kw):
        by_addr = {r.address: r for r in self.REPORTS.values()}
        with mock.patch(
                "s3ntinel.modes.sniper.hunter.fetch_latest_dex_tokens",
                return_value=[{"address": a, "source": "dex_boosted"}
                              for a in by_addr]), \
             mock.patch(
                "s3ntinel.modes.sniper.hunter.scan_onchain_token",
                side_effect=lambda addr: by_addr[addr]):
            return hunt_safe_memecoins(**kw)

    def test_momentum_orders_survivors_safety_gates_absolute(self):
        gems = self._hunt()
        self.assertEqual([g.symbol for g in gems],
                         ["MOVER", "FLAT", "DUMP", "UNKNOWN"])

    def test_max_results_takes_momentum_top(self):
        gems = self._hunt(max_results=2)
        self.assertEqual([g.symbol for g in gems], ["MOVER", "FLAT"])

    def test_worker_style_gates_still_apply(self):
        # Worker call shape: SAFE-only risk, deeper liquidity, top 3.
        gems = self._hunt(min_liquidity_usd=10_000.0, max_risk_score=25,
                          max_results=3)
        self.assertEqual([g.symbol for g in gems],
                         ["MOVER", "FLAT", "DUMP"])


class TestComputeWashSuspect(unittest.TestCase):
    """F1 wash sanity: churn signature is evidence, unknown stays unknown."""

    def test_churn_signature_suspect(self):
        suspect, ratio = compute_wash_suspect(
            volume_24h_usd=1_000_000, liquidity_usd=5_000,
            buys_1h=500, sells_1h=480)
        self.assertTrue(suspect)
        self.assertEqual(ratio, 200.0)

    def test_lopsided_flow_not_suspect(self):
        suspect, _ratio = compute_wash_suspect(
            volume_24h_usd=1_000_000, liquidity_usd=5_000,
            buys_1h=900, sells_1h=100)
        self.assertIsNone(suspect)  # high churn but not bot-balanced: unknown

    def test_moderate_ratio_not_churn(self):
        suspect, ratio = compute_wash_suspect(
            volume_24h_usd=50_000, liquidity_usd=10_000,
            buys_1h=100, sells_1h=100)
        self.assertFalse(suspect)
        self.assertEqual(ratio, 5.0)

    def test_missing_inputs_unknown(self):
        self.assertEqual(compute_wash_suspect(), (None, None))
        self.assertEqual(compute_wash_suspect(1000, None, 1, 1), (None, None))
        self.assertEqual(compute_wash_suspect(1000, 0, 1, 1), (None, None))
        self.assertEqual(compute_wash_suspect(float("nan"), 100, 1, 1), (None, None))
        self.assertEqual(compute_wash_suspect(1000, float("inf"), 1, 1), (None, None))

    def test_mid_ratio_unknown_not_guessed(self):
        suspect, ratio = compute_wash_suspect(
            volume_24h_usd=500_000, liquidity_usd=10_000,
            buys_1h=100, sells_1h=100)
        self.assertIsNone(suspect)
        self.assertEqual(ratio, 50.0)


if __name__ == "__main__":
    unittest.main()
