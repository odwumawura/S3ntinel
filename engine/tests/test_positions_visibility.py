"""Open paper positions must be visible everywhere (owner bugfix).

Owner report 2026-12-31: opened a meme coin paper trade, then the
Autonomous chat answered "You have no open positions right now."
Root cause (reproduced before the fix): _chat_context() — the ONLY
facts the chat LLM may use — carried majors `active_positions` only.
The meme moonbag lives in engine state as `active_moonbag` and was
never surfaced to chat, /api/status consumers, or any dashboard
surface. Same blind spot applied to listing-watch paper positions
and futures paper positions. These tests pin the fix.
"""
import copy
import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import HTTPServer
from unittest import mock

from s3ntinel import api

MOONBAG = {
    "token_address": "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",
    "name": "Test Coin", "symbol": "TESTC",
    "entry_price_usd": 0.00042, "current_price_usd": 0.00051,
    "initial_amount_usd": 10.0, "tokens_total": 23809.0,
    "tokens_remaining": 23809.0, "capital_recovered": False,
    "highest_price_usd": 0.00051, "trailing_stop_usd": 0.000408,
    "entry_time": "2026-12-31T11:20:00+00:00", "status": "ACTIVE",
    "recovered_usd": 0.0, "watch_wallet": "SECRET-WALLET",
}

LISTING_ROW = {
    "candidate_id": "binance:abc123", "venue": "binance", "symbol": "XYZ",
    "mint": "MintXYZ", "effective_entry_price": 1.25, "stake_usd": 10.0,
    "entry_ts": 1767000000.0, "state": "open", "exit_reason": None,
}
FUTURES_OPEN = {
    "instrument": "BTC", "side": "long", "leverage": 2.0,
    "margin_usd": 100.0, "entry_price": 90000.0, "status": "OPEN",
    "liquidation_price": 45000.0,
}
FUTURES_CLOSED = {**FUTURES_OPEN, "instrument": "ETH", "status": "CLOSED"}


def _state(moonbag_status="ACTIVE", majors=()):
    st = {
        "wallet_balance": 100.0, "kill_switch": False,
        "execution_mode": "paper", "operating_mode": "autonomous",
        "active_positions": list(majors), "pending_signal": None,
        "active_moonbag": None,
    }
    if moonbag_status is not None:
        mb = copy.deepcopy(MOONBAG)
        mb["status"] = moonbag_status
        st["active_moonbag"] = mb
    return st


class _FakeTracker:
    rows = []

    def open_positions(self):
        return list(type(self).rows)


def _patch_stores(test, listing_rows=(), futures_rows=(),
                  listing_exc=None, futures_exc=None):
    if listing_exc is not None:
        p = mock.patch("s3ntinel.modes.listing.paper.PaperTracker",
                       side_effect=listing_exc)
    else:
        _FakeTracker.rows = list(listing_rows)
        p = mock.patch("s3ntinel.modes.listing.paper.PaperTracker",
                       return_value=_FakeTracker())
    p.start()
    test.addCleanup(p.stop)
    if futures_exc is not None:
        p2 = mock.patch("s3ntinel.execution.futures.get_futures_state",
                        side_effect=futures_exc)
    else:
        p2 = mock.patch(
            "s3ntinel.execution.futures.get_futures_state",
            return_value={"positions": list(futures_rows)})
    p2.start()
    test.addCleanup(p2.stop)


class TestChatContextPositions(unittest.TestCase):
    def _ctx(self, state):
        with mock.patch.object(api, "get_engine_state",
                               return_value=copy.deepcopy(state)):
            return api._chat_context()

    def test_active_moonbag_is_surfaced_sliced(self):
        _patch_stores(self)
        ctx = self._ctx(_state())
        meme = ctx["open_meme_position"]
        self.assertIsNotNone(meme)
        self.assertEqual(meme["symbol"], "TESTC")
        self.assertEqual(meme["status"], "ACTIVE")
        self.assertEqual(meme["token_address"], MOONBAG["token_address"])
        self.assertEqual(meme["initial_amount_usd"], 10.0)
        # Legacy fixture predates Phase 5: shadow fields surface the
        # dataclass defaults, never None.
        self.assertIs(meme["time_stop_shadow_fired"], False)
        self.assertEqual(meme["time_stop_shadow_at"], "")
        # Allowlist only: worker-internal fields must not leak.
        self.assertNotIn("watch_wallet", meme)
        self.assertEqual(ctx["open_positions"], [])

    def test_free_moonbag_counts_open_closed_does_not(self):
        _patch_stores(self)
        self.assertIsNotNone(
            self._ctx(_state("FREE_MOONBAG"))["open_meme_position"])
        self.assertIsNone(
            self._ctx(_state("CLOSED"))["open_meme_position"])
        self.assertIsNone(
            self._ctx(_state(None))["open_meme_position"])

    def test_corrupt_moonbag_shapes_read_as_none(self):
        _patch_stores(self)
        for junk in ("junk", ["x"], 42, {"status": ""}, {"symbol": "X"}):
            st = _state(None)
            st["active_moonbag"] = junk
            self.assertIsNone(self._ctx(st)["open_meme_position"], junk)

    def test_listing_and_futures_sliced_and_filtered(self):
        _patch_stores(self, listing_rows=[LISTING_ROW],
                      futures_rows=[FUTURES_OPEN, FUTURES_CLOSED])
        ctx = self._ctx(_state())
        listing = ctx["open_listing_paper_positions"]
        self.assertEqual(len(listing), 1)
        self.assertEqual(listing[0]["symbol"], "XYZ")
        self.assertNotIn("exit_reason", listing[0])
        futures = ctx["open_futures_paper_positions"]
        self.assertEqual(len(futures), 1)  # CLOSED filtered out
        self.assertEqual(futures[0]["instrument"], "BTC")
        self.assertNotIn("liquidation_price", futures[0])

    def test_failsoft_per_source(self):
        _patch_stores(self, listing_exc=RuntimeError("boom"),
                      futures_exc=RuntimeError("boom2"))
        ctx = self._ctx(_state(majors=[{"symbol": "BTCUSDT",
                                         "size_usd": 50.0}]))
        self.assertEqual(ctx["open_listing_paper_positions"], [])
        self.assertEqual(ctx["open_futures_paper_positions"], [])
        # Meme + majors survive the other sources' failures.
        self.assertEqual(ctx["open_meme_position"]["symbol"], "TESTC")
        self.assertEqual(len(ctx["open_positions"]), 1)


class TestStatusPayloadPositions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()

    def _get_status(self, state):
        with mock.patch.object(api, "get_engine_state",
                               return_value=copy.deepcopy(state)):
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}/api/status") as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_status_carries_all_open_position_kinds(self):
        _patch_stores(self, listing_rows=[LISTING_ROW],
                      futures_rows=[FUTURES_OPEN])
        status, body = self._get_status(_state())
        self.assertEqual(status, 200)
        self.assertEqual(body["meme_position"]["symbol"], "TESTC")
        self.assertEqual(len(body["listing_paper_positions"]), 1)
        self.assertEqual(body["futures_paper_positions"][0]["side"], "long")

    def test_status_closed_moonbag_is_null_not_open(self):
        _patch_stores(self)
        status, body = self._get_status(_state("CLOSED"))
        self.assertEqual(status, 200)
        self.assertIn("meme_position", body)
        self.assertIsNone(body["meme_position"])

    def test_status_failsoft_when_a_store_raises(self):
        _patch_stores(self, listing_exc=RuntimeError("boom"))
        status, body = self._get_status(_state())
        self.assertEqual(status, 200)
        self.assertEqual(body["listing_paper_positions"], [])
        self.assertEqual(body["meme_position"]["symbol"], "TESTC")


if __name__ == "__main__":
    unittest.main()
