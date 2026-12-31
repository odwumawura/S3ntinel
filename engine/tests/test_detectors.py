"""C3 Explorer detectors (vision §13.3): bonding-curve + migration
ports — pure gates, fail-closed on unknown inputs — plus scanner
micro-data parsing and the candidate adapter."""
import io
import json
import time
import unittest
from unittest import mock

from s3ntinel.modes.sniper import probes, scanner
from s3ntinel.modes.sniper.detectors import (
    DetectorCandidate,
    evaluate_bonding_curve,
    evaluate_migration,
)


def _cand(**over):
    base = dict(
        chain="solana", dex_id="pumpfun", market_cap_usd=200_000.0,
        liquidity_usd=30_000.0, age_seconds=900.0, buys_5m=30, sells_5m=10,
        volume_5m_usd=3_000.0, price_change_1h_pct=5.0,
    )
    base.update(over)
    return DetectorCandidate(**base)


class TestBondingCurve(unittest.TestCase):
    def test_eligible_young_token(self):
        ok, reasons, fit = evaluate_bonding_curve(_cand())
        self.assertTrue(ok, reasons)
        self.assertGreater(fit, 0.0)

    def test_non_solana_rejected(self):
        ok, reasons, _ = evaluate_bonding_curve(_cand(chain="evm"))
        self.assertFalse(ok)
        self.assertIn("not a Solana token", reasons[0])

    def test_unknown_inputs_ineligible(self):
        for field in ("market_cap_usd", "buys_5m", "volume_5m_usd",
                      "price_change_1h_pct"):
            ok, reasons, _ = evaluate_bonding_curve(_cand(**{field: None}))
            self.assertFalse(ok, field)
            self.assertTrue(any("unknown" in r for r in reasons), (field, reasons))

    def test_falling_knife_rejected(self):
        ok, reasons, _ = evaluate_bonding_curve(_cand(price_change_1h_pct=-40.0))
        self.assertFalse(ok)
        self.assertTrue(any("falling knife" in r for r in reasons))

    def test_dust_and_quiet_rejected(self):
        ok, _, _ = evaluate_bonding_curve(_cand(market_cap_usd=10_000.0))
        self.assertFalse(ok)
        ok, _, _ = evaluate_bonding_curve(_cand(buys_5m=3))
        self.assertFalse(ok)
        ok, _, _ = evaluate_bonding_curve(_cand(volume_5m_usd=50.0))
        self.assertFalse(ok)

    def test_wrong_venue_rejected(self):
        ok, reasons, _ = evaluate_bonding_curve(_cand(dex_id="somewhereelse"))
        self.assertFalse(ok)
        self.assertTrue(any("bonding-curve" in r for r in reasons))


class TestMigration(unittest.TestCase):
    def _mig(self, **over):
        base = dict(dex_id="raydium", volume_5m_usd=8_000.0)
        base.update(over)
        return _cand(**base)

    def test_eligible_recent_graduate(self):
        ok, reasons, fit = evaluate_migration(self._mig())
        self.assertTrue(ok, reasons)
        self.assertGreater(fit, 0.0)

    def test_age_window(self):
        ok, _, _ = evaluate_migration(self._mig(age_seconds=60.0))
        self.assertFalse(ok)  # inside settle window
        ok, _, _ = evaluate_migration(self._mig(age_seconds=3_600.0))
        self.assertFalse(ok)  # too late

    def test_thin_pool_and_bad_ratio_rejected(self):
        ok, _, _ = evaluate_migration(self._mig(liquidity_usd=5_000.0))
        self.assertFalse(ok)
        ok, _, _ = evaluate_migration(self._mig(sells_5m=40))  # ratio 0.75
        self.assertFalse(ok)

    def test_non_graduated_venue_rejected(self):
        ok, reasons, _ = evaluate_migration(self._mig(dex_id="pumpfun"))
        self.assertFalse(ok)
        self.assertTrue(any("graduated pool" in r for r in reasons))

    def test_unknown_inputs_ineligible(self):
        ok, reasons, _ = evaluate_migration(self._mig(age_seconds=None))
        self.assertFalse(ok)
        self.assertTrue(any("unknown" in r for r in reasons))


class TestCandidateFromReport(unittest.TestCase):
    def test_adapter_maps_and_sanitizes(self):
        class R:  # minimal report double
            chain = "solana"
            dex_id = "raydium"
            fdv_usd = 123_456.0
            liquidity_usd = float("nan")  # poisoned upstream value
            pair_age_seconds = 900.0
            buys_5m = 31
            sells_5m = 7
            volume_5m_usd = 2_500.0
            price_change_1h_pct = -2.5

        c = DetectorCandidate.from_report(R())
        # No market_cap_usd attr on this double -> fdv fallback.
        self.assertEqual(c.market_cap_usd, 123_456.0)
        self.assertIsNone(c.liquidity_usd)  # NaN sanitized to unknown
        self.assertEqual((c.buys_5m, c.sells_5m), (31, 7))
        self.assertEqual(c.price_change_1h_pct, -2.5)

    def test_adapter_prefers_true_market_cap_over_fdv(self):
        class R:
            chain = "solana"
            dex_id = "raydium"
            market_cap_usd = 55_000.0
            fdv_usd = 999_000.0
            liquidity_usd = 30_000.0

        c = DetectorCandidate.from_report(R())
        self.assertEqual(c.market_cap_usd, 55_000.0)


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestScannerMicroData(unittest.TestCase):
    def _report(self, pair_overrides=None):
        created_ms = int((time.time() - 600) * 1000)
        pair = {
            "baseToken": {"name": "Micro", "symbol": "MICRO", "address": "MintM"},
            "chainId": "solana", "priceUsd": "0.5",
            "liquidity": {"usd": 40_000}, "fdv": 300_000,
            "volume": {"h24": 90_000, "h5": 2_500.0},
            "pairAddress": "pair-m", "dexId": "raydium",
            "txns": {"h5": {"buys": 31, "sells": 7}},
            "priceChange": {"h1": 4.5},
            "pairCreatedAt": created_ms,
        }
        pair.update(pair_overrides or {})
        dex = json.dumps({"pairs": [pair]}).encode()
        rug = json.dumps({
            "tokenInfo": {"mintAuthority": None, "freezeAuthority": None},
            "risks": [],
            "markets": [{"lp": {"lpLockedPct": 95.0}}],
            "topHolders": [{"owner": "w1", "pct": 5.0}],
        }).encode()

        def fake(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "jup.ag" in url:
                from urllib.parse import parse_qs, urlparse
                q = parse_qs(urlparse(url).query)
                amount = int((q.get("amount") or ["0"])[0])
                if (q.get("inputMint") or [""])[0] == probes.SOL_MINT:
                    body = {"outAmount": "2000000000", "priceImpactPct": "0.001"}
                else:
                    body = {"outAmount": str(int(amount * 0.9)),
                            "priceImpactPct": "0.01"}
                return _FakeResp(json.dumps(body).encode())
            if "dexscreener" in url:
                return _FakeResp(dex)
            return _FakeResp(rug)

        with mock.patch.object(scanner.urllib.request, "urlopen", side_effect=fake):
            return scanner.scan_onchain_token("MintM")

    def test_micro_data_parsed(self):
        report = self._report()
        self.assertEqual(report.buys_5m, 31)
        self.assertEqual(report.sells_5m, 7)
        self.assertEqual(report.volume_5m_usd, 2_500.0)
        self.assertEqual(report.price_change_1h_pct, 4.5)
        self.assertIsNotNone(report.pair_age_seconds)
        self.assertGreater(report.pair_age_seconds, 500)
        self.assertLess(report.pair_age_seconds, 700)

    def test_missing_micro_data_is_none_not_zero(self):
        report = self._report({"txns": {}, "volume": {"h24": 5},
                               "priceChange": {}, "pairCreatedAt": None})
        self.assertIsNone(report.buys_5m)
        self.assertIsNone(report.sells_5m)
        self.assertIsNone(report.volume_5m_usd)
        self.assertIsNone(report.price_change_1h_pct)
        self.assertIsNone(report.pair_age_seconds)
        self.assertIsNone(report.market_cap_usd)

    def test_market_cap_parsed_when_present(self):
        report = self._report({"marketCap": 123_456.0})
        self.assertEqual(report.market_cap_usd, 123_456.0)


if __name__ == "__main__":
    unittest.main()
