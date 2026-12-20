import unittest
from s3ntinel.modes.sniper.scanner import scan_onchain_token, TokenAuditReport
from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor, MoonbagPosition


class TestSniperMode(unittest.TestCase):
    def test_token_audit_scanner(self):
        # Scan BONK mint address
        bonk_addr = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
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
