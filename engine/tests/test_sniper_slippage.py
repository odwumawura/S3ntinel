"""C2 slippage realism (vision §13.2): liquidity-aware meme fill costs.

- Executor resolves per-fill costs: real Jupiter quote (Solana,
  fee inside route) -> CPMM estimate from scan liquidity -> flat
  fallback. quote_fn is injected; no network in tests.
- Positions store their entry costs; exits charge the stored model
  even when the worker constructs a fresh executor (its real
  pattern), and legacy positions default to the old flat 2.5%/1%.
"""
import unittest
from unittest import mock

from s3ntinel.modes.sniper.executor import MoonbagPosition, MoonbagSniperExecutor
from s3ntinel.modes.sniper.scanner import TokenAuditReport

ADDR = "TestMint111111111111111111111111111111111"


def _report(chain="solana", liquidity_usd=100_000.0, price_usd=2.0):
    return TokenAuditReport(
        address=ADDR, name="Slip Token", symbol="SLIP", chain=chain,
        price_usd=price_usd, liquidity_usd=liquidity_usd, fdv_usd=2_000_000.0,
        volume_24h_usd=50_000.0, pair_address="pair1", dex_id="raydium",
        risk_score=10, risk_level="SAFE", mint_authority=None,
        freeze_authority=None, is_honeypot=False, red_flags=[], green_flags=[],
    )


def _prep(ex, report, amount=10.0):
    with mock.patch("s3ntinel.modes.sniper.executor.scan_onchain_token",
                    return_value=report):
        return ex.prepare_snipe(ADDR, amount_usd=amount)


class TestFillCostResolution(unittest.TestCase):
    def test_cpmm_path_numbers(self):
        ex = MoonbagSniperExecutor(quote_fn=lambda *_a, **_k: None)
        prep = _prep(ex, _report())
        self.assertTrue(prep["approved"])
        self.assertAlmostEqual(prep["slippage_pct"], 0.33, places=6)
        self.assertEqual(prep["fee_pct"], 1.0)
        self.assertEqual(prep["slippage_source"], "cpmm-model")
        self.assertEqual(prep["slippage_model"], "c2-liquidity-aware")
        self.assertAlmostEqual(prep["effective_entry_price_usd"], 2.0066, places=6)
        self.assertAlmostEqual(prep["estimated_tokens"], 10.0 * 0.99 / 2.0066, places=6)

    def test_real_quote_path_zeroes_fee(self):
        ex = MoonbagSniperExecutor(quote_fn=lambda *_a, **_k: 1.8)
        prep = _prep(ex, _report())
        self.assertAlmostEqual(prep["slippage_pct"], 1.8, places=6)
        self.assertEqual(prep["fee_pct"], 0.0)  # fee sits inside the route
        self.assertEqual(prep["slippage_source"], "jupiter-quote")
        self.assertAlmostEqual(prep["effective_entry_price_usd"], 2.036, places=6)
        self.assertAlmostEqual(prep["estimated_tokens"], 10.0 / 2.036, places=6)

    def test_real_quote_floor(self):
        ex = MoonbagSniperExecutor(quote_fn=lambda *_a, **_k: 0.0)
        prep = _prep(ex, _report())
        self.assertAlmostEqual(prep["slippage_pct"], 0.05, places=6)

    def test_fallback_path_legacy_numbers(self):
        ex = MoonbagSniperExecutor(quote_fn=lambda *_a, **_k: None)
        prep = _prep(ex, _report(liquidity_usd=0.0))
        self.assertEqual(prep["slippage_source"], "fallback")
        self.assertAlmostEqual(prep["slippage_pct"], 2.5, places=6)
        self.assertEqual(prep["fee_pct"], 1.0)
        self.assertAlmostEqual(prep["effective_entry_price_usd"], 2.05, places=6)

    def test_evm_never_quotes(self):
        calls = []

        def recording(*a, **k):
            calls.append(a)
            return 1.8

        ex = MoonbagSniperExecutor(quote_fn=recording)
        prep = _prep(ex, _report(chain="evm"))
        self.assertEqual(calls, [])
        self.assertEqual(prep["slippage_source"], "cpmm-model")

    def test_quote_exception_degrades_to_cpmm(self):
        def boom(*_a, **_k):
            raise RuntimeError("jupiter down")

        ex = MoonbagSniperExecutor(quote_fn=boom)
        prep = _prep(ex, _report())
        self.assertEqual(prep["slippage_source"], "cpmm-model")
        self.assertAlmostEqual(prep["slippage_pct"], 0.33, places=6)

    def test_real_quotes_disabled_skips_quote(self):
        calls = []
        ex = MoonbagSniperExecutor(real_quotes=False,
                                   quote_fn=lambda *a, **k: calls.append(a) or 1.8)
        prep = _prep(ex, _report())
        self.assertEqual(calls, [])
        self.assertEqual(prep["slippage_source"], "cpmm-model")

    def test_thin_pool_costs_more_than_deep_pool(self):
        ex = MoonbagSniperExecutor(quote_fn=lambda *_a, **_k: None)
        deep = _prep(ex, _report(liquidity_usd=100_000.0))
        thin = _prep(ex, _report(liquidity_usd=1_000.0))
        self.assertGreater(thin["slippage_pct"], deep["slippage_pct"])
        self.assertAlmostEqual(thin["slippage_pct"], 3.3, places=6)


class TestStoredCosts(unittest.TestCase):
    def test_position_stores_entry_costs(self):
        ex = MoonbagSniperExecutor(quote_fn=lambda *_a, **_k: None)
        pos = ex.execute_snipe(_prep(ex, _report()))
        self.assertAlmostEqual(pos.entry_slippage_pct, 0.33, places=6)
        self.assertEqual(pos.entry_fee_pct, 1.0)
        self.assertEqual(pos.slippage_source, "cpmm-model")

    def test_exits_use_stored_costs_not_fresh_executor_defaults(self):
        # Worker pattern: a brand-new executor drives exits of a
        # stored position. Even with hostile defaults, the exit must
        # charge the costs the position opened under.
        ex = MoonbagSniperExecutor(quote_fn=lambda *_a, **_k: None)
        pos = ex.execute_snipe(_prep(ex, _report()))
        hostile = MoonbagSniperExecutor(default_slippage_pct=9.9,
                                        default_fee_pct=9.9)
        pos, ev = hostile.update_moonbag(pos, pos.entry_price_usd * 2.0)
        self.assertIsNotNone(ev)
        expected = (pos.tokens_total * 0.5) * (pos.entry_price_usd * 2.0) \
            * (1 - 0.0033) * (1 - 0.01)
        self.assertAlmostEqual(pos.recovered_usd, expected, places=6)
        self.assertAlmostEqual(ev["paper_slippage_pct"], 0.33, places=6)
        self.assertEqual(ev["paper_fee_pct"], 1.0)
        self.assertEqual(ev["slippage_source"], "cpmm-model")

    def test_jupiter_quote_position_exit_math(self):
        ex = MoonbagSniperExecutor(quote_fn=lambda *_a, **_k: 1.8)
        pos = ex.execute_snipe(_prep(ex, _report()))
        self.assertEqual((pos.entry_slippage_pct, pos.entry_fee_pct), (1.8, 0.0))
        pos, ev = ex.update_moonbag(pos, pos.entry_price_usd * 2.0)
        # fee-free exit: exactly 1.8% of the $10 stake lost to impact
        self.assertAlmostEqual(pos.recovered_usd, 9.82, places=2)
        self.assertFalse(pos.capital_recovered)

    def test_legacy_position_defaults_to_flat_model(self):
        # Position dicts stored before C2 carry no cost fields; the
        # dataclass defaults keep them on the legacy flat haircut.
        pos = MoonbagPosition(
            token_address="MintA", name="Old", symbol="OLD",
            entry_price_usd=2.0, current_price_usd=2.0, initial_amount_usd=10.0,
            tokens_total=5.0, tokens_remaining=5.0, capital_recovered=False,
            highest_price_usd=2.0, trailing_stop_usd=1.5,
            entry_time="2027-01-01T00:00:00+00:00", status="ACTIVE",
        )
        self.assertEqual((pos.entry_slippage_pct, pos.entry_fee_pct), (2.5, 1.0))
        self.assertEqual(pos.slippage_source, "fallback")
        # 2.2x: proceeds 2.5 * 4.4 * 0.975 * 0.99 = 10.62 >= $10 stake.
        pos, ev = MoonbagSniperExecutor().update_moonbag(pos, 4.4)
        self.assertTrue(pos.capital_recovered)
        self.assertAlmostEqual(ev["paper_slippage_pct"], 2.5, places=6)


if __name__ == "__main__":
    unittest.main()
