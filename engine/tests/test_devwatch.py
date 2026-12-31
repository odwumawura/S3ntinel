"""C4 dev-sell watch (vision §13.4): probes holder fields,
executor watch assignment, pure detection, worker advisory flow,
and the observation tally. No network — Helius is faked at the
fetch seam and env-gated in every case."""
from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from s3ntinel.modes.sniper import devwatch
from s3ntinel.modes.sniper.devwatch import (
    advisory_stats, detect_dev_sells, sell_key)


WALLET = "WATCHWALLET111111111111111111111111111"
MINT = "TOKENMINT11111111111111111111111111111"
SINCE = 1_700_000_100.0


def _tx(type_="SWAP", ts=SINCE + 10, sender=WALLET, mint=MINT,
        sig="SIG1", amount=500.0, error=None):
    tx = {
        "signature": sig, "timestamp": ts, "type": type_,
        "tokenTransfers": [{"mint": mint, "fromUserAccount": sender,
                            "toUserAccount": "BUYER22", "tokenAmount": amount}],
    }
    if error:
        tx["transactionError"] = error
    return tx


class TestDetection(unittest.TestCase):
    def test_outgoing_swap_counts(self):
        sells = detect_dev_sells([_tx()], WALLET, MINT, SINCE)
        self.assertEqual(len(sells), 1)
        self.assertEqual(sells[0]["signature"], "SIG1")
        self.assertEqual(sells[0]["amount"], 500.0)

    def test_incoming_transfer_not_a_sell(self):
        sells = detect_dev_sells([_tx(type_="TRANSFER", sender="SOMEONEELSE")],
                                 WALLET, MINT, SINCE)
        self.assertEqual(sells, [])

    def test_outgoing_transfer_counts(self):
        sells = detect_dev_sells([_tx(type_="TRANSFER")], WALLET, MINT, SINCE)
        self.assertEqual(len(sells), 1)

    def test_before_entry_excluded(self):
        sells = detect_dev_sells([_tx(ts=SINCE - 1)], WALLET, MINT, SINCE)
        self.assertEqual(sells, [])

    def test_failed_tx_excluded(self):
        sells = detect_dev_sells([_tx(error={"err": "x"})], WALLET, MINT, SINCE)
        self.assertEqual(sells, [])

    def test_other_mint_ignored(self):
        sells = detect_dev_sells([_tx(mint="OTHER")], WALLET, MINT, SINCE)
        self.assertEqual(sells, [])

    def test_other_types_ignored(self):
        sells = detect_dev_sells([_tx(type_="NFT_SALE")], WALLET, MINT, SINCE)
        self.assertEqual(sells, [])

    def test_garbage_rows_skipped(self):
        out = detect_dev_sells([None, "x", {}, {"type": "SWAP"},
                                {"type": "SWAP", "timestamp": "bad"}], WALLET, MINT, SINCE)
        self.assertEqual(out, [])

    def test_sell_key_prefers_signature(self):
        self.assertEqual(sell_key({"signature": "ABC", "timestamp": 1,
                                   "type": "SWAP", "amount": 2}), "ABC")
        self.assertEqual(sell_key({"timestamp": 1, "type": "SWAP",
                                   "amount": 2}), "1:SWAP:2")


class TestFetchGating(unittest.TestCase):
    def test_no_key_inert(self):
        with patch.dict(os.environ, {"HELIUS_API_KEY": ""}, clear=False):
            txs, err = devwatch.fetch_wallet_transactions(WALLET)
            self.assertEqual(txs, [])
            self.assertEqual(err, "helius_not_configured")
            self.assertFalse(devwatch.helius_enabled())

    def test_key_enables(self):
        with patch.dict(os.environ, {"HELIUS_API_KEY": "KEY"}, clear=False):
            self.assertTrue(devwatch.helius_enabled())

    def test_http_error_is_unknown_not_crash(self):
        import urllib.error
        with patch("s3ntinel.modes.sniper.devwatch.urllib.request.urlopen",
                   side_effect=urllib.error.HTTPError("https://x", 429, "rate", {}, None)):
            txs, err = devwatch.fetch_wallet_transactions(WALLET, api_key="K")
            self.assertEqual(txs, [])
            self.assertIn("429", err)


class TestProbeHolderFields(unittest.TestCase):
    def test_top_and_insider_addresses_surfaced(self):
        from s3ntinel.modes.sniper.probes import parse_rugcheck_probes as parse_rugcheck_holdings
        data = {
            "creator": "CREATORWALLET",
            "topHolders": [
                {"owner": "BIGWALLET", "pct": 40.0},
                {"owner": "INSIDERW", "pct": 12.0, "insider": True},
                {"owner": "CREATORWALLET", "pct": 5.0},
            ],
        }
        out = parse_rugcheck_holdings(data)
        self.assertEqual(out["top_holder_address"], "BIGWALLET")
        self.assertEqual(out["insider_address"], "INSIDERW")
        self.assertEqual(out["creator_address"], "CREATORWALLET")


class TestWatchAssignment(unittest.TestCase):
    def _report(self, **kw):
        base = dict(chain="solana",
                    creator_address=None, creator_holdings_pct=None,
                    insider_address=None, top_holder_address=None,
                    liquidity_usd=50_000.0, price_usd=0.1,
                    risk_score=10, is_honeypot=False,
                    address=MINT, symbol="TKN",
                    name="Tok", dex_id="raydium")
        base.update(kw)
        base["to_dict"] = lambda: {"symbol": base["symbol"]}
        return SimpleNamespace(**base)

    def _prep(self, report):
        from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor
        ex = MoonbagSniperExecutor(real_quotes=False)
        with patch("s3ntinel.modes.sniper.executor.scan_onchain_token",
                   return_value=report):
            return ex.prepare_snipe(MINT, 10.0)

    def test_creator_priority(self):
        p = self._prep(self._report(
            creator_address="CREATORW", creator_holdings_pct=5.0,
            insider_address="INSIDERW", top_holder_address="BIGW"))
        self.assertEqual(p["watch_wallet"], "CREATORW")
        self.assertEqual(p["watch_reason"], "creator")

    def test_insider_when_creator_sold_out(self):
        p = self._prep(self._report(
            creator_address="CREATORW", creator_holdings_pct=0.0,
            insider_address="INSIDERW", top_holder_address="BIGW"))
        self.assertEqual(p["watch_wallet"], "INSIDERW")

    def test_largest_holder_fallback(self):
        p = self._prep(self._report(top_holder_address="BIGW"))
        self.assertEqual(p["watch_wallet"], "BIGW")

    def test_no_holders_no_watch(self):
        p = self._prep(self._report(creator_holdings_pct=5.0))
        self.assertIsNone(p["watch_wallet"])

    def test_non_solana_no_watch(self):
        p = self._prep(self._report(chain="bsc", top_holder_address="BIGW"))
        self.assertIsNone(p["watch_wallet"])

    def test_execute_carries_watch_fields(self):
        from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor
        ex = MoonbagSniperExecutor(real_quotes=False)
        p = self._prep(self._report(top_holder_address="BIGW"))
        logged = []
        fake_journal = SimpleNamespace(
            log=lambda ev, data: logged.append((ev, data)))
        with patch("s3ntinel.modes.sniper.executor.journal", fake_journal):
            pos = ex.execute_snipe(p)
        self.assertEqual(pos.watch_wallet, "BIGW")
        self.assertIsNotNone(pos.watch_since_ts)
        self.assertEqual(logged[0][1]["watch_wallet"], "BIGW")


class TestWorkerAdvisory(unittest.TestCase):
    def _pos(self):
        from s3ntinel.modes.sniper.executor import MoonbagPosition
        return MoonbagPosition(
            token_address=MINT, symbol="TKN", name="Tok",
            entry_price_usd=0.1, current_price_usd=0.1,
            initial_amount_usd=10.0, tokens_total=100.0,
            tokens_remaining=100.0, capital_recovered=False,
            highest_price_usd=0.1, trailing_stop_usd=0.0,
            entry_time="2026-12-31T00:00:00Z", status="ACTIVE",
            watch_wallet=WALLET, watch_reason="creator",
            watch_since_ts=SINCE)

    def test_poll_detects_and_dedupes(self):
        from s3ntinel.modes.sniper import worker
        pos = self._pos()
        worker._watch_last_check.clear()
        with patch("s3ntinel.modes.sniper.devwatch.helius_enabled",
                   return_value=True), \
             patch("s3ntinel.modes.sniper.devwatch.fetch_wallet_transactions",
                   return_value=([_tx()], "")):
            fresh = worker._dev_watch_advisory(pos, 9_000_000.0)
            self.assertEqual(len(fresh), 1)
            self.assertEqual(pos.dev_sell_seen, ["SIG1"])
            # second poll (+61s) — same tx deduped, no duplicate advisory
            fresh2 = worker._dev_watch_advisory(pos, 9_000_061.0)
            self.assertEqual(fresh2, [])

    def test_throttle_blocks_second_poll(self):
        from s3ntinel.modes.sniper import worker
        pos = self._pos()
        worker._watch_last_check.clear()
        with patch("s3ntinel.modes.sniper.devwatch.helius_enabled",
                   return_value=True), \
             patch("s3ntinel.modes.sniper.devwatch.fetch_wallet_transactions",
                   return_value=([_tx()], "")) as fetch:
            worker._dev_watch_advisory(pos, 9_000_000.0)
            again = worker._dev_watch_advisory(pos, 9_000_030.0)
            self.assertEqual(again, [])
            self.assertEqual(fetch.call_count, 1)

    def test_inert_without_key(self):
        from s3ntinel.modes.sniper import worker
        pos = self._pos()
        worker._watch_last_check.clear()
        with patch("s3ntinel.modes.sniper.devwatch.helius_enabled",
                   return_value=False):
            self.assertEqual(worker._dev_watch_advisory(pos, 9_000_000.0), [])

    def test_fetch_failure_unknown_not_advisory(self):
        from s3ntinel.modes.sniper import worker
        pos = self._pos()
        worker._watch_last_check.clear()
        with patch("s3ntinel.modes.sniper.devwatch.helius_enabled",
                   return_value=True), \
             patch("s3ntinel.modes.sniper.devwatch.fetch_wallet_transactions",
                   return_value=([], "HTTP 429")):
            self.assertEqual(worker._dev_watch_advisory(pos, 9_000_000.0), [])
            self.assertEqual(pos.dev_sell_seen, [])

    def test_no_watch_wallet_inert(self):
        from s3ntinel.modes.sniper import worker
        pos = self._pos()
        pos.watch_wallet = None
        self.assertEqual(worker._dev_watch_advisory(pos, 9_000_000.0), [])

    def test_fire_journals_and_never_exits(self):
        from s3ntinel.modes.sniper import worker
        pos = self._pos()
        sells = [{"signature": "SIG1", "timestamp": SINCE + 10,
                  "type": "SWAP", "amount": 500.0}]
        sent = []
        disp = SimpleNamespace(
            send_telegram=lambda text, **kw: sent.append(text) or True)
        with patch("s3ntinel.execution.journal.ExecutionJournal") as J:
            worker._fire_dev_sell_advisory(pos, sells, 0.09, disp)
            args, _ = J.return_value.log.call_args
            self.assertEqual(args[0], "DEV_SELL_ADVISORY")
            self.assertEqual(args[1]["address"], MINT)
            self.assertEqual(args[1]["watch_reason"], "creator")
        self.assertEqual(pos.status, "ACTIVE")  # untouched — advisory only
        self.assertTrue(sent and "DEV SELL DETECTED" in sent[0])
        self.assertIn("Advisory only", sent[0])


class TestAdvisoryStats(unittest.TestCase):
    def test_tally(self):
        entries = [
            {"event": "DEV_SELL_ADVISORY", "timestamp": "2026-12-31T01:00:00Z",
             "data": {"address": "A"}},
            {"event": "SNIPE_EXECUTED", "timestamp": "2026-12-31T00:00:00Z",
             "data": {"address": "A"}},
            {"event": "DEV_SELL_ADVISORY", "timestamp": "2026-12-31T02:00:00Z",
             "data": {"address": "B"}},
            {"event": "DEV_SELL_ADVISORY", "timestamp": "2026-12-31T03:00:00Z",
             "data": {"address": "A"}},
            "garbage",
        ]
        st = advisory_stats(entries)
        self.assertEqual(st["advisories"], 3)
        self.assertEqual(st["tokens_affected"], 2)
        self.assertEqual(st["first_at"], "2026-12-31T01:00:00Z")
        self.assertEqual(st["last_at"], "2026-12-31T03:00:00Z")


class TestFetchHardening(unittest.TestCase):
    def _capture_url(self, wallet, **kw):
        captured = {}

        class FakeResp:
            def read(self):
                return b"[]"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            return FakeResp()

        with patch("s3ntinel.modes.sniper.devwatch.urllib.request.urlopen",
                   side_effect=fake_urlopen):
            txs, err = devwatch.fetch_wallet_transactions(wallet, api_key="K", **kw)
        self.assertEqual(err, "")
        return captured["url"]

    def test_wallet_quoted_in_path(self):
        url = self._capture_url("A/B?x=1#frag")
        self.assertIn("A%2FB%3Fx%3D1%23frag", url)
        self.assertEqual(url.count("/"), 6)  # https:// + /v0/addresses/{w}/transactions

    def test_garbage_limit_defaults_not_raises(self):
        url = self._capture_url(WALLET, limit="garbage")
        self.assertIn("limit=25", url)

    def test_limit_clamped(self):
        self.assertIn("limit=100", self._capture_url(WALLET, limit=500))
        self.assertIn("limit=1", self._capture_url(WALLET, limit=0))

    def test_non_string_wallet_rejected(self):
        txs, err = devwatch.fetch_wallet_transactions(12345, api_key="K")
        self.assertEqual((txs, err), ([], "no_wallet"))

    def test_bool_amount_is_unknown(self):
        sells = detect_dev_sells([_tx(amount=True)], WALLET, MINT, SINCE)
        self.assertEqual(len(sells), 1)
        self.assertIsNone(sells[0]["amount"])

    def test_stats_garbage_data_row(self):
        entries = [{"event": "DEV_SELL_ADVISORY", "timestamp": "t1",
                    "data": "corrupt-string"}]
        st = advisory_stats(entries)
        self.assertEqual(st["advisories"], 1)
        self.assertEqual(st["tokens_affected"], 0)


class TestProbeBoolHardening(unittest.TestCase):
    def test_bool_pct_holder_skipped(self):
        from s3ntinel.modes.sniper.probes import parse_rugcheck_probes
        data = {"topHolders": [
            {"owner": "BOOLW", "pct": True},
            {"owner": "REALW", "pct": 8.0},
        ]}
        out = parse_rugcheck_probes(data)
        self.assertEqual(out["top_holder_address"], "REALW")

    def test_creator_bool_pct_tier_skipped(self):
        report = TestWatchAssignment._report(
            TestWatchAssignment(), creator_address="CREATORW",
            creator_holdings_pct=True, insider_address="INSIDERW",
            top_holder_address="BIGW")
        p = TestWatchAssignment._prep(TestWatchAssignment(), report)
        self.assertEqual(p["watch_wallet"], "INSIDERW")


class TestWorkerHardening(unittest.TestCase):
    def _pos(self):
        return TestWorkerAdvisory._pos(TestWorkerAdvisory())

    def test_whitespace_wallet_inert(self):
        from s3ntinel.modes.sniper import worker
        pos = self._pos()
        pos.watch_wallet = "   "
        self.assertEqual(worker._dev_watch_advisory(pos, 9_000_000.0), [])

    def test_missing_since_opens_window_no_history_match(self):
        from s3ntinel.modes.sniper import worker
        pos = self._pos()
        pos.watch_since_ts = None
        worker._watch_last_check.clear()
        with patch("s3ntinel.modes.sniper.devwatch.helius_enabled",
                   return_value=True), \
             patch("s3ntinel.modes.sniper.devwatch.fetch_wallet_transactions",
                   return_value=([_tx()], "")) as fetch:
            self.assertEqual(worker._dev_watch_advisory(pos, 9_000_000.0), [])
            self.assertEqual(pos.watch_since_ts, 9_000_000.0)
            fetch.assert_not_called()

    def test_corrupt_seen_shape_resets_and_dedupes(self):
        from s3ntinel.modes.sniper import worker
        pos = self._pos()
        pos.dev_sell_seen = "SIG1"  # corrupt: string instead of list
        worker._watch_last_check.clear()
        with patch("s3ntinel.modes.sniper.devwatch.helius_enabled",
                   return_value=True), \
             patch("s3ntinel.modes.sniper.devwatch.fetch_wallet_transactions",
                   return_value=([_tx()], "")):
            fresh = worker._dev_watch_advisory(pos, 9_000_000.0)
            self.assertEqual(len(fresh), 1)
            self.assertEqual(pos.dev_sell_seen, ["SIG1"])
            again = worker._dev_watch_advisory(pos, 9_000_061.0)
            self.assertEqual(again, [])

    def test_advisory_failure_never_blocks_moonbag_save(self):
        from s3ntinel.modes.sniper import worker
        raw = {
            "token_address": MINT, "symbol": "TKN", "name": "Tok",
            "entry_price_usd": 0.1, "current_price_usd": 0.1,
            "initial_amount_usd": 10.0, "tokens_total": 100.0,
            "tokens_remaining": 100.0, "capital_recovered": False,
            "highest_price_usd": 0.1, "trailing_stop_usd": 0.07,
            "entry_time": "2026-12-31T00:00:00Z", "status": "ACTIVE",
        }
        saved = []
        report = SimpleNamespace(price_usd=0.1)
        with patch("s3ntinel.api.get_engine_state",
                   return_value={"active_moonbag": dict(raw)}), \
             patch("s3ntinel.api.save_engine_state",
                   side_effect=lambda st: saved.append(st)), \
             patch.object(worker, "scan_onchain_token", return_value=report), \
             patch.object(worker, "_dev_watch_advisory",
                          side_effect=RuntimeError("boom")):
            worker._update_active_moonbag()  # must not raise
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["active_moonbag"]["token_address"], MINT)


class TestAdvisoryRowsInertEverywhere(unittest.TestCase):
    def test_summaries_and_reflection_ignore_advisory(self):
        from s3ntinel.execution.journal import (
            merge_journal_summary, summarize_journal)
        from s3ntinel.execution.reflection import build_postmortems
        base_rows = [
            {"event": "POSITION_OPENED", "timestamp": "2026-12-31T00:00:00Z",
             "data": {"symbol": "BTC", "entry_price": 100.0, "risk_usd": 10.0}},
            {"event": "POSITION_CLOSED", "timestamp": "2026-12-31T01:00:00Z",
             "data": {"symbol": "BTC", "pnl_usd": 25.0, "pnl_r": 2.5}},
            {"event": "MOONBAG_EXITED", "timestamp": "2026-12-31T01:30:00Z",
             "data": {"net_profit_usd": -3.0}},
        ]
        advisory = {"event": "DEV_SELL_ADVISORY",
                    "timestamp": "2026-12-31T00:30:00Z",
                    "data": {"token": "TKN", "address": MINT,
                             "watch_wallet": WALLET, "watch_reason": "creator",
                             "current_price_usd": 0.09,
                             "entry_price_usd": 0.1, "status": "ACTIVE"}}
        with_adv = [base_rows[0], advisory, base_rows[1], advisory, base_rows[2]]
        self.assertEqual(summarize_journal(with_adv),
                         summarize_journal(base_rows))
        self.assertEqual(
            merge_journal_summary({}, with_adv)["meme_closed_trades"], 1)
        self.assertEqual(
            merge_journal_summary({}, with_adv)["meme_pnl_usd"],
            merge_journal_summary({}, base_rows)["meme_pnl_usd"])
        self.assertEqual(len(build_postmortems(with_adv)), 1)
        self.assertEqual(build_postmortems(with_adv)[0]["pnl_usd"], 25.0)


if __name__ == "__main__":
    unittest.main()
