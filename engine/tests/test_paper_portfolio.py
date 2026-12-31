"""Spot paper funds must deduct open stakes and land realized meme
PnL (owner bugfix 2026-12-31: "the 100$ never deducts... the money
is still the same").

Root cause: the stored wallet_balance only moved on majors closes.
Meme entries reserved nothing and meme exits never credited the
wallet, so the dashboard sat on a flat $100 through winning and
losing moonbag trades alike. _paper_portfolio derives at-cost
equity (stored wallet incl. realized majors + realized meme PnL
from the journal) and cash (equity minus open majors sizes and the
open moonbag's stake still at risk). Listing/futures/shadow
simulators keep separate ledgers and never deduct here.
"""
import copy
import json
import threading
import unittest
import urllib.request
from http.server import HTTPServer
from unittest import mock

from s3ntinel import api

MOONBAG = {
    "symbol": "TESTC", "name": "Test Coin", "token_address": "Mint123",
    "status": "ACTIVE", "entry_price_usd": 0.001, "current_price_usd": 0.0012,
    "initial_amount_usd": 10.0, "tokens_total": 10000.0,
    "tokens_remaining": 10000.0, "recovered_usd": 0.0,
    "capital_recovered": False, "trailing_stop_usd": 0.00075,
    "entry_time": "2026-12-31T11:20:00+00:00",
}


def _state(**over):
    st = {
        "wallet_balance": 100.0, "kill_switch": False,
        "execution_mode": "paper", "operating_mode": "autonomous",
        "active_positions": [], "active_position": None,
        "pending_signal": None, "active_moonbag": None,
    }
    st.update(over)
    return st


def _exit(pnl, symbol="OLD", **extra):
    row = {
        "timestamp": "2026-12-31T10:00:00+00:00", "event": "MOONBAG_EXITED",
        "data": {"symbol": symbol, "net_profit_usd": pnl,
                 "entry_price_usd": 0.001, "exit_price_usd": 0.0009},
    }
    row.update(extra)
    return row


class TestPaperPortfolio(unittest.TestCase):
    def _pf(self, state, entries=(), exc=None):
        if exc is not None:
            ctx = mock.patch(
                "s3ntinel.modes.sniper.gate.read_journal_entries",
                side_effect=exc)
        else:
            ctx = mock.patch(
                "s3ntinel.modes.sniper.gate.read_journal_entries",
                return_value=(list(entries), 0))
        with ctx:
            return api._paper_portfolio(copy.deepcopy(state))

    def test_open_meme_stake_deducts_from_cash(self):
        pf = self._pf(_state(active_moonbag=copy.deepcopy(MOONBAG)))
        self.assertTrue(pf["available"])
        self.assertEqual(pf["realized_meme_pnl_usd"], 0.0)
        self.assertEqual(pf["equity_usd"], 100.0)
        self.assertEqual(pf["deployed_meme_usd"], 10.0)
        self.assertEqual(pf["cash_usd"], 90.0)

    def test_closed_meme_loss_lands_in_equity_and_cash(self):
        pf = self._pf(_state(), entries=[_exit(-3.25)])
        self.assertEqual(pf["realized_meme_pnl_usd"], -3.25)
        self.assertEqual(pf["equity_usd"], 96.75)
        self.assertEqual(pf["cash_usd"], 96.75)

    def test_banked_tranche_proceeds_unreserve_stake(self):
        mb = copy.deepcopy(MOONBAG)
        mb["recovered_usd"] = 9.8
        mb["status"] = "FREE_MOONBAG"
        pf = self._pf(_state(active_moonbag=mb))
        self.assertEqual(pf["deployed_meme_usd"], 0.2)
        self.assertEqual(pf["cash_usd"], 99.8)
        # Over-recovered (gap straight past 2x): deployment floors at 0.
        mb["recovered_usd"] = 14.7
        pf = self._pf(_state(active_moonbag=mb))
        self.assertEqual(pf["deployed_meme_usd"], 0.0)
        self.assertEqual(pf["cash_usd"], 104.7)

    def test_open_majors_size_deducts_without_double_counting_majors(self):
        # Stored wallet already carries realized majors PnL (+6.75);
        # the journal's POSITION_CLOSED must NOT be added a second time.
        st = _state(wallet_balance=106.75,
                    active_positions=[{"symbol": "BTCUSDT", "size_usd": 25.0}])
        entries = [{"timestamp": "2026-12-31T09:00:00+00:00",
                    "event": "POSITION_CLOSED",
                    "data": {"symbol": "BTCUSDT", "pnl_usd": 6.75}}]
        pf = self._pf(st, entries=entries)
        self.assertEqual(pf["equity_usd"], 106.75)
        self.assertEqual(pf["deployed_majors_usd"], 25.0)
        self.assertEqual(pf["cash_usd"], 81.75)

    def test_season_and_shadow_exits_never_touch_cash(self):
        entries = [
            _exit(-50.0, season=True),
            _exit(-40.0, shadow_sleeve="bonding-curve"),
            _exit(-30.0, futures_paper=True),
            _exit(2.5),
        ]
        pf = self._pf(_state(), entries=entries)
        self.assertEqual(pf["realized_meme_pnl_usd"], 2.5)
        self.assertEqual(pf["equity_usd"], 102.5)

    def test_journal_failure_still_deducts_open_stake(self):
        pf = self._pf(_state(active_moonbag=copy.deepcopy(MOONBAG)),
                      exc=RuntimeError("journal gone"))
        self.assertFalse(pf["available"])
        self.assertIsNone(pf["realized_meme_pnl_usd"])
        self.assertEqual(pf["equity_usd"], 100.0)
        self.assertEqual(pf["cash_usd"], 90.0)

    def test_corrupt_state_shapes_fail_soft(self):
        st = _state(wallet_balance="junk", active_positions="junk",
                    active_position={"symbol": "ETHUSDT", "size_usd": 5.0})
        pf = self._pf(st)
        self.assertEqual(pf["stored_wallet_usd"], 100.0)
        self.assertEqual(pf["deployed_majors_usd"], 5.0)
        self.assertEqual(pf["cash_usd"], 95.0)


class TestStatusCarriesPortfolio(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def test_status_wallet_is_equity_and_cash_deducts(self):
        state = _state(active_moonbag=copy.deepcopy(MOONBAG))
        with mock.patch.object(api, "get_engine_state",
                               return_value=copy.deepcopy(state)), \
             mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                        return_value=([_exit(-3.25)], 0)):
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}/api/status",
                    timeout=5) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(body["wallet_balance"], 96.75)
        pf = body["paper_portfolio"]
        self.assertEqual(pf["realized_meme_pnl_usd"], -3.25)
        self.assertEqual(pf["deployed_meme_usd"], 10.0)
        self.assertEqual(pf["cash_usd"], 86.75)
        # The open moonbag slice now carries outcome fields.
        self.assertEqual(body["meme_position"]["tokens_total"], 10000.0)


if __name__ == "__main__":
    unittest.main()
