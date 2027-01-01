import io
import json
import unittest
from unittest import mock
from s3ntinel.modes.sniper import scanner
from s3ntinel.modes.sniper import executor as sniper_executor
from s3ntinel.modes.sniper.scanner import scan_onchain_token, TokenAuditReport
from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor, MoonbagPosition
from pathlib import Path as _JournalTestPath
from tempfile import mkdtemp as _journal_test_tmp
from s3ntinel.execution.journal import ExecutionJournal as _JournalTestWriter
# Journal isolation: executor lifecycle tests must never append
# fake trades to the real outputs/journal.jsonl (they surfaced
# in the dashboard Journal as +$13.65 'bot trades').
sniper_executor.journal = _JournalTestWriter(_JournalTestPath(_journal_test_tmp()) / "journal.jsonl")


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _mocked_upstreams():
    """Deterministic DexScreener+RugCheck doubles (no live network)."""
    dex = json.dumps({"pairs": [{
        "baseToken": {"name": "Bonk", "symbol": "BONK"},
        "chainId": "solana", "priceUsd": "0.00002",
        "liquidity": {"usd": 50000}, "fdv": 1000000, "volume": {"h24": 90000},
        "pairAddress": "pair-bonk", "dexId": "raydium",
    }]}).encode()
    rug = json.dumps({
        "tokenInfo": {"mintAuthority": None, "freezeAuthority": None},
        "markets": [{"lp": {"lpLockedPct": 95.0}}],
    }).encode()

    def fake(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        return _FakeResp(dex if "dexscreener" in url else rug)

    return fake


class TestSniperMode(unittest.TestCase):
    def setUp(self):
        # The executor's pre-flight audit is network-backed; stub it so the
        # lifecycle test is deterministic offline. (With fail-closed
        # scanning, an unreachable audit now correctly BLOCKS the snipe —
        # audit B1 — so the old live-network behaviour cannot be relied on.)
        safe_report = TokenAuditReport(
            address="DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
            name="Bonk", symbol="BONK", chain="solana",
            price_usd=0.02, liquidity_usd=50000.0, fdv_usd=1000000.0,
            volume_24h_usd=90000.0, pair_address="pair-bonk", dex_id="raydium",
            risk_score=10, risk_level="SAFE",
            mint_authority=None, freeze_authority=None, is_honeypot=False,
            red_flags=[], green_flags=[],
        )
        patcher = mock.patch.object(sniper_executor, "scan_onchain_token", return_value=safe_report)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_token_audit_scanner(self):
        # Scan BONK mint address (mocked upstreams — offline-safe)
        bonk_addr = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
        with mock.patch.object(scanner.urllib.request, "urlopen", side_effect=_mocked_upstreams()):
            report = scan_onchain_token(bonk_addr)

        self.assertIsInstance(report, TokenAuditReport)
        self.assertEqual(report.address, bonk_addr)
        self.assertIsInstance(report.risk_score, int)
        self.assertIn(report.risk_level, ("SAFE", "CAUTION", "RISKY", "CRITICAL_RUG"))
        self.assertFalse(report.is_honeypot)
        self.assertTrue(report.authorities_verified)

    def test_moonbag_executor_lifecycle(self):
        # quote_fn=None-returning keeps the C2 fill on the offline
        # CPMM path (liquidity $50k in the fixture) — no live network.
        executor = MoonbagSniperExecutor(max_micro_risk_usd=10.0,
                                         quote_fn=lambda *_a, **_k: None)

        # 1. Prepare snipe with $15 -> should be clamped to $10 max quarantined cap
        prep = executor.prepare_snipe("DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", amount_usd=15.0)
        self.assertTrue(prep["approved"])
        self.assertEqual(prep["amount_usd"], 10.0)

        # 2. Execute Snipe
        pos = executor.execute_snipe(prep)
        self.assertIsInstance(pos, MoonbagPosition)
        self.assertEqual(pos.status, "ACTIVE")
        self.assertFalse(pos.capital_recovered)

        entry_price = pos.entry_price_usd

        # 3. Simulate 2.1x pump (+110%) -> Level 1 Moonbag rule: Sells 50% to recover initial $10!
        pos, ev1 = executor.update_moonbag(pos, entry_price * 2.1)
        self.assertIsNotNone(ev1)
        self.assertEqual(ev1["action"], "CAPITAL_RECOVERED_AT_2X")
        self.assertTrue(pos.capital_recovered)
        self.assertEqual(pos.status, "FREE_MOONBAG")

        # 4. Simulate continuation to 3.5x
        pos, _ = executor.update_moonbag(pos, entry_price * 3.5)
        # Trailing stop should be locked at least at 80% of peak (20% trailing band)
        expected_stop = (entry_price * 3.5) * 0.80
        self.assertGreaterEqual(pos.trailing_stop_usd, expected_stop)

        # 5. Price pulls back and hits trailing stop -> cleanly closes with profit!
        pos, ev2 = executor.update_moonbag(pos, pos.trailing_stop_usd - 1e-12)
        self.assertEqual(pos.status, "CLOSED")
        self.assertIsNotNone(ev2)
        self.assertEqual(ev2["action"], "MOONBAG_EXITED")
        self.assertGreater(ev2["net_profit_usd"], 0.0)



def _dex_bytes():
    return json.dumps({"pairs": [{
        "baseToken": {"name": "Bonk", "symbol": "BONK", "address": "MintA"},
        "chainId": "solana", "priceUsd": "0.00002",
        "liquidity": {"usd": 50000}, "fdv": 1000000, "volume": {"h24": 90000},
        "pairAddress": "pair-bonk", "dexId": "raydium",
    }]}).encode()


def _rug_router(rug_payload=None, rug_exc=None):
    def fake(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "jup.ag" in url:
            # C1: passing Jupiter quotes (sell returns ~90% of spend)
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(url).query)
            if (q.get("inputMint") or [""])[0] == "So11111111111111111111111111111111111111112":
                return _FakeResp(json.dumps(
                    {"outAmount": "2000000000", "priceImpactPct": "0.001"}).encode())
            return _FakeResp(json.dumps(
                {"outAmount": "9000000", "priceImpactPct": "0.01"}).encode())
        if "dexscreener" in url:
            return _FakeResp(_dex_bytes())
        if rug_exc is not None:
            raise rug_exc
        payload = dict(rug_payload or {})
        # C1 probe evidence defaults so authority-focused tests keep
        # their exact-score intent (holders verified, no danger risks).
        payload.setdefault("risks", [])
        payload.setdefault("topHolders", [{"owner": "HolderW1", "pct": 2.0}])
        return _FakeResp(json.dumps(payload).encode())
    return fake


class TestRugCheckParsing(unittest.TestCase):
    """M2.1: RugCheck authority parsing must fail closed.

    Regression context: the scanner read only rug_data["token"] while
    RugCheck reports carry tokenInfo — authorities always parsed as
    None and were scored as "renounced" (fail-open). Absent keys must
    now score as UNVERIFIED (>=80 hard block), never as renounced.
    """

    def _scan(self, rug_payload=None, rug_exc=None):
        with mock.patch.object(scanner.urllib.request, "urlopen",
                               side_effect=_rug_router(rug_payload, rug_exc)):
            return scan_onchain_token("MintA")

    def test_tokeninfo_both_renounced_verified(self):
        report = self._scan({
            "tokenInfo": {"mintAuthority": None, "freezeAuthority": None},
            "markets": [{"lp": {"lpLockedPct": 95.0}}],
        })
        self.assertTrue(report.authorities_verified)
        self.assertEqual(report.risk_score, 10)
        self.assertTrue(any("Renounced" in g for g in report.green_flags))
        self.assertFalse(report.is_honeypot)

    def test_tokeninfo_freeze_active_is_honeypot(self):
        report = self._scan({
            "tokenInfo": {"mintAuthority": None, "freezeAuthority": "SomeAddr111"},
            "markets": [{"lp": {"lpLockedPct": 95.0}}],
        })
        self.assertTrue(report.authorities_verified)
        self.assertTrue(report.is_honeypot)
        self.assertEqual(report.risk_score, 50)  # base 10 + freeze 40
        self.assertTrue(any("Freeze Authority is ACTIVE" in r for r in report.red_flags))

    def test_absent_authority_keys_block_not_renounced(self):
        report = self._scan({"tokenInfo": {}, "markets": [{"lp": {"lpLockedPct": 95.0}}]})
        self.assertFalse(report.authorities_verified)
        self.assertGreaterEqual(report.risk_score, 80)  # executor hard block
        self.assertFalse(any("Renounced" in g or "No Freeze Authority" in g
                             for g in report.green_flags))
        self.assertTrue(any("missing mint/freeze" in r for r in report.red_flags))

    def test_legacy_token_shape_and_top_level_shape_still_parse(self):
        legacy = self._scan({
            "token": {"mintAuthority": None, "freezeAuthority": None},
            "markets": [{"lp": {"lpLockedPct": 95.0}}],
        })
        self.assertTrue(legacy.authorities_verified)
        top = self._scan({
            "mintAuthority": None, "freezeAuthority": None,
            "markets": [{"lp": {"lpLockedPct": 95.0}}],
        })
        self.assertTrue(top.authorities_verified)

    def test_http_error_is_unverified_with_diagnostic(self):
        import urllib.error
        err = urllib.error.HTTPError("https://api.rugcheck.xyz/x", 429, "Too Many Requests", {}, None)
        report = self._scan(rug_exc=err)
        self.assertFalse(report.authorities_verified)
        self.assertGreaterEqual(report.risk_score, 80)
        self.assertTrue(any("HTTP 429" in r for r in report.red_flags))

if __name__ == "__main__":
    unittest.main()
