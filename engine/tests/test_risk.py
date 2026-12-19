import unittest
from datetime import date
from s3ntinel.config import Settings
from s3ntinel.risk.manager import RiskManager


class TestRiskManager(unittest.TestCase):
    def test_20_percent_system_ceiling(self):
        # Even if raw calculation gives $50, system-wide 20% ceiling clamps it to $20 on a $100 account
        s = Settings(initial_equity=100.0, risk_per_trade_pct=1.0, max_system_exposure_pct=20.0, initial_stop_atr_mult=2.0)
        rm = RiskManager(s)
        dec = rm.check_entry(equity=100.0, open_positions=0, price=60000.0, atr=600.0, signal=1)
        self.assertTrue(dec.approved)
        self.assertAlmostEqual(dec.qty_usd, 20.0, delta=0.1)  # Strictly clamped to $20!
        self.assertAlmostEqual(dec.stop_price, 58800.0, delta=1.0)

    def test_custom_trader_risk_pct(self):
        # Trader chooses 0.5% risk
        s = Settings(initial_equity=1000.0, max_system_exposure_pct=20.0, initial_stop_atr_mult=2.0)
        rm = RiskManager(s)
        # Price = 60000, atr = 1200 (2x ATR = 2400 = 4% stop)
        # Risk 0.5% of $1000 = $5.00
        # Qty = $5.00 / 0.04 = $125.00 (which is <= 20% of $1000 = $200)
        dec = rm.check_entry(equity=1000.0, open_positions=0, price=60000.0, atr=1200.0, signal=1, custom_risk_pct=0.5)
        self.assertTrue(dec.approved)
        self.assertAlmostEqual(dec.qty_usd, 125.0, delta=1.0)

    def test_circuit_breaker_reset(self):
        s = Settings(initial_equity=100.0, max_daily_loss_pct=3.0)
        rm = RiskManager(s)
        day1 = date(2026, 12, 1)

        dec1 = rm.check_entry(equity=100.0, open_positions=0, price=60000.0, atr=600.0, signal=1, calendar_day=day1)
        self.assertTrue(dec1.approved)

        # 3.5% daily drawdown triggers circuit breaker
        dec2 = rm.check_entry(equity=96.5, open_positions=0, price=60000.0, atr=600.0, signal=1, calendar_day=day1)
        self.assertFalse(dec2.approved)
        self.assertTrue(rm.kill_switch)

        # Next calendar day resets circuit breaker
        day2 = date(2026, 12, 2)
        dec3 = rm.check_entry(equity=96.5, open_positions=0, price=60000.0, atr=600.0, signal=1, calendar_day=day2)
        self.assertTrue(dec3.approved)
        self.assertFalse(rm.kill_switch)

    def test_trailing_stop_logic(self):
        s = Settings(breakeven_r_mult=1.5, trailing_atr_mult=2.5, fee_pct=0.1)
        rm = RiskManager(s)
        entry = 60000.0
        initial_stop = 58800.0
        atr = 600.0

        st1 = rm.update_trailing_stop(entry, 60600.0, initial_stop, atr, signal=1)
        self.assertGreaterEqual(st1, initial_stop)

        st2 = rm.update_trailing_stop(entry, 62400.0, st1, atr, signal=1)
        self.assertGreaterEqual(st2, 60900.0)
        self.assertGreater(st2, entry)


if __name__ == "__main__":
    unittest.main()
