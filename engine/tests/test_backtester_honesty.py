"""M3 honesty tests: out-of-sample enforcement, cost scenarios,
variant logging, journal expectancy summary, meme paper haircut.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from s3ntinel.config import Settings
from s3ntinel.execution.backtester import EventBacktester
from s3ntinel.execution.journal import summarize_journal
from s3ntinel.modes.sniper import executor as _sniper_executor_mod
from pathlib import Path as _JournalTestPath
from tempfile import mkdtemp as _journal_test_tmp
from s3ntinel.execution.journal import ExecutionJournal as _JournalTestWriter
# Journal isolation: executor lifecycle tests must never append
# fake trades to the real outputs/journal.jsonl (they surfaced
# in the dashboard Journal as +$13.65 'bot trades').
_sniper_executor_mod.journal = _JournalTestWriter(_JournalTestPath(_journal_test_tmp()) / "journal.jsonl")
from s3ntinel.strategies.breakout import MomentumBreakout

try:
    from _fixtures import make_candle_fixture
except ImportError:  # package-style import fallback
    from tests._fixtures import make_candle_fixture


class _TrainOnlySignal:
    """Signals fire only in the first 70% (train period): an honest OOS
    backtester must produce zero trades from them."""

    name = "train_only_stub"

    def generate_signals(self, df):
        sig = pd.Series(0, index=df.index)
        sig.iloc[: int(len(df) * 0.7)] = 1
        return sig


class TestOutOfSampleEnforcement(unittest.TestCase):
    def test_trades_only_on_test_slice(self):
        df = make_candle_fixture(n=300)
        with tempfile.TemporaryDirectory() as tmp:
            s = Settings(initial_equity=100.0, output_dir=Path(tmp))
            res = EventBacktester(s).run(df, _TrainOnlySignal())
        self.assertEqual(res.total_trades, 0)
        self.assertTrue(res.out_of_sample)
        self.assertEqual(res.train_bars, 210)
        self.assertEqual(res.test_bars, 90)

    def test_in_sample_split_rejected(self):
        df = make_candle_fixture(n=300)
        bt = EventBacktester(Settings(initial_equity=100.0))
        with self.assertRaises(ValueError):
            bt.run(df, MomentumBreakout(lookback=15, volume_threshold=1.1), split_ratio=1.0)


class TestCostScenariosAndVariantLog(unittest.TestCase):
    def test_stress_scenario_and_variant_log(self):
        df = make_candle_fixture(n=300)
        with tempfile.TemporaryDirectory() as tmp:
            s = Settings(initial_equity=100.0, output_dir=Path(tmp))
            res = EventBacktester(s).run(df, MomentumBreakout(lookback=15, volume_threshold=1.1))

            self.assertIsNotNone(res.cost_scenarios)
            self.assertIn("base", res.cost_scenarios)
            self.assertIn("stress_2x_costs", res.cost_scenarios)
            stress = res.cost_scenarios["stress_2x_costs"]
            self.assertAlmostEqual(stress["fee_pct"], s.fee_pct * 2.0, places=4)
            self.assertAlmostEqual(stress["slippage_pct"], s.slippage_pct * 2.0, places=4)

            log_path = Path(tmp) / "variant_log.jsonl"
            self.assertTrue(log_path.exists())
            entry = json.loads(log_path.read_text().splitlines()[-1])
            self.assertTrue(entry["out_of_sample"])
            self.assertEqual(entry["strategy"], "momentum_breakout")
            self.assertEqual(entry["total_trades"], res.total_trades)


class TestJournalSummary(unittest.TestCase):
    def test_expectancy_math(self):
        def closed(pnl, pnl_r):
            return {"event": "POSITION_CLOSED", "data": {"pnl_usd": pnl, "pnl_r": pnl_r}}

        entries = [closed(10.0, 1.0), closed(-5.0, -1.0), closed(20.0, 2.0), closed(-5.0, -1.0),
                   {"event": "POSITION_OPENED", "data": {"pnl_usd": 999.0}}]  # ignored
        s = summarize_journal(entries)
        self.assertEqual(s["closed_trades"], 4)
        self.assertEqual(s["win_rate_pct"], 50.0)
        self.assertEqual(s["avg_win_usd"], 15.0)
        self.assertEqual(s["avg_loss_usd"], -5.0)
        self.assertEqual(s["expectancy_usd"], 5.0)
        self.assertEqual(s["total_pnl_usd"], 20.0)
        self.assertEqual(s["longest_losing_streak"], 1)
        # cumulative: 10, 5, 25, 20 -> peak-to-trough = 5
        self.assertEqual(s["max_drawdown_usd"], 5.0)

    def test_empty_journal(self):
        s = summarize_journal([])
        self.assertEqual(s["closed_trades"], 0)
        self.assertEqual(s["expectancy_usd"], 0.0)


class TestMemePaperHaircut(unittest.TestCase):
    def _report(self, liquidity_usd=100000.0):
        from s3ntinel.modes.sniper.scanner import TokenAuditReport
        return TokenAuditReport(
            address="TestMint111111111111111111111111111111111",
            name="Haircut Token", symbol="HAIR", chain="solana",
            price_usd=2.0, liquidity_usd=liquidity_usd, fdv_usd=2000000.0,
            volume_24h_usd=50000.0, pair_address="pair1", dex_id="raydium",
            risk_score=10, risk_level="SAFE", mint_authority=None,
            freeze_authority=None, is_honeypot=False, red_flags=[], green_flags=[],
        )

    def test_effective_entry_and_haircut_proceeds(self):
        # C2 model: no live quote (injected None) -> CPMM estimate:
        # $10 into $100k liquidity = 0.02% impact -> 0.3 + 1.5*0.02
        # = 0.33% slippage; fee stays the configured 1% off-quote.
        from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor
        ex = MoonbagSniperExecutor(default_slippage_pct=2.5, default_fee_pct=1.0,
                                   quote_fn=lambda *_a, **_k: None)
        with patch("s3ntinel.modes.sniper.executor.scan_onchain_token", return_value=self._report()):
            prep = ex.prepare_snipe("TestMint111111111111111111111111111111111", amount_usd=10.0)
        self.assertTrue(prep["approved"])
        self.assertAlmostEqual(prep["slippage_pct"], 0.33, places=6)
        self.assertEqual(prep["slippage_source"], "cpmm-model")
        self.assertAlmostEqual(prep["effective_entry_price_usd"], 2.0066, places=6)
        self.assertAlmostEqual(prep["estimated_tokens"], 10.0 * 0.99 / 2.0066, places=6)

        pos = ex.execute_snipe(prep)
        self.assertAlmostEqual(pos.entry_price_usd, 2.0066, places=6)

        # Exactly 2x the effective entry: proceeds after haircut are
        # honestly BELOW the $10 initial (no free-lunch accounting).
        pos, ev = ex.update_moonbag(pos, 2.0066 * 2.0)
        self.assertIsNotNone(ev)
        self.assertLess(pos.recovered_usd, 10.0)
        self.assertFalse(pos.capital_recovered)
        self.assertAlmostEqual(pos.tokens_remaining, pos.tokens_total * 0.5, places=6)

    def test_unknown_liquidity_uses_legacy_flat_fallback(self):
        # Pre-C2 numbers survive untouched when neither a quote nor
        # pool liquidity exists: flat 2.5% + 1%.
        from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor
        ex = MoonbagSniperExecutor(default_slippage_pct=2.5, default_fee_pct=1.0,
                                   quote_fn=lambda *_a, **_k: None)
        with patch("s3ntinel.modes.sniper.executor.scan_onchain_token",
                   return_value=self._report(liquidity_usd=0.0)):
            prep = ex.prepare_snipe("TestMint111111111111111111111111111111111", amount_usd=10.0)
        self.assertTrue(prep["approved"])
        self.assertEqual(prep["slippage_source"], "fallback")
        self.assertAlmostEqual(prep["effective_entry_price_usd"], 2.05, places=6)
        self.assertAlmostEqual(prep["estimated_tokens"], 10.0 * 0.99 / 2.05, places=6)


if __name__ == "__main__":
    unittest.main()
