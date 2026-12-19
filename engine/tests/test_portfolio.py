import unittest
from s3ntinel.config import Settings
from s3ntinel.risk.manager import RiskManager


class TestMultiAssetPortfolioRisk(unittest.TestCase):
    def test_multi_asset_exposure_budget_and_ceiling(self):
        s = Settings(initial_equity=100.0, max_system_exposure_pct=20.0, max_open_positions=3, min_notional_usd=5.0)
        rm = RiskManager(s)

        # Asset 1 (BTC): $100 equity, 0 open positions, current exposure = $0
        dec1 = rm.check_entry(equity=100.0, open_positions=0, price=50000.0, atr=500.0, signal=1, current_exposure_usd=0.0)
        self.assertTrue(dec1.approved)
        # Position 1 size clamped to $20 max
        self.assertAlmostEqual(dec1.qty_usd, 20.0, delta=0.1)

        # Suppose trader allocates $10 to BTC:
        current_exposure = 10.0

        # Asset 2 (ETH): 1 open position, current exposure = $10
        dec2 = rm.check_entry(equity=100.0, open_positions=1, price=3000.0, atr=30.0, signal=1, current_exposure_usd=current_exposure)
        self.assertTrue(dec2.approved)
        # Position 2 is clamped to remaining budget ($20 - $10 = $10)
        self.assertAlmostEqual(dec2.qty_usd, 10.0, delta=0.1)

        # Now total exposure is $20.0 (100% of 20% cap)
        current_exposure = 20.0

        # Asset 3 (SOL): 2 open positions, remaining budget = $0
        dec3 = rm.check_entry(equity=100.0, open_positions=2, price=100.0, atr=1.0, signal=1, current_exposure_usd=current_exposure)
        self.assertFalse(dec3.approved)
        self.assertIn("portfolio exposure ceiling reached", dec3.reason)

        # Max open positions check (if 3 open positions reached)
        dec4 = rm.check_entry(equity=100.0, open_positions=3, price=100.0, atr=1.0, signal=1, current_exposure_usd=15.0)
        self.assertFalse(dec4.approved)
        self.assertIn("max open positions reached", dec4.reason)


if __name__ == "__main__":
    unittest.main()
