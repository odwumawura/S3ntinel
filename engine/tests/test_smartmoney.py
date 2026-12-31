"""Phase 4 smart-money tracker: scoring + shadow-copy signals.

Synthetic Helius payloads (the shape devwatch already parses) drive
pure extraction/scoring tests offline: FIFO realized expectancy in
SOL after a 3.5% copy-cost haircut, dead bags counted as full
losses in the adjusted figure the tier gate runs on, unknown legs
skipped (never guessed), failed/non-SWAP txs ignored, multi-mint
swaps with ambiguous SOL attribution skipped whole. Store/refresh/
signal tests inject fake fetchers; the copy_trade detector and the
watchlist endpoints are pinned too. Nothing here touches governed
lanes — shadow evidence only.
"""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from unittest import mock

from s3ntinel import api
from s3ntinel.modes.sniper import smartmoney
from s3ntinel.modes.sniper.detectors import (
    DetectorCandidate, evaluate_copy_trade)
from s3ntinel.modes.sniper.smartmoney import (
    extract_wallet_events, recent_buy_signals, refresh_wallet_scores,
    score_wallet_events)

WALLET = "11111111111111111111111111111111"
POOL = "Pool11111111111111111111111111111111111"
MINT = "Mint1111111111111111111111111111111111111"


def _buy_tx(mint, qty, sol_lamports, ts, sig="b", failed=False, swap=True):
    tx = {
        "type": "SWAP", "timestamp": ts, "signature": sig,
        "transactionError": {"e": 1} if failed else None,
        "tokenTransfers": [{
            "mint": mint, "fromUserAccount": POOL,
            "toUserAccount": WALLET, "tokenAmount": str(qty)}],
        "events": ({"swap": {"nativeInput": {
            "account": WALLET, "amount": str(sol_lamports)}}} if swap else {}),
    }
    return tx


def _sell_tx(mint, qty, sol_lamports, ts, sig="s", swap=True):
    return {
        "type": "SWAP", "timestamp": ts, "signature": sig,
        "transactionError": None,
        "tokenTransfers": [{
            "mint": mint, "fromUserAccount": WALLET,
            "toUserAccount": POOL, "tokenAmount": str(qty)}],
        "events": ({"swap": {"nativeOutput": {
            "account": WALLET, "amount": str(sol_lamports)}}} if swap else {}),
    }


def _pairs(n, buy_sol=1.0, sell_sol=2.0, t0=1_700_000_000):
    """n sequential buy/sell round trips on the same mint."""
    txs = []
    for i in range(n):
        txs.append(_buy_tx(MINT, 100, int(buy_sol * 1e9), t0 + i * 100, f"b{i}"))
        txs.append(_sell_tx(MINT, 100, int(sell_sol * 1e9), t0 + i * 100 + 50, f"s{i}"))
    return txs


class TestExtractAndScore(unittest.TestCase):
    def test_buy_sell_round_trip_after_haircut(self):
        txs = [_buy_tx(MINT, 100, 2_000_000_000, 100),
               _sell_tx(MINT, 100, 3_000_000_000, 200)]
        events = extract_wallet_events(txs, WALLET)
        self.assertEqual([(e["side"], e["qty"], e["sol"]) for e in events],
                         [("buy", 100.0, 2.0), ("sell", 100.0, 3.0)])
        score = score_wallet_events(events)
        # 3.0 SOL proceeds haircut 3.5% = 2.895; cost 2.0 → +0.895.
        self.assertAlmostEqual(score["realized_sol"], 0.895, places=6)
        self.assertEqual(score["closed_trades"], 1)
        self.assertEqual(score["tier"], "insufficient_evidence")

    def test_fifo_partial_sell_and_dead_bag_cost(self):
        txs = [_buy_tx(MINT, 50, 1_000_000_000, 100, "b1"),
               _buy_tx(MINT, 50, 1_000_000_000, 110, "b2"),
               _sell_tx(MINT, 50, 3_000_000_000, 120, "s1")]
        score = score_wallet_events(extract_wallet_events(txs, WALLET))
        self.assertAlmostEqual(score["realized_sol"], 1.895, places=6)
        self.assertAlmostEqual(score["dead_bag_cost_sol"], 1.0, places=6)
        self.assertEqual(score["open_mints"], 1)
        # Adjusted: (1.895 - 1.0 dead) / 1 closed.
        self.assertAlmostEqual(score["adjusted_expectancy_sol"], 0.895, places=6)

    def test_candidate_tier_needs_20_winning_round_trips(self):
        score = score_wallet_events(extract_wallet_events(_pairs(25), WALLET))
        self.assertEqual(score["closed_trades"], 25)
        self.assertGreater(score["adjusted_expectancy_sol"], 0)
        self.assertEqual(score["tier"], "candidate")

    def test_dead_bags_can_demote_a_winner(self):
        txs = _pairs(25) + [_buy_tx(MINT, 100, 100_000_000_000, 1_700_100_000, "bag")]
        score = score_wallet_events(extract_wallet_events(txs, WALLET))
        self.assertGreater(score["realized_sol"], 0)
        self.assertLess(score["adjusted_expectancy_sol"], 0)
        self.assertEqual(score["tier"], "unproven_dead_bags")

    def test_losing_wallet_tiers_negative(self):
        score = score_wallet_events(
            extract_wallet_events(_pairs(25, buy_sol=2.0, sell_sol=1.0), WALLET))
        self.assertEqual(score["tier"], "negative")

    def test_unknown_legs_and_junk_are_skipped_never_guessed(self):
        txs = [
            _buy_tx(MINT, 100, 0, 100, "nostwap", swap=False),
            _sell_tx(MINT, 100, 3_000_000_000, 200, "unknownbasis"),
            _buy_tx(MINT, 100, 1_000_000_000, 300, "failed", failed=True),
            {"type": "TRANSFER", "timestamp": 400, "transactionError": None,
             "tokenTransfers": [{"mint": MINT, "fromUserAccount": POOL,
                                 "toUserAccount": WALLET, "tokenAmount": "5"}]},
            "not-a-dict",
            _sell_tx(MINT, 100, 3_000_000_000, "bad-ts"),
        ]
        events = extract_wallet_events(txs, WALLET)
        score = score_wallet_events(events)
        self.assertEqual(score["closed_trades"], 0)
        self.assertEqual(score["tier"], "insufficient_evidence")
        self.assertGreaterEqual(score["skipped_unknown"], 1)

    def test_multi_mint_buy_tx_skipped_whole(self):
        tx = _buy_tx(MINT, 10, 1_000_000_000, 100)
        tx["tokenTransfers"].append({
            "mint": "OtherMint22222222222222222222222222222",
            "fromUserAccount": POOL, "toUserAccount": WALLET,
            "tokenAmount": "7"})
        self.assertEqual(extract_wallet_events([tx], WALLET), [])


class _FakeJournal:
    def __init__(self):
        self.rows = []

    def log(self, event, data):
        self.rows.append((event, data))


class TestStoreRefreshSignals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "smartmoney_wallets.json"

    def test_add_dedupe_invalid_and_remove(self):
        row = smartmoney.add_wallet(WALLET, "whale", state_path=self.path, now=100.0)
        self.assertEqual(row["address"], WALLET)
        again = smartmoney.add_wallet(WALLET, "whale2", state_path=self.path, now=200.0)
        self.assertEqual(again["label"], "whale2")
        self.assertEqual(len(smartmoney.list_wallets(self.path)), 1)
        with self.assertRaises(ValueError):
            smartmoney.add_wallet("not-a-wallet", state_path=self.path)
        self.assertTrue(smartmoney.remove_wallet(WALLET, state_path=self.path))
        self.assertFalse(smartmoney.remove_wallet(WALLET, state_path=self.path))
        self.assertEqual(smartmoney.list_wallets(self.path), [])

    def test_refresh_scores_journals_tier_change_and_throttles(self):
        smartmoney.add_wallet(WALLET, state_path=self.path, now=0.0)
        journal = _FakeJournal()
        txs = _pairs(25)
        fetch = lambda w, limit: (txs, "")  # noqa: E731
        out = refresh_wallet_scores(1_700_200_000, fetch_fn=fetch,
                                    journal_obj=journal, state_path=self.path)
        self.assertEqual(len(out), 1)
        rows = smartmoney.list_wallets(self.path)
        self.assertEqual(rows[0]["last_score"]["tier"], "candidate")
        scored = [r for r in journal.rows if r[0] == "SMARTMONEY_WALLET_SCORED"]
        self.assertEqual(len(scored), 1)
        self.assertEqual(scored[0][1]["to_tier"], "candidate")
        # Immediate re-refresh is due-gated (900s cadence): no refetch.
        calls = []

        def noisy(w, limit):
            calls.append(w)
            return [], "boom"

        out2 = refresh_wallet_scores(1_700_200_100, fetch_fn=noisy,
                                     journal_obj=journal, state_path=self.path)
        self.assertEqual(out2, [])
        self.assertEqual(calls, [])

    def test_recent_signals_only_for_candidate_wallets(self):
        smartmoney.add_wallet(WALLET, state_path=self.path, now=0.0)
        t0 = 1_700_000_000
        # Score the wallet as a candidate, then a fresh buy appears.
        refresh_wallet_scores(t0 + 100_000,
                              fetch_fn=lambda w, l: (_pairs(25, t0=t0), ""),
                              state_path=self.path)
        fresh_buy = _buy_tx("FreshMint3333333333333333333333333333", 10,
                            500_000_000, t0 + 100_000)
        signals = recent_buy_signals(
            t0 + 100_600,
            fetch_fn=lambda w, l: ([fresh_buy], ""),
            state_path=self.path)
        self.assertIn("FreshMint3333333333333333333333333333", signals)
        self.assertEqual(signals["FreshMint3333333333333333333333333333"]["wallet"], WALLET)
        # Stale buy (outside the 30m window) yields nothing. The
        # later `now` also expires the hardening signal cache.
        stale = _buy_tx("OldMint444444444444444444444444444444",
                        10, 500_000_000, t0)
        self.assertEqual(recent_buy_signals(
            t0 + 100_600 + 301, fetch_fn=lambda w, l: ([stale], ""),
            state_path=self.path), {})

    def test_fetch_failure_keeps_score_and_records_error(self):
        smartmoney.add_wallet(WALLET, state_path=self.path, now=0.0)
        out = refresh_wallet_scores(1000.0,
                                    fetch_fn=lambda w, l: ([], "HTTP 429"),
                                    state_path=self.path)
        self.assertEqual(out[0]["error"], "HTTP 429")
        row = smartmoney.list_wallets(self.path)[0]
        self.assertEqual(row["last_error"], "HTTP 429")
        self.assertIsNone(row["last_score"])


class TestHardening(unittest.TestCase):
    """Reproduce-first hardening (2026-12-31): stablecoin legs are
    not dead bags; failed fetches throttle instead of retrying
    every research pass; per-pass refresh work is bounded; a
    wallet removed mid-fetch never journals a score; signals are
    cached and stop on stale scores."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "smartmoney_wallets.json"

    def test_stablecoin_legs_are_not_dead_bags(self):
        usdc = "EPjFWdd5AufqSSqbM2qN1xzybapC8G4wEGGkZwyTDt1v"
        txs = [_buy_tx(usdc, 500, 5_000_000_000, 100)]
        self.assertEqual(extract_wallet_events(txs, WALLET), [])
        score = score_wallet_events(extract_wallet_events(txs, WALLET))
        self.assertEqual(score["dead_bag_cost_sol"], 0.0)

    def test_failed_fetch_throttles_for_full_cadence(self):
        smartmoney.add_wallet(WALLET, state_path=self.path, now=0.0)
        calls = []

        def failing(w, limit):
            calls.append(w)
            return [], "HTTP 429"

        refresh_wallet_scores(1000.0, fetch_fn=failing, state_path=self.path)
        refresh_wallet_scores(1060.0, fetch_fn=failing, state_path=self.path)
        self.assertEqual(len(calls), 1)  # attempt stamped, retry at +900s
        refresh_wallet_scores(1000.0 + 901, fetch_fn=failing, state_path=self.path)
        self.assertEqual(len(calls), 2)
        row = smartmoney.list_wallets(self.path)[0]
        self.assertEqual(row["last_error"], "HTTP 429")
        self.assertIsNone(row["last_score"])

    def test_refresh_scored_at_most_five_per_call(self):
        for i in range(1, 8):
            smartmoney.add_wallet(str(i) * 32, state_path=self.path, now=0.0)
        out = refresh_wallet_scores(
            1_700_100_000, fetch_fn=lambda w, l: (_pairs(25), ""),
            state_path=self.path)
        self.assertEqual(len(out), smartmoney.MAX_REFRESH_PER_CALL)

    def test_wallet_removed_mid_fetch_journals_nothing(self):
        smartmoney.add_wallet(WALLET, state_path=self.path, now=0.0)
        journal = _FakeJournal()

        def removing(w, limit):
            smartmoney.remove_wallet(WALLET, state_path=self.path)
            return _pairs(25), ""

        refresh_wallet_scores(1_700_100_000, fetch_fn=removing,
                              journal_obj=journal, state_path=self.path)
        self.assertEqual(journal.rows, [])
        self.assertEqual(smartmoney.list_wallets(self.path), [])

    def test_signals_cached_and_stale_scores_stop_signaling(self):
        smartmoney.add_wallet(WALLET, state_path=self.path, now=0.0)
        t0 = 1_700_000_000
        refresh_wallet_scores(t0 + 100_000,
                              fetch_fn=lambda w, l: (_pairs(25, t0=t0), ""),
                              state_path=self.path)
        fresh_buy = _buy_tx(MINT, 10, 500_000_000, t0 + 100_000)
        calls = []

        def fetch(w, limit):
            calls.append(w)
            return [fresh_buy], ""

        now = t0 + 100_600
        first = recent_buy_signals(now, fetch_fn=fetch, state_path=self.path)
        second = recent_buy_signals(now, fetch_fn=fetch, state_path=self.path)
        self.assertIn(MINT, first)
        self.assertEqual(first, second)
        self.assertEqual(len(calls), 1)  # second call served from cache
        # 8 days later the score is stale: no signals even with a
        # brand-new buy in the window.
        stale_now = now + 8 * 86400
        newer = _buy_tx(MINT, 10, 500_000_000, stale_now - 60, "new")
        self.assertEqual(recent_buy_signals(
            stale_now, fetch_fn=lambda w, l: ([newer], ""),
            state_path=self.path), {})

    def test_poisoned_stored_score_sanitized(self):
        self.path.write_text(json.dumps({"wallets": [{
            "address": WALLET, "label": "x",
            "last_score": {"tier": "candidate", "expectancy_sol": "junk",
                           "closed_trades": 25},
            "last_scored_at": 123.0, "last_attempt_at": "junk"}]}),
            encoding="utf-8")
        row = smartmoney.list_wallets(self.path)[0]
        self.assertEqual(row["last_score"]["tier"], "candidate")
        self.assertNotIn("expectancy_sol", row["last_score"])
        self.assertIsNone(row["last_attempt_at"])
        self.path.write_text(json.dumps({"wallets": [{
            "address": WALLET, "last_score": {"tier": "rich"}}]}),
            encoding="utf-8")
        self.assertIsNone(smartmoney.list_wallets(self.path)[0]["last_score"])


class TestCopyTradeDetector(unittest.TestCase):
    def _cand(self, **over):
        base = dict(chain="solana", dex_id="pump.fun",
                    market_cap_usd=80_000.0, liquidity_usd=5_000.0,
                    price_change_1h_pct=10.0, smart_wallet_buy=True,
                    smart_wallet_expectancy_sol=0.2)
        base.update(over)
        return DetectorCandidate(**base)

    def test_signal_plus_floor_passes(self):
        ok, reasons, fit = evaluate_copy_trade(self._cand())
        self.assertTrue(ok, reasons)
        self.assertGreater(fit, 0.0)

    def test_no_signal_no_entry(self):
        ok, reasons, _ = evaluate_copy_trade(self._cand(smart_wallet_buy=False))
        self.assertFalse(ok)
        self.assertTrue(any("signal" in r for r in reasons))

    def test_unknowns_and_thin_pool_fail_closed(self):
        ok, _, _ = evaluate_copy_trade(self._cand(liquidity_usd=None))
        self.assertFalse(ok)
        ok, _, _ = evaluate_copy_trade(self._cand(market_cap_usd=None))
        self.assertFalse(ok)
        ok, _, _ = evaluate_copy_trade(self._cand(liquidity_usd=1_000.0))
        self.assertFalse(ok)
        ok, _, _ = evaluate_copy_trade(self._cand(price_change_1h_pct=-40.0))
        self.assertFalse(ok)


class TestSmartMoneyEndpoints(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "smartmoney_wallets.json"
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode())

    def test_status_and_watchlist_mutation(self):
        with mock.patch.object(smartmoney, "_state_path", return_value=self.path), \
             mock.patch("s3ntinel.modes.sniper.devwatch.helius_enabled",
                        return_value=False):
            code, body = self._request("GET", "/api/smartmoney/status")
            self.assertEqual(code, 200)
            self.assertFalse(body["helius_enabled"])
            self.assertEqual(body["wallets"], [])
            code, body = self._request(
                "POST", "/api/smartmoney/wallets",
                {"action": "add", "address": WALLET, "label": "whale"})
            self.assertEqual(code, 200, body)
            self.assertEqual(len(body["wallets"]), 1)
            code, body = self._request(
                "POST", "/api/smartmoney/wallets",
                {"action": "add", "address": "bogus"})
            self.assertEqual(code, 400)
            code, body = self._request(
                "POST", "/api/smartmoney/wallets",
                {"action": "remove", "address": WALLET})
            self.assertEqual(code, 200, body)
            self.assertEqual(body["wallets"], [])

    def test_duplicate_add_reports_unchanged_and_journals_once(self):
        journal = _FakeJournal()
        with mock.patch.object(smartmoney, "_state_path", return_value=self.path), \
             mock.patch.object(api, "journal", journal):
            code, body = self._request(
                "POST", "/api/smartmoney/wallets",
                {"action": "add", "address": WALLET})
            self.assertEqual(code, 200, body)
            self.assertTrue(body["changed"])
            code, body = self._request(
                "POST", "/api/smartmoney/wallets",
                {"action": "add", "address": WALLET})
            self.assertEqual(code, 200, body)
            self.assertFalse(body["changed"])
        added = [r for r in journal.rows if r[0] == "SMARTMONEY_WALLET_ADDED"]
        self.assertEqual(len(added), 1)


if __name__ == "__main__":
    unittest.main()
