import unittest
from s3ntinel.config import Settings


class TestRiskConfigHardCeilings(unittest.TestCase):
    def test_hard_ceilings_enforcement(self):
        s = Settings()

        # 1. Normal configuration within bounds
        p1 = s.update_risk_profile({"risk_per_trade_pct": 2.0, "max_system_exposure_pct": 30.0})
        self.assertEqual(p1["risk_per_trade_pct"], 2.0)
        self.assertEqual(p1["max_system_exposure_pct"], 30.0)

        # 2. Dangerous configuration exceeding ceilings (e.g. 15% risk, 85% exposure)
        p2 = s.update_risk_profile({"risk_per_trade_pct": 15.0, "max_system_exposure_pct": 85.0})
        # Must be strictly clamped to hard ceilings!
        self.assertEqual(p2["risk_per_trade_pct"], 5.0)  # Clamped to 5.0% max!
        self.assertEqual(p2["max_system_exposure_pct"], 50.0)  # Clamped to 50.0% max!

        # 3. Floor clamps (e.g. negative or 0% risk)
        p3 = s.update_risk_profile({"risk_per_trade_pct": 0.05, "max_system_exposure_pct": 2.0})
        self.assertEqual(p3["risk_per_trade_pct"], 0.25)  # Clamped to 0.25% floor
        self.assertEqual(p3["max_system_exposure_pct"], 10.0)  # Clamped to 10.0% floor

        # Reset back to default
        s.update_risk_profile({"risk_per_trade_pct": 1.0, "max_system_exposure_pct": 20.0, "max_daily_loss_pct": 3.0, "max_open_positions": 3})


if __name__ == "__main__":
    unittest.main()
