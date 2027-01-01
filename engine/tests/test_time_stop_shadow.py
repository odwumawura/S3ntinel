"""Phase 5 time-stop: shadow evaluation only.

A moonbag that is aged (>=4h), currently underwater, and never
progressed past 1.5x journals a one-shot MOONBAG_TIME_STOP_SHADOW
row with hypothetical exit proceeds — governed exits (ladder +
stops) are unchanged until the evidence says otherwise. Unknown
age/entry/price never fires; progressed or profitable positions
never fire; the trigger is one-shot per position.
"""
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from s3ntinel.modes.sniper import executor as ex_mod
from s3ntinel.modes.sniper.executor import MoonbagPosition, MoonbagSniperExecutor
from pathlib import Path as _JournalTestPath
from tempfile import mkdtemp as _journal_test_tmp
from s3ntinel.execution.journal import ExecutionJournal as _JournalTestWriter
# Journal isolation: executor lifecycle tests must never append
# fake trades to the real outputs/journal.jsonl (they surfaced
# in the dashboard Journal as +$13.65 'bot trades').
ex_mod.journal = _JournalTestWriter(_JournalTestPath(_journal_test_tmp()) / "journal.jsonl")


def _stamp(hours_ago):
    dt = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def _pos(entry_time, **kw):
    base = dict(
        token_address="addr-test", name="Test", symbol="TEST",
        entry_price_usd=1.0, current_price_usd=1.0,
        initial_amount_usd=10.0, tokens_total=10.0, tokens_remaining=10.0,
        capital_recovered=False, highest_price_usd=1.0,
        trailing_stop_usd=0.75, entry_time=entry_time, status="ACTIVE",
        entry_slippage_pct=0.0, entry_fee_pct=0.0,
    )
    base.update(kw)
    return MoonbagPosition(**base)


class _FakeJournal:
    def __init__(self):
        self.rows = []

    def log(self, event, data):
        self.rows.append((event, data))


class TestTimeStopShadow(unittest.TestCase):
    def setUp(self):
        self.journal = _FakeJournal()
        patcher = mock.patch.object(ex_mod, "journal", self.journal)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.ex = MoonbagSniperExecutor()

    def test_stagnant_position_fires_once_with_hypothetical_pnl(self):
        pos = _pos(_stamp(5))
        pos, ev = self.ex.update_moonbag(pos, 0.9, momentum_score=-12.5,
                                         volume_5m_usd=250.0)
        self.assertIsNotNone(ev)
        self.assertEqual(ev["action"], "TIME_STOP_SHADOW")
        self.assertEqual(pos.status, "ACTIVE")  # governed law unchanged
        self.assertTrue(pos.time_stop_shadow_fired)
        self.assertAlmostEqual(ev["hypothetical_net_profit_usd"], -1.0, places=4)
        self.assertAlmostEqual(ev["multiple"], 0.9, places=4)
        self.assertEqual(ev["momentum_score"], -12.5)
        self.assertEqual(ev["volume_5m_usd"], 250.0)
        rows = [r for r in self.journal.rows if r[0] == "MOONBAG_TIME_STOP_SHADOW"]
        self.assertEqual(len(rows), 1)
        # One-shot: a second stagnant tick journals nothing new.
        pos, ev2 = self.ex.update_moonbag(pos, 0.85)
        self.assertIsNone(ev2)
        rows = [r for r in self.journal.rows if r[0] == "MOONBAG_TIME_STOP_SHADOW"]
        self.assertEqual(len(rows), 1)

    def test_young_position_never_fires(self):
        pos = _pos(_stamp(0.5))
        pos, ev = self.ex.update_moonbag(pos, 0.9)
        self.assertIsNone(ev)
        self.assertFalse(pos.time_stop_shadow_fired)

    def test_progressed_or_profitable_never_fires(self):
        # Once ran to 1.6x: not stagnation even if now underwater.
        pos = _pos(_stamp(6), highest_price_usd=1.6)
        pos, ev = self.ex.update_moonbag(pos, 0.9)
        self.assertFalse(pos.time_stop_shadow_fired)
        # Aged but in profit: ladder/trailing law owns it.
        pos = _pos(_stamp(6), highest_price_usd=1.3)
        pos, ev = self.ex.update_moonbag(pos, 1.2)
        self.assertFalse(pos.time_stop_shadow_fired)
        # Capital already recovered: free moonbag, never stagnant.
        pos = _pos(_stamp(6), capital_recovered=True, status="FREE_MOONBAG",
                   tokens_remaining=5.0, recovered_usd=10.0, rungs_fired=[2.0],
                   trailing_stop_usd=1.0)
        pos, ev = self.ex.update_moonbag(pos, 0.9)
        self.assertFalse(pos.time_stop_shadow_fired)

    def test_unknown_age_never_fires(self):
        pos = _pos("not-a-timestamp")
        pos, ev = self.ex.update_moonbag(pos, 0.9)
        self.assertFalse(pos.time_stop_shadow_fired)
        self.assertEqual(self.journal.rows, [])

    def test_non_finite_evidence_fields_sanitized(self):
        pos = _pos(_stamp(5))
        pos, ev = self.ex.update_moonbag(
            pos, 0.9, momentum_score=float("nan"), volume_5m_usd=float("inf"))
        self.assertEqual(ev["action"], "TIME_STOP_SHADOW")
        self.assertIsNone(ev["momentum_score"])
        self.assertIsNone(ev["volume_5m_usd"])

    def test_legacy_position_defaults_not_fired(self):
        # Stored positions predating Phase 5 load with defaults.
        pos = _pos(_stamp(5))
        self.assertFalse(pos.time_stop_shadow_fired)
        self.assertEqual(pos.time_stop_shadow_at, "")


class _FailingJournal:
    def log(self, event, data):
        raise OSError("disk full (simulated)")


class TestPhase5Hardening(unittest.TestCase):
    def setUp(self):
        self.journal = _FakeJournal()
        patcher = mock.patch.object(ex_mod, "journal", self.journal)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.ex = MoonbagSniperExecutor()

    def _shadow_rows(self):
        return [r for r in self.journal.rows
                if r[0] == "MOONBAG_TIME_STOP_SHADOW"]

    def test_invalid_highest_never_fires(self):
        # Highest is seeded at entry and only ratchets up: missing /
        # non-finite / non-positive / below-entry values are corrupt
        # state, not evidence the coin never progressed.
        for bad in (-5.0, float("nan"), float("inf"), 0.0, 0.5):
            with self.subTest(highest=bad):
                self.journal.rows.clear()
                pos = _pos(_stamp(5), highest_price_usd=bad)
                pos, ev = self.ex.update_moonbag(pos, 0.9)
                self.assertFalse(pos.time_stop_shadow_fired)
                self.assertEqual(self._shadow_rows(), [])

    def test_invalid_accounting_never_fires(self):
        cases = [
            {"initial_amount_usd": float("nan")},
            {"initial_amount_usd": float("inf")},
            {"initial_amount_usd": 0.0},
            {"initial_amount_usd": 10 ** 400},
            {"recovered_usd": float("nan")},
            {"recovered_usd": float("inf")},
            {"recovered_usd": -1.0},
            {"recovered_usd": 1.0},  # banked proceeds but no rung: inconsistent
            {"tokens_remaining": 11.0},  # more than ever held
            {"tokens_total": 0.0},
            {"tokens_total": float("nan")},
            {"tokens_remaining": float("inf")},
        ]
        for over in cases:
            with self.subTest(over=over):
                self.journal.rows.clear()
                pos = _pos(_stamp(5), **over)
                pos, ev = self.ex.update_moonbag(pos, 0.9)
                self.assertFalse(pos.time_stop_shadow_fired)
                self.assertEqual(self._shadow_rows(), [])

    def test_rung_fired_never_fires_even_if_highest_corrupt_low(self):
        pos = _pos(_stamp(6), highest_price_usd=1.1, rungs_fired=[2.0],
                   tokens_remaining=5.0, recovered_usd=9.0)
        pos, ev = self.ex.update_moonbag(pos, 0.9)
        self.assertFalse(pos.time_stop_shadow_fired)
        self.assertEqual(self._shadow_rows(), [])

    def test_date_only_entry_time_never_fires(self):
        # A bare date carries no time-of-day; assuming midnight could
        # overstate age by up to 24h and fire hours early.
        day = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d")
        pos = _pos(day)
        pos, ev = self.ex.update_moonbag(pos, 0.9)
        self.assertFalse(pos.time_stop_shadow_fired)
        self.assertEqual(self._shadow_rows(), [])

    def test_evidence_sanitizes_negative_volume_and_huge_ints(self):
        pos = _pos(_stamp(5))
        pos, ev = self.ex.update_moonbag(
            pos, 0.9, momentum_score=10 ** 400, volume_5m_usd=-123.0)
        self.assertEqual(ev["action"], "TIME_STOP_SHADOW")
        self.assertIsNone(ev["momentum_score"])
        self.assertIsNone(ev["volume_5m_usd"])

    def test_journal_failure_does_not_set_fired_flags(self):
        pos = _pos(_stamp(5))
        with mock.patch.object(ex_mod, "journal", _FailingJournal()):
            with self.assertRaises(OSError):
                self.ex.update_moonbag(pos, 0.9)
        self.assertFalse(pos.time_stop_shadow_fired)
        self.assertEqual(pos.time_stop_shadow_at, "")

    def test_deferred_shadow_journal_parks_event_without_logging(self):
        pos = _pos(_stamp(5))
        pos, ev = self.ex.update_moonbag(pos, 0.9, defer_shadow_journal=True)
        self.assertEqual(ev["action"], "TIME_STOP_SHADOW")
        self.assertEqual(self._shadow_rows(), [])
        self.assertIs(self.ex._pending_shadow_event, ev)
        self.assertTrue(pos.time_stop_shadow_fired)

    def test_bad_current_price_is_noop(self):
        # NaN comparisons must never reach the ladder (they read as
        # "not below the rung" and would sell tranches at NaN).
        for bad in (float("nan"), float("inf"), 0.0, -1.0, True, "abc"):
            with self.subTest(price=bad):
                self.journal.rows.clear()
                pos = _pos(_stamp(5))
                out, ev = self.ex.update_moonbag(pos, bad)
                self.assertIsNone(ev)
                self.assertEqual(out.current_price_usd, 1.0)
                self.assertEqual(out.highest_price_usd, 1.0)
                self.assertEqual(out.recovered_usd, 0.0)
                self.assertEqual(out.status, "ACTIVE")
                self.assertFalse(out.time_stop_shadow_fired)
                self.assertEqual(self.journal.rows, [])


if __name__ == "__main__":
    unittest.main()
