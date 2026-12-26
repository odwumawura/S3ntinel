import io
import json
import unittest
from unittest import mock
from s3ntinel.modes.sniper import scanner
from s3ntinel.modes.sniper import executor as sniper_executor
from s3ntinel.modes.sniper.scanner import scan_onchain_token, TokenAuditReport
from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor, MoonbagPosition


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
    rug = json.dumps({"token": {}, "markets": [{"lp": {"lpLockedPct": 95.0}}]}).encode()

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

    def test_moonbag_executor_lifecycle(self):
        executor = MoonbagSniperExecutor(max_micro_risk_usd=10.0)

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


if __name__ == "__main__":
    unittest.main()
