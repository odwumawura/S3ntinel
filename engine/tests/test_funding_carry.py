import unittest
from s3ntinel.config import Settings
from s3ntinel.strategies.funding_carry import FundingRateCarryHarvester, CarryPosition


class TestFundingCarryStrategy(unittest.TestCase):
    def test_evaluate_and_accrue_settlement(self):
        s = Settings(initial_equity=100.0, max_system_exposure_pct=20.0)
        harvester = FundingRateCarryHarvester(s, min_annualized_yield_pct=12.0)

        # 1. High funding rate: +0.02% per 8h -> Annualized = 0.02 * 3 * 365 = 21.9%
        res = harvester.evaluate_opportunity(0.02, spot_price=45000.0, equity=100.0)
        self.assertTrue(res["eligible"])
        self.assertEqual(res["total_capital_usd"], 20.0)  # Capped at 20%
        self.assertEqual(res["spot_leg_usd"], 10.0)
        self.assertEqual(res["perp_short_leg_usd"], 10.0)

        # 2. Open paired position
        pos = harvester.open_carry_position(res, spot_price=45000.0, perp_price=45020.0)
        self.assertIsInstance(pos, CarryPosition)
        self.assertEqual(pos.status, "ACTIVE")
        self.assertEqual(pos.collected_yield_usd, 0.0)

        # 3. Simulate 8-hour funding settlement (+0.02%)
        pos, payout = harvester.accrue_settlement(pos, 0.02)
        # Payout = $10 perp leg * 0.0002 = $0.002
        self.assertAlmostEqual(payout, 0.002, delta=0.0001)
        self.assertEqual(pos.payout_count, 1)

        # 4. Low funding rate: +0.005% per 8h -> Annualized = 5.475% (< 12% threshold)
        low_res = harvester.evaluate_opportunity(0.005, spot_price=45000.0, equity=100.0)
        self.assertFalse(low_res["eligible"])


if __name__ == "__main__":
    unittest.main()
