"""Moonbag exit ladder v2 (research-backed meme upgrade, Phase 1).

Documented profitable-wallet pattern: recover principal early,
scale out at higher multiples, trail the remainder — the exit is
where the edge lives. The binary law (50% at 2x, then all-or-
nothing trail) becomes a ladder: 2x sells 50% of original (house
principal doctrine unchanged), 5x/10x sell 10% of original each,
final 30% trails the 20% band. Also fixes the arming flaw: at
exactly 2x, haircut proceeds can land cents under stake, and the
old law gated the trailing stop on full recovery — a doubled
winner rode unprotected back to the -25% hard stop. The trail now
arms the moment the 2x rung fires.
"""
import unittest

from s3ntinel.execution.notifications import build_notifications
from s3ntinel.modes.sniper.executor import MoonbagPosition, MoonbagSniperExecutor
from s3ntinel.modes.sniper import executor as _sniper_executor_mod
from pathlib import Path as _JournalTestPath
from tempfile import mkdtemp as _journal_test_tmp
from s3ntinel.execution.journal import ExecutionJournal as _JournalTestWriter
# Journal isolation: executor lifecycle tests must never append
# fake trades to the real outputs/journal.jsonl (they surfaced
# in the dashboard Journal as +$13.65 'bot trades').
_sniper_executor_mod.journal = _JournalTestWriter(_JournalTestPath(_journal_test_tmp()) / "journal.jsonl")


def _pos(entry=1.0, initial=10.0, tokens=10.0, slip=0.0, fee=0.0, **kw):
    base = dict(
        token_address="addr-test", name="Test", symbol="TEST",
        entry_price_usd=entry, current_price_usd=entry,
        initial_amount_usd=initial, tokens_total=tokens,
        tokens_remaining=tokens, capital_recovered=False,
        highest_price_usd=entry, trailing_stop_usd=entry * 0.75,
        entry_time="2026-12-31 00:00:00 UTC", status="ACTIVE",
        entry_slippage_pct=slip, entry_fee_pct=fee,
    )
    base.update(kw)
    return MoonbagPosition(**base)


class TestMoonbagLadder(unittest.TestCase):
    def test_full_ladder_sequence_then_trail_exit(self):
        ex = MoonbagSniperExecutor()
        pos = _pos()
        pos, ev = ex.update_moonbag(pos, 2.0)
        self.assertEqual(ev["action"], "CAPITAL_RECOVERED_AT_2X")
        self.assertEqual(pos.recovered_usd, 10.0)
        self.assertEqual(pos.status, "FREE_MOONBAG")
        self.assertEqual(pos.tokens_remaining, 5.0)
        self.assertEqual(pos.rungs_fired, [2.0])
        self.assertAlmostEqual(pos.trailing_stop_usd, 1.6)

        pos, ev = ex.update_moonbag(pos, 5.0)
        self.assertEqual(ev["action"], "TRANCHE_SOLD_AT_5X")
        self.assertEqual(pos.recovered_usd, 15.0)
        self.assertEqual(pos.tokens_remaining, 4.0)
        self.assertAlmostEqual(pos.trailing_stop_usd, 4.0)

        pos, ev = ex.update_moonbag(pos, 10.0)
        self.assertEqual(ev["action"], "TRANCHE_SOLD_AT_10X")
        self.assertEqual(pos.recovered_usd, 25.0)
        self.assertEqual(pos.tokens_remaining, 3.0)
        self.assertAlmostEqual(pos.trailing_stop_usd, 8.0)

        pos, ev = ex.update_moonbag(pos, 7.9)
        self.assertEqual(ev["action"], "MOONBAG_EXITED")
        self.assertEqual(pos.status, "CLOSED")
        # 25 banked + 3 tokens x 7.9 = 48.7 total vs 10 stake.
        self.assertAlmostEqual(ev["net_profit_usd"], 38.7, places=6)

    def test_gap_up_fires_all_rungs_in_one_tick(self):
        ex = MoonbagSniperExecutor()
        pos = _pos()
        pos, ev = ex.update_moonbag(pos, 12.0)
        self.assertEqual(pos.rungs_fired, [2.0, 5.0, 10.0])
        self.assertEqual(pos.tokens_remaining, 3.0)
        self.assertEqual(pos.recovered_usd, 84.0)
        self.assertEqual(ev["action"], "TRANCHE_SOLD_AT_10X")

    def test_haircut_2x_arms_trail_before_full_recovery(self):
        ex = MoonbagSniperExecutor()
        pos = _pos(slip=2.5, fee=1.0)
        pos, ev = ex.update_moonbag(pos, 2.0)
        # Haircut proceeds 9.6525 < 10 stake: not "recovered"...
        self.assertFalse(pos.capital_recovered)
        self.assertEqual(pos.status, "ACTIVE")
        self.assertAlmostEqual(pos.recovered_usd, 9.6525, places=4)
        # ...but the trail IS armed (old law left it at the 0.75
        # hard stop — a doubled winner could round-trip to a loss).
        self.assertEqual(pos.rungs_fired, [2.0])
        self.assertAlmostEqual(pos.trailing_stop_usd, 1.6)
        pos, ev = ex.update_moonbag(pos, 1.59)
        self.assertEqual(pos.status, "CLOSED")
        self.assertGreater(ev["net_profit_usd"], 7.3)

    def test_legacy_free_moonbag_migrates_and_continues(self):
        ex = MoonbagSniperExecutor()
        pos = _pos(tokens_remaining=5.0, capital_recovered=True,
                   recovered_usd=10.0, status="FREE_MOONBAG",
                   trailing_stop_usd=1.6, highest_price_usd=2.0)
        pos, ev = ex.update_moonbag(pos, 5.0)
        self.assertEqual(pos.rungs_fired, [2.0, 5.0])
        self.assertEqual(pos.tokens_remaining, 4.0)
        self.assertEqual(pos.recovered_usd, 15.0)

    def test_legacy_stranded_position_arms_on_next_tick(self):
        ex = MoonbagSniperExecutor()
        pos = _pos(tokens_remaining=5.0, recovered_usd=9.6525,
                   trailing_stop_usd=0.75, highest_price_usd=2.0,
                   slip=2.5, fee=1.0)
        pos, ev = ex.update_moonbag(pos, 3.0)
        self.assertEqual(pos.rungs_fired, [2.0])
        self.assertAlmostEqual(pos.trailing_stop_usd, 2.4)

    def test_no_oversell_on_thin_remainder(self):
        ex = MoonbagSniperExecutor()
        pos = _pos(tokens_remaining=0.5, rungs_fired=[2.0])
        pos, ev = ex.update_moonbag(pos, 10.0)
        self.assertEqual(pos.tokens_remaining, 0.0)
        self.assertEqual(pos.recovered_usd, 5.0)
        self.assertEqual(pos.rungs_fired, [2.0, 5.0, 10.0])

    def test_tranche_sale_notifies(self):
        entries = [{"event": "MOONBAG_TRANCHE_SOLD",
                    "timestamp": "2026-12-31T10:00:00+00:00",
                    "data": {"symbol": "TEST", "rung_multiple": 5.0,
                             "message": "5x hit!"}}]
        out = build_notifications(entries, set())
        self.assertEqual(len(out), 1)
        self.assertIn("Took profits", out[0]["title"])
        self.assertIn("TEST", out[0]["title"])


if __name__ == "__main__":
    unittest.main()
