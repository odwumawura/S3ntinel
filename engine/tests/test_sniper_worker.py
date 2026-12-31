"""Audit B1/B2/B3/B5 tests: fail-closed scanner, worker retry semantics,
HTML escaping, interval parsing, and honest health (docs §11 items 9–13).

Everything upstream is mocked — these tests never touch the network and
never write tracked state/journal files.
"""
import io
import json
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # engine/ (render_entry)

from s3ntinel.modes.sniper import scanner, worker
from s3ntinel.modes.sniper.tracking import MemeTokenRegistry


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _dex_payload(**pair_overrides):
    pair = {
        "baseToken": {"name": "Evil <b>Token</b> & Co", "symbol": "EVL<"},
        "chainId": "solana",
        "priceUsd": "0.01",
        "liquidity": {"usd": 20000},
        "fdv": 100000,
        "volume": {"h24": 5000},
        "pairAddress": "pair1",
        "dexId": "pumpswap",
    }
    pair.update(pair_overrides)
    return json.dumps({"pairs": [pair]}).encode()


def _rug_payload():
    return json.dumps({
        "tokenInfo": {"mintAuthority": None, "freezeAuthority": None},
        "markets": [{"lp": {"lpLockedPct": 90.0}}],
    }).encode()


def _urlopen_side_effect(rug_ok=True):
    def fake(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "dexscreener" in url:
            return _FakeResp(_dex_payload())
        if not rug_ok:
            raise OSError("RugCheck unreachable (simulated timeout/429)")
        return _FakeResp(_rug_payload())
    return fake


def _fake_gem(**overrides):
    gem = SimpleNamespace(
        address="Addr123",
        name="Evil <b>Token</b> & Co",
        symbol="EVL<",
        chain="solana",
        dex_id=None,
        price_usd=0.01,
        liquidity_usd=20000.0,
        volume_24h_usd=5000.0,
        risk_score=10,
        risk_level="SAFE",
        is_honeypot=False,
        green_flags=["Mint Authority Renounced — no new tokens can be printed."],
        red_flags=[],
    )
    gem.to_dict = lambda: {"address": gem.address, "symbol": gem.symbol}
    for k, v in overrides.items():
        setattr(gem, k, v)
    return gem


class TestScannerFailClosed(unittest.TestCase):
    def test_rug_down_is_never_safe_or_renounced(self):
        with mock.patch.object(scanner.urllib.request, "urlopen", side_effect=_urlopen_side_effect(rug_ok=False)):
            rep = scanner.scan_onchain_token("SomeAddress123")
        # >= 80 also trips the executor's hard block (prepare_snipe), not
        # just the worker's <=25 alert threshold.
        self.assertGreaterEqual(rep.risk_score, 80)
        self.assertNotEqual(rep.risk_level, "SAFE")
        self.assertFalse(any("Renounced" in f for f in rep.green_flags))
        self.assertFalse(any("No Freeze Authority" in f for f in rep.green_flags))
        self.assertTrue(any("UNVERIFIED" in f for f in rep.red_flags))

    def test_rug_up_allows_safe_with_real_flags(self):
        with mock.patch.object(scanner.urllib.request, "urlopen", side_effect=_urlopen_side_effect(rug_ok=True)):
            rep = scanner.scan_onchain_token("SomeAddress123")
        self.assertEqual(rep.risk_score, 10)
        self.assertEqual(rep.risk_level, "SAFE")
        self.assertTrue(any("Renounced" in f for f in rep.green_flags))

    def test_dex_down_also_reaches_executor_block(self):
        def fake(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "dexscreener" in url:
                raise OSError("DexScreener unreachable (simulated)")
            return _FakeResp(_rug_payload())

        with mock.patch.object(scanner.urllib.request, "urlopen", side_effect=fake):
            rep = scanner.scan_onchain_token("SomeAddress123")
        self.assertGreaterEqual(rep.risk_score, 80)
        self.assertTrue(any("DexScreener data unavailable" in f for f in rep.red_flags))

    def test_prefers_pairs_where_token_is_base_not_quote(self):
        dex = json.dumps({"pairs": [
            {  # SOL/TOKEN pool: baseToken is SOL, far more liquid — must not win
                "baseToken": {"name": "Wrapped SOL", "symbol": "SOL", "address": "So11111111111111111111111111111111111111112"},
                "chainId": "solana", "priceUsd": "150.0",
                "liquidity": {"usd": 999999}, "fdv": 1, "volume": {"h24": 1},
                "pairAddress": "pair-sol", "dexId": "raydium",
            },
            {
                "baseToken": {"name": "Good Pair", "symbol": "GOOD", "address": "SomeAddress123"},
                "chainId": "solana", "priceUsd": "0.01",
                "liquidity": {"usd": 20000}, "fdv": 100000, "volume": {"h24": 5000},
                "pairAddress": "pair1", "dexId": "pumpswap",
            },
        ]}).encode()

        def fake(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            return _FakeResp(dex if "dexscreener" in url else _rug_payload())

        with mock.patch.object(scanner.urllib.request, "urlopen", side_effect=fake):
            rep = scanner.scan_onchain_token("SomeAddress123")
        self.assertEqual(rep.symbol, "GOOD")
        self.assertEqual(rep.liquidity_usd, 20000.0)
        self.assertEqual(rep.price_usd, 0.01)

    def test_null_dex_fields_do_not_crash(self):
        def fake(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "dexscreener" in url:
                return _FakeResp(_dex_payload(dexId=None, priceUsd=None))
            return _FakeResp(_rug_payload())

        with mock.patch.object(scanner.urllib.request, "urlopen", side_effect=fake):
            rep = scanner.scan_onchain_token("SomeAddress123")
        self.assertEqual(rep.dex_id, "raydium")  # solana default, not None.upper() crash bait
        self.assertEqual(rep.price_usd, 0.0)


class TestWorkerRetryAndEscaping(unittest.TestCase):
    def _run_two_cycles(self, neon_ok: bool, telegram_ok: bool):
        calls = {"neon": 0, "telegram": 0, "hunts": 0}
        gem = _fake_gem()

        class FakeNeon:
            is_configured = True

            def record_token_audit(self, **kw):
                calls["neon"] += 1
                self.last_kw = kw
                return neon_ok

        fake_neon = FakeNeon()

        class FakeDispatcher:
            def send_telegram(self, text, reply_markup=None):
                calls["telegram"] += 1
                calls["last_text"] = text
                return telegram_ok

        def fake_hunt(**kw):
            calls["hunts"] += 1
            return [gem]

        sleeps = {"n": 0}

        def fake_sleep(_secs):
            sleeps["n"] += 1
            if sleeps["n"] >= 2:
                raise KeyboardInterrupt  # stop after exactly 2 cycles

        # Real (tmp-file) registry: dedup must survive across cycles via
        # the persistent store, not worker memory. Also proves the JSON
        # fallback path end to end.
        with TemporaryDirectory() as tmp, \
             mock.patch.object(worker, "get_meme_registry",
                               lambda: MemeTokenRegistry(local_path=Path(tmp) / "meme_tokens.json")), \
             mock.patch.object(worker, "AlertDispatcher", FakeDispatcher), \
             mock.patch.object(worker, "get_neon_client", lambda: fake_neon), \
             mock.patch.object(worker, "hunt_safe_memecoins", fake_hunt), \
             mock.patch.object(worker.settings, "telegram_bot_token", "x"), \
             mock.patch.object(worker.settings, "telegram_chat_id", "y"), \
             mock.patch.object(worker.time, "sleep", fake_sleep):
            with self.assertRaises(KeyboardInterrupt):
                worker.run_continuous_meme_worker(poll_interval_seconds=25)
        calls["neon_kwargs"] = getattr(fake_neon, "last_kw", {})
        return calls

    def test_failed_neon_audit_does_not_resend_telegram_card(self):
        # Anti-spam regression: the audit persist is best-effort. Once the
        # Telegram card has been delivered the token is suppressed even
        # if token_audits failed — previously this resent the same card
        # every cycle.
        calls = self._run_two_cycles(neon_ok=False, telegram_ok=True)
        self.assertEqual(calls["hunts"], 2)
        self.assertEqual(calls["neon"], 1, "audit persist attempted once (best-effort)")
        self.assertEqual(calls["telegram"], 1, "delivered card must never be resent")
        self.assertEqual(calls["neon_kwargs"].get("execution_mode"), "paper")

    def test_failed_telegram_delivery_stays_pending_without_immediate_resend(self):
        calls = self._run_two_cycles(neon_ok=True, telegram_ok=False)
        self.assertEqual(calls["hunts"], 2)
        self.assertEqual(calls["neon"], 1)
        self.assertEqual(calls["telegram"], 1, "pending retry delay, not next cycle")

    def test_discovery_throttle_holds_extra_gems_pending(self):
        calls = {"neon": 0, "telegram": 0}
        gem1 = _fake_gem(address="Addr111", symbol="ONE")
        gem2 = _fake_gem(address="Addr222", symbol="TWO")

        class FakeNeon:
            is_configured = True

            def record_token_audit(self, **kw):
                calls["neon"] += 1
                return True

        class FakeDispatcher:
            def send_telegram(self, text, reply_markup=None):
                calls["telegram"] += 1
                return True

        def fake_sleep(_secs):
            raise KeyboardInterrupt

        with TemporaryDirectory() as tmp:
            reg = MemeTokenRegistry(local_path=Path(tmp) / "meme_tokens.json")
            with mock.patch.object(worker, "get_meme_registry", lambda: reg), \
                 mock.patch.object(worker, "AlertDispatcher", FakeDispatcher), \
                 mock.patch.object(worker, "get_neon_client", lambda: FakeNeon()), \
                 mock.patch.object(worker, "hunt_safe_memecoins", lambda **kw: [gem1, gem2]), \
                 mock.patch.object(worker.settings, "telegram_bot_token", "x"), \
                 mock.patch.object(worker.settings, "telegram_chat_id", "y"), \
                 mock.patch.object(worker.time, "sleep", fake_sleep):
                with self.assertRaises(KeyboardInterrupt):
                    worker.run_continuous_meme_worker(poll_interval_seconds=25)
            self.assertEqual(calls["telegram"], 1, "throttle: one discovery card per cooldown window")
            first = reg.get("Addr111")
            second = reg.get("Addr222")
            self.assertIsNotNone(first)
            self.assertEqual(first.alert_count, 1)
            self.assertIsNotNone(second)
            self.assertEqual(second.alert_count, 0, "second gem held pending, not carded")

    def test_successful_delivery_marks_seen_once(self):
        calls = self._run_two_cycles(neon_ok=True, telegram_ok=True)
        self.assertEqual(calls["hunts"], 2)
        self.assertEqual(calls["neon"], 1)
        self.assertEqual(calls["telegram"], 1)

    def test_telegram_text_escapes_untrusted_fields_and_says_paper(self):
        gem = _fake_gem()  # dex_id=None exercises the audit B9 path too
        text, keyboard = worker._telegram_for_gem(gem, 90, "paper")
        self.assertIn("Evil &lt;b&gt;Token&lt;/b&gt; &amp; Co", text)
        self.assertNotIn("Evil <b>Token</b>", text)
        self.assertIn("EVL&lt;", text)
        self.assertIn("PAPER — simulation only", text)
        self.assertIn("<b>DEX:</b> UNKNOWN", text)
        self.assertNotIn("Snipe $10", keyboard["inline_keyboard"][0][0]["text"])


class TestIntervalParsing(unittest.TestCase):
    def test_parse_poll_interval(self):
        self.assertEqual(worker.parse_poll_interval(None), 25)
        self.assertEqual(worker.parse_poll_interval(""), 25)
        self.assertEqual(worker.parse_poll_interval("abc"), 25)
        self.assertEqual(worker.parse_poll_interval("0"), worker.MIN_POLL_INTERVAL_SECONDS)
        self.assertEqual(worker.parse_poll_interval("-5"), worker.MIN_POLL_INTERVAL_SECONDS)
        self.assertEqual(worker.parse_poll_interval("99999"), worker.MAX_POLL_INTERVAL_SECONDS)
        self.assertEqual(worker.parse_poll_interval("30"), 30)

    def test_parse_discovery_throttle(self):
        self.assertEqual(worker.parse_discovery_cooldown(None), 300)
        self.assertEqual(worker.parse_discovery_cooldown("abc"), 300)
        self.assertEqual(worker.parse_discovery_cooldown("0"), 0)
        self.assertEqual(worker.parse_discovery_cooldown("-5"), 0)
        self.assertEqual(worker.parse_discovery_cooldown("999999"), 86400)
        self.assertEqual(worker.parse_discovery_cooldown("60"), 60)
        self.assertEqual(worker.parse_discovery_alerts_per_hour(None), 6)
        self.assertEqual(worker.parse_discovery_alerts_per_hour("abc"), 6)
        self.assertEqual(worker.parse_discovery_alerts_per_hour("0"), 1)
        self.assertEqual(worker.parse_discovery_alerts_per_hour("999999"), 10000)
        self.assertEqual(worker.parse_discovery_alerts_per_hour("3"), 3)

    def test_autonomous_fast_seek_throttle(self):
        # Owner 2026-12-31: in Autonomous mode memes seek human approval
        # faster — tighter cooldown/retry, higher hourly cap. Human
        # approval remains the gate; only alert speed changes.
        eff = worker.effective_discovery_throttle
        self.assertEqual(eff("autonomous", 300, 6), (60, 20))
        self.assertEqual(eff("AUTONOMOUS", 300, 6), (60, 20))
        # Env tighter than the fast-seek profile is respected (autonomous
        # can tighten the base, never loosen past env).
        self.assertEqual(eff("autonomous", 30, 100), (30, 100))
        self.assertEqual(eff("autonomous", 0, 6), (0, 20))
        # Every other / unknown mode: today's behaviour, unchanged.
        self.assertEqual(eff("copilot", 300, 6), (300, 6))
        self.assertEqual(eff("expert", 300, 6), (300, 6))
        self.assertEqual(eff(None, 300, 6), (300, 6))
        self.assertEqual(eff("garbage", 300, 6), (300, 6))
        self.assertEqual(
            worker.effective_pending_retry_seconds("autonomous"), 60)
        self.assertEqual(
            worker.effective_pending_retry_seconds("copilot"), 300)
        self.assertEqual(
            worker.effective_pending_retry_seconds(None), 300)


class _FakeThread:
    def __init__(self, alive):
        self._alive = alive

    def is_alive(self):
        return self._alive


class TestHonestHealth(unittest.TestCase):
    def test_dead_worker_is_degraded_not_healthy(self):
        import render_entry

        saved = dict(worker._WORKER_STATUS)
        try:
            worker._WORKER_STATUS.update({
                "last_success_at": time.time(),
                "cycles_completed": 3,
                "last_error": None,
            })
            code, payload = render_entry.get_health_payload(_FakeThread(alive=False))
            self.assertEqual(code, 503)
            self.assertEqual(payload["status"], "DEGRADED")
            self.assertFalse(payload["worker_active"])
        finally:
            worker._WORKER_STATUS.update(saved)

    def test_startup_grace_before_first_cycle(self):
        import render_entry

        saved = dict(worker._WORKER_STATUS)
        try:
            now = time.time()
            worker._WORKER_STATUS.update({
                "started_at": now,
                "last_success_at": None,
                "cycles_completed": 0,
                "last_error": None,
            })
            code, payload = render_entry.get_health_payload(_FakeThread(alive=True), now=now)
            self.assertEqual(code, 200)
            self.assertEqual(payload["status"], "HEALTHY")
            self.assertTrue(payload["worker_startup_grace"])

            # Same state, long past the grace window with no success → degraded.
            code, payload = render_entry.get_health_payload(_FakeThread(alive=True), now=now + 100_000)
            self.assertEqual(code, 503)
            self.assertEqual(payload["status"], "DEGRADED")
        finally:
            worker._WORKER_STATUS.update(saved)

    def test_live_worker_with_fresh_cycle_is_healthy(self):
        import render_entry

        saved = dict(worker._WORKER_STATUS)
        try:
            worker._WORKER_STATUS.update({
                "last_success_at": time.time(),
                "cycles_completed": 3,
                "last_error": None,
            })
            code, payload = render_entry.get_health_payload(_FakeThread(alive=True))
            self.assertEqual(code, 200)
            self.assertEqual(payload["status"], "HEALTHY")
            self.assertTrue(payload["worker_active"])
        finally:
            worker._WORKER_STATUS.update(saved)

    def test_render_entry_serves_api_and_health_on_same_port(self):
        # Regression: render_entry used to return health JSON for every
        # path and never start the API, so the deployed dashboard could
        # never read /api/status (permanent ENGINE OFFLINE).
        import render_entry
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer

        saved_status = dict(worker._WORKER_STATUS)
        saved_thread = render_entry.CombinedHandler.worker_thread
        server = ThreadingHTTPServer(("127.0.0.1", 0), render_entry.CombinedHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        try:
            worker._WORKER_STATUS.update({
                "started_at": time.time(),
                "last_success_at": time.time(),
                "cycles_completed": 1,
                "last_error": None,
            })
            render_entry.CombinedHandler.worker_thread = _FakeThread(alive=True)
            thread.start()

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as resp:
                health = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(health["status"], "HEALTHY")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=5) as resp:
                status_payload = json.loads(resp.read().decode("utf-8"))
            self.assertIn("execution_mode", status_payload)
            self.assertIn("wallet_balance", status_payload)
        finally:
            server.shutdown()
            server.server_close()
            render_entry.CombinedHandler.worker_thread = saved_thread
            worker._WORKER_STATUS.update(saved_status)


if __name__ == "__main__":
    unittest.main()
