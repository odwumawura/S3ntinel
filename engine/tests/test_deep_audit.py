"""Deep-audit regressions (owner: 'what else??? please investigate').

Reproduced before fixing (see /tmp repro output in PR):
- Notifications inbox silently dropped MEME_AUTO_ENTRY (Autonomous
  + season auto meme trades), FUTURES_OPENED/CLOSED and funding
  carry events — only manual snipes surfaced.
- Chat context lacked listing recent candidates/paper counts,
  majors_tick timing, price alerts, enabled types, season state
  and notification unread count; recent_activity blanked symbols
  for futures (instrument) and snipe (token) journal rows.
- Journal summary mixing was investigated and is CLEAR by design
  (POSITION_CLOSED majors rows only) — pinned here so it stays so.
"""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from s3ntinel import api
from s3ntinel.execution.journal import summarize_journal
from s3ntinel.execution.notifications import (
    build_notifications, notification_id)
from s3ntinel.execution.price_alerts import PriceAlertStore

STATE = {
    "wallet_balance": 100.0, "kill_switch": False,
    "execution_mode": "paper", "operating_mode": "autonomous",
    "active_positions": [], "pending_signal": None,
    "active_moonbag": None,
}

FAKE_WATCH = {
    "enabled": True, "phase": "WATCHING", "venues": ["binance"],
    "candidate_counts": {"detected": 171},
    "recent_candidates": [{"symbol": "TESTLIST", "venue": "binance",
                           "title": "x" * 200, "ts": 1767000000.0,
                           "event": "DETECTED", "secret": "drop-me"}],
    "paper_positions": {"open": 2, "closed": 0},
}
FAKE_TICK = {"last_success_at": "2026-12-31T11:00:00+00:00",
             "interval_seconds": 300, "consecutive_errors": 0,
             "last_error_type": None, "cycles_completed": 31,
             "started_at": "drop-me"}


def _entry(ts, event, data):
    return {"timestamp": ts, "event": event, "data": data}


class TestNotificationCoverage(unittest.TestCase):
    def _kinds(self, entries):
        return [n["kind"] for n in build_notifications(entries, set(),
                                                       limit=100)]

    def test_auto_meme_entries_surface(self):
        entries = [
            _entry("t1", "MEME_AUTO_ENTRY",
                   {"symbol": "AUTO", "size_usd": 10.0,
                    "entry_price": 0.5, "approval_source": "AUTO_LIMITED"}),
            _entry("t2", "MEME_AUTO_ENTRY",
                   {"symbol": "SEASONC", "size_usd": 10.0,
                    "entry_price": 0.5, "approval_source": "SEASON_AUTO"}),
        ]
        out = build_notifications(entries, set())
        self.assertEqual([n["kind"] for n in out],
                         ["MEME_AUTO_ENTRY", "MEME_AUTO_ENTRY"])
        titles = " ".join(n["title"] for n in out)
        self.assertIn("Season meme trade opened", titles)
        self.assertIn("automatically", titles)

    def test_futures_and_carry_surface(self):
        entries = [
            _entry("t1", "FUTURES_OPENED",
                   {"instrument": "BTC", "side": "long", "leverage": 2.0,
                    "margin_usd": 100.0, "entry_price": 90000.0}),
            _entry("t2", "FUTURES_CLOSED",
                   {"instrument": "BTC", "net_pnl_usd": -12.5,
                    "liquidation": True}),
            _entry("t3", "FUNDING_CARRY_OPENED",
                   {"symbol": "ETHUSDT", "capital_deployed": 500.0,
                    "annualized_rate": "12.5%"}),
            _entry("t4", "FUNDING_PAYMENT_COLLECTED",
                   {"symbol": "ETHUSDT", "payout_usd": 1.25,
                    "total_collected_usd": 3.75, "payout_number": 3}),
        ]
        kinds = self._kinds(entries)
        for ev in ("FUTURES_OPENED", "FUTURES_CLOSED",
                   "FUNDING_CARRY_OPENED", "FUNDING_PAYMENT_COLLECTED"):
            self.assertIn(ev, kinds)
        closed = [n for n in build_notifications(entries, set())
                  if n["kind"] == "FUTURES_CLOSED"][0]
        self.assertIn("liquidated", closed["title"])

    def test_executor_snipe_event_not_double_notified(self):
        # MEME_SNIPE_ENTERED is logged by the executor on EVERY lane;
        # each lane logs its own richer event too. Mapping it would
        # double-notify every meme trade — pinned absent by design.
        entries = [_entry("t1", "MEME_SNIPE_ENTERED",
                          {"token": "TESTC", "size_usd": 10.0,
                           "entry_price": 0.5})]
        self.assertEqual(self._kinds(entries), [])


class TestJournalSummaryCleared(unittest.TestCase):
    def test_summary_counts_majors_closes_only(self):
        mixed = [
            {"event": "POSITION_CLOSED", "data": {"pnl_usd": 5.0}},
            {"event": "MOONBAG_EXITED", "data": {"net_profit_usd": 1000.0}},
            {"event": "FUTURES_CLOSED", "futures_paper": True,
             "data": {"net_pnl_usd": 500.0}},
            {"event": "POSITION_CLOSED", "season": True,
             "data": {"pnl_usd": 777.0}},
            {"event": "POSITION_CLOSED", "shadow_sleeve": True,
             "data": {"pnl_usd": 888.0}},
        ]
        s = summarize_journal(mixed)
        self.assertEqual(s["closed_trades"], 1)
        self.assertEqual(s["expectancy_usd"], 5.0)
        self.assertEqual(s["total_pnl_usd"], 5.0)


class TestChatContextDeepSlices(unittest.TestCase):
    def _run_ctx(self, **patches):
        patchers = [
            mock.patch.object(api, "get_engine_state",
                              return_value=copy.deepcopy(STATE)),
            mock.patch("s3ntinel.modes.listing.watcher.get_watch_status",
                       return_value=copy.deepcopy(FAKE_WATCH)),
            mock.patch("s3ntinel.daemon.get_tick_status",
                       return_value=copy.deepcopy(FAKE_TICK)),
            mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                       return_value=([], 0)),
        ]
        for p in patchers + list(patches.get("extra", [])):
            p.start()
            self.addCleanup(p.stop)
        if "tick_side_effect" in patches:
            pass  # handled by caller-supplied extra patchers
        return api._chat_context()

    def test_listing_slice_has_recent_and_paper(self):
        ctx = self._run_ctx()
        lw = ctx["listing_watch"]
        self.assertEqual(lw["candidate_counts"]["detected"], 171)
        self.assertEqual(len(lw["recent_candidates"]), 1)
        rc = lw["recent_candidates"][0]
        self.assertEqual(rc["symbol"], "TESTLIST")
        self.assertEqual(len(rc["title"]), 120)  # truncated
        self.assertNotIn("secret", rc)
        self.assertEqual(lw["paper_positions"], {"open": 2, "closed": 0})

    def test_majors_tick_slice_allowlisted(self):
        ctx = self._run_ctx()
        tick = ctx["majors_tick"]
        self.assertEqual(tick["last_success_at"],
                         "2026-12-31T11:00:00+00:00")
        self.assertEqual(tick["cycles_completed"], 31)
        self.assertNotIn("started_at", tick)

    def test_majors_tick_failsoft(self):
        ctx = self._run_ctx(extra=[
            mock.patch("s3ntinel.daemon.get_tick_status",
                       side_effect=RuntimeError("daemon gone"))])
        self.assertIsNone(ctx["majors_tick"])
        self.assertIsNotNone(ctx["listing_watch"])  # others intact

    def test_price_alerts_slice_from_real_store(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "price_alerts.json"
            store = PriceAlertStore(path)
            store.create("BTCUSDT", "above", 100000)
            store.create("ETHUSDT", "below", 2000)
            rows = json.loads(path.read_text(encoding="utf-8"))
            rows[1]["status"] = "fired"
            path.write_text(json.dumps(rows), encoding="utf-8")
            with mock.patch.object(api, "_ALERTS_PATH", path):
                ctx = self._run_ctx()
            alerts = ctx["price_alerts"]
            self.assertEqual(len(alerts["active"]), 1)
            self.assertEqual(alerts["active"][0]["symbol"], "BTCUSDT")
            self.assertEqual(alerts["active"][0]["threshold"], 100000)
            self.assertEqual(alerts["fired_count"], 1)

    def test_enabled_types_and_season_slices(self):
        ctx = self._run_ctx(extra=[
            mock.patch(
                "s3ntinel.execution.operating_mode.get_enabled_types",
                return_value={"major": True, "meme": False}),
            mock.patch(
                "s3ntinel.execution.season.get_season_state",
                return_value={"active": True, "day": 3,
                              "days_remaining": 28, "verdicts": "drop"}),
        ])
        self.assertEqual(ctx["enabled_types"],
                         {"major": True, "meme": False})
        self.assertEqual(ctx["season"],
                         {"active": True, "day": 3, "days_remaining": 28})

    def test_notifications_unread_and_activity_symbol_fallback(self):
        entries = [
            _entry("t1", "POSITION_OPENED", {"symbol": "ETHUSDT"}),
            _entry("t2", "MOONBAG_SNIPE_OPENED", {"amount_usd": 10.0}),
            _entry("t3", "FUTURES_OPENED",
                   {"instrument": "BTC", "side": "long"}),
        ]
        with tempfile.TemporaryDirectory() as d:
            reads_path = Path(d) / "notification_reads.json"
            reads_path.write_text(
                json.dumps([notification_id(entries[0], 0)]),
                encoding="utf-8")
            ctx = self._run_ctx(extra=[
                mock.patch.object(api, "_NOTIF_READS_PATH", reads_path),
                mock.patch(
                    "s3ntinel.modes.sniper.gate.read_journal_entries",
                    return_value=(entries, 0)),
            ])
        # 3 mapped events, 1 pre-read -> 2 unread.
        self.assertEqual(ctx["notifications_unread"], 2)
        # Futures rows carry instrument, not symbol — must not blank.
        self.assertEqual(ctx["recent_activity"][-1]["symbol"], "BTC")
        self.assertEqual(ctx["recent_activity"][0]["symbol"], "ETHUSDT")


if __name__ == "__main__":
    unittest.main()
