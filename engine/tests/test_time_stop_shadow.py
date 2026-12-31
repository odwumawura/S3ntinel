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


if __name__ == "__main__":
    unittest.main()
