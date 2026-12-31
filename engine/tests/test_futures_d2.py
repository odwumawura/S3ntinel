"""D2 futures: unattended daemon-tick marking.

The daemon helper must accrue funding and liquidate crossed paper
positions without any manual /mark call, fetch snapshots only for
instruments with OPEN positions, throttle repeat marks, and fail
soft (never raise into the majors tick) on venue/state errors.
Everything upstream is mocked — no network, no tracked state files.
"""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from s3ntinel import daemon as daemon_mod
from s3ntinel.execution import futures, venues

T0 = 1_700_000_000.0
H8 = 8 * 3600.0


class _FakeJournal:
    def __init__(self, fail=False):
        self.rows = []
        self.fail = fail

    def log(self, event, data):
        if self.fail:
            raise OSError("disk full (simulated)")
        self.rows.append((event, data))


def _snap(price=100.0, funding_rate=0.001):
    return {"instrument": "BTC", "available": price is not None,
            "price_usd": price, "funding_rate": funding_rate,
            "funding_interval_hours": 8, "next_funding_at": None,
            "open_interest_usd": None, "spot_price_usd": None,
            "basis_bps": None,
            "sources": {"price": "okx", "funding": "okx",
                        "open_interest": None, "spot": None},
            "errors": [], "fetched_at": "2026-12-31T00:00:00Z"}


class TestDaemonFuturesMark(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "futures_state.json"
        self.journal = _FakeJournal()
        self._orig_last_mark = daemon_mod._FUTURES_LAST_MARK_AT
        daemon_mod._FUTURES_LAST_MARK_AT = 0.0
        patches = [
            mock.patch.object(futures, "_state_path", lambda: self.path),
            mock.patch.object(daemon_mod, "journal", self.journal),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(setattr, daemon_mod, "_FUTURES_LAST_MARK_AT",
                        self._orig_last_mark)

    def _open(self, **kw):
        base = dict(instrument="BTC", side="long", leverage=1.0,
                    margin_usd=100.0, price=100.0, now_ts=T0)
        base.update(kw)
        pos, _ = futures.open_position(**base)
        return pos

    def test_liquidates_crossed_position_unattended(self):
        self._open(leverage=3.0)
        with mock.patch.object(venues, "get_snapshot",
                               return_value=_snap(price=60.0, funding_rate=0.0)):
            summary = daemon_mod._tick_futures_paper(now_ts=T0 + 60)
        self.assertEqual(summary["open"], 1)
        self.assertEqual(summary["instruments"], ["BTC"])
        self.assertEqual(summary["liquidations"], 1)
        self.assertEqual(len(self.journal.rows), 1)
        event, data = self.journal.rows[0]
        self.assertEqual(event, "FUTURES_CLOSED")
        self.assertTrue(data["liquidation"])
        self.assertTrue(data["futures_paper"])
        pos = futures.get_futures_state()["positions"][0]
        self.assertEqual(pos["status"], "LIQUIDATED")

    def test_accrues_funding_unattended(self):
        self._open(margin_usd=1000.0, leverage=1.0)  # notional 1000
        with mock.patch.object(venues, "get_snapshot",
                               return_value=_snap(price=100.0, funding_rate=0.001)):
            summary = daemon_mod._tick_futures_paper(now_ts=T0 + H8 + 1)
        self.assertEqual(summary["liquidations"], 0)
        self.assertEqual(self.journal.rows, [])
        pos = futures.get_futures_state()["positions"][0]
        self.assertEqual(pos["status"], "OPEN")
        self.assertAlmostEqual(pos["funding_usd"], -1.0)  # long pays
        self.assertEqual(pos["last_accrual_ts"], T0 + H8)

    def test_no_open_positions_never_fetches(self):
        calls = []
        with mock.patch.object(venues, "get_snapshot",
                               side_effect=lambda inst: calls.append(inst)):
            summary = daemon_mod._tick_futures_paper(now_ts=T0)
        self.assertEqual(calls, [])
        self.assertEqual(summary["open"], 0)
        self.assertEqual(summary["liquidations"], 0)
        self.assertFalse(summary["throttled"])

    def test_unavailable_snapshot_leaves_position_untouched(self):
        self._open()
        with mock.patch.object(venues, "get_snapshot",
                               return_value=_snap(price=None, funding_rate=None)):
            summary = daemon_mod._tick_futures_paper(now_ts=T0 + 100 * H8)
        self.assertEqual(summary["liquidations"], 0)
        self.assertEqual(self.journal.rows, [])
        pos = futures.get_futures_state()["positions"][0]
        self.assertEqual(pos["status"], "OPEN")
        self.assertEqual(pos["funding_usd"], 0.0)

    def test_snapshot_failure_is_fail_soft(self):
        self._open()
        with mock.patch.object(venues, "get_snapshot",
                               side_effect=RuntimeError("venue down")):
            summary = daemon_mod._tick_futures_paper(now_ts=T0 + 60)  # no raise
        self.assertEqual(summary["snapshot_failures"], 1)
        self.assertEqual(summary["liquidations"], 0)
        self.assertEqual(self.journal.rows, [])
        pos = futures.get_futures_state()["positions"][0]
        self.assertEqual(pos["status"], "OPEN")

    def test_marks_are_throttled(self):
        self._open()
        calls = []

        def fake_snapshot(inst):
            calls.append(inst)
            return _snap(price=100.0, funding_rate=0.0)

        with mock.patch.object(venues, "get_snapshot", side_effect=fake_snapshot):
            first = daemon_mod._tick_futures_paper(now_ts=T0 + 60)
            second = daemon_mod._tick_futures_paper(now_ts=T0 + 120)
            third = daemon_mod._tick_futures_paper(
                now_ts=T0 + 60 + daemon_mod.FUTURES_MARK_MIN_INTERVAL_SECONDS)
        self.assertFalse(first["throttled"])
        self.assertTrue(second["throttled"])
        self.assertFalse(third["throttled"])
        self.assertEqual(calls, ["BTC", "BTC"])

    def test_invalid_now_rejected_without_stamp_or_fetch(self):
        # A NaN/garbage clock must not poison the throttle stamp
        # (NaN comparisons would disable throttling forever) or
        # reach the mark math. Rejected cleanly, every time.
        self._open(leverage=3.0)
        calls = []

        def fake_snapshot(inst):
            calls.append(inst)
            return _snap(price=60.0, funding_rate=0.0)

        with mock.patch.object(venues, "get_snapshot", side_effect=fake_snapshot):
            for bad in (float("nan"), float("inf"), "abc", True):
                with self.subTest(now_ts=bad):
                    daemon_mod._FUTURES_LAST_MARK_AT = 0.0
                    calls.clear()
                    summary = daemon_mod._tick_futures_paper(now_ts=bad)
                    self.assertEqual(summary["error_type"], "ValueError")
                    self.assertEqual(calls, [])
                    self.assertEqual(daemon_mod._FUTURES_LAST_MARK_AT, 0.0)
            # A valid call right after still marks normally.
            summary = daemon_mod._tick_futures_paper(now_ts=T0 + 60)
            self.assertEqual(summary["liquidations"], 1)
            self.assertEqual(calls, ["BTC"])

    def test_non_dict_snapshot_counts_as_failure(self):
        self._open()
        with mock.patch.object(venues, "get_snapshot",
                               return_value="junk-not-a-dict"):
            summary = daemon_mod._tick_futures_paper(now_ts=T0 + 60)  # no raise
        self.assertEqual(summary["snapshot_failures"], 1)
        self.assertNotIn("error_type", summary)
        self.assertEqual(summary["liquidations"], 0)
        self.assertEqual(self.journal.rows, [])
        pos = futures.get_futures_state()["positions"][0]
        self.assertEqual(pos["status"], "OPEN")

    def test_journal_failure_isolated_after_state_apply(self):
        self._open(leverage=3.0)
        failing = _FakeJournal(fail=True)
        with mock.patch.object(daemon_mod, "journal", failing), \
             mock.patch.object(venues, "get_snapshot",
                               return_value=_snap(price=60.0, funding_rate=0.0)):
            summary = daemon_mod._tick_futures_paper(now_ts=T0 + 60)  # no raise
        self.assertEqual(summary["liquidations"], 1)
        self.assertEqual(summary["journal_failures"], 1)
        pos = futures.get_futures_state()["positions"][0]
        self.assertEqual(pos["status"], "LIQUIDATED")

    def test_state_load_failure_is_fail_soft(self):
        self._open()
        with mock.patch.object(futures, "get_futures_state",
                               side_effect=RuntimeError("state corrupt")):
            summary = daemon_mod._tick_futures_paper(now_ts=T0 + 60)  # no raise
        self.assertEqual(summary["error_type"], "RuntimeError")
        self.assertEqual(self.journal.rows, [])

    def test_mark_failure_is_fail_soft(self):
        self._open()
        with mock.patch.object(futures, "mark_positions",
                               side_effect=RuntimeError("mark boom")), \
             mock.patch.object(venues, "get_snapshot",
                               return_value=_snap(price=60.0, funding_rate=0.0)):
            summary = daemon_mod._tick_futures_paper(now_ts=T0 + 60)  # no raise
        self.assertEqual(summary["error_type"], "RuntimeError")
        self.assertEqual(self.journal.rows, [])
        pos = futures.get_futures_state()["positions"][0]
        self.assertEqual(pos["status"], "OPEN")


if __name__ == "__main__":
    unittest.main()
