"""Meme Phase 3: early detection (creation feed + research wiring).

Newest pump.fun creations join the profit-hunt audit pool behind
the same safety gates (lower creation liquidity floor — bonding
curves start near zero), and an early-audit list feeds ONLY the
research-plane shadow detectors. Trending order and governed
gates are unchanged. Latency honesty: polling + indexing lag
means minutes-early, not slot-0; the audit still decides.
"""
import io
import json
import unittest
import urllib.error
from types import SimpleNamespace
from unittest import mock

from s3ntinel.modes.sniper import hunter
from s3ntinel.modes.sniper.detectors import DetectorCandidate, evaluate_bonding_curve
from s3ntinel.modes.sniper.hunter import (
    fetch_creation_candidates,
    hunt_early_candidates,
    hunt_safe_memecoins,
)


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _report(symbol, liq, mom, risk=10, honeypot=False, price=0.01):
    return SimpleNamespace(
        address=f"addr-{symbol}", symbol=symbol, name=symbol,
        is_honeypot=honeypot, risk_score=risk, liquidity_usd=liq,
        momentum_score=mom, price_usd=price)


class TestFetchCreationCandidates(unittest.TestCase):
    def _fetch(self, payload):
        raw = json.dumps(payload).encode("utf-8")
        with mock.patch("s3ntinel.modes.sniper.hunter.urllib.request.urlopen",
                        return_value=_FakeResp(raw)):
            return fetch_creation_candidates(limit=8)

    def test_filters_and_dedupes(self):
        out = self._fetch([
            {"mint": "A1", "name": "One", "symbol": "ONE", "complete": False},
            {"mint": "A2", "complete": True},
            {"name": "NoMint", "complete": False},
            {"mint": "A1", "complete": False},
            {"mint": "A3", "nsfw": True, "complete": False},
            "not-a-dict",
            {"mint": "A4", "complete": False},
        ])
        self.assertEqual([c["address"] for c in out], ["A1", "A4"])
        self.assertTrue(all(c["source"] == "pumpfun_creation" for c in out))

    def test_failures_are_empty_not_exceptions(self):
        with mock.patch("s3ntinel.modes.sniper.hunter.urllib.request.urlopen",
                        side_effect=urllib.error.URLError("down")):
            self.assertEqual(fetch_creation_candidates(), [])
        self.assertEqual(self._fetch({"not": "a list"}), [])


class TestHuntSafeComposition(unittest.TestCase):
    def test_creation_coins_join_pool_behind_same_gates(self):
        boosted = [{"address": f"addr-B{i}", "source": "dex_boosted"}
                   for i in range(1, 9)]
        creation = [{"address": "addr-E1", "source": "pumpfun_creation"},
                    {"address": "addr-E2", "source": "pumpfun_creation"},
                    {"address": "addr-B1", "source": "pumpfun_creation"}]
        reports = {
            "addr-B1": _report("B1", 50_000.0, 10.0),
            "addr-B2": _report("B2", 3_000.0, 90.0),   # below std floor
            "addr-B3": _report("B3", 50_000.0, 5.0),
            "addr-B4": _report("B4", 50_000.0, 4.0),
            "addr-B5": _report("B5", 50_000.0, 3.0),
            "addr-B6": _report("B6", 50_000.0, 2.0),
            "addr-E1": _report("E1", 3_000.0, 50.0),   # creation floor ok
            "addr-E2": _report("E2", 1_000.0, 99.0),   # below creation floor
        }
        calls = []

        def _scan(addr):
            calls.append(addr)
            return reports[addr]

        with mock.patch.object(hunter, "fetch_latest_dex_tokens",
                               return_value=boosted), \
             mock.patch.object(hunter, "fetch_creation_candidates",
                               return_value=creation), \
             mock.patch.object(hunter, "scan_onchain_token",
                               side_effect=_scan):
            gems = hunt_safe_memecoins()
        self.assertEqual([g.symbol for g in gems], ["E1", "B1", "B3", "B4"])
        self.assertEqual(calls.count("addr-B1"), 1)   # deduped across sources
        self.assertNotIn("addr-B7", calls)            # pool cap respected
        self.assertNotIn("addr-B8", calls)


class TestHuntEarlyCandidates(unittest.TestCase):
    def test_gates_and_exclusions(self):
        creation = [{"address": f"addr-E{i}", "source": "pumpfun_creation"}
                    for i in (1, 2, 3, 4)]
        reports = {
            "addr-E1": _report("E1", 3_000.0, 50.0),
            "addr-E2": _report("E2", 9_000.0, 80.0, honeypot=True),
            "addr-E3": _report("E3", 1_000.0, 90.0),
        }

        def _scan(addr):
            if addr == "addr-E4":
                raise RuntimeError("audit blew up")
            return reports[addr]

        with mock.patch.object(hunter, "fetch_creation_candidates",
                               return_value=creation), \
             mock.patch.object(hunter, "scan_onchain_token",
                               side_effect=_scan):
            self.assertEqual(
                [r.symbol for r in hunt_early_candidates()], ["E1"])
            self.assertEqual(
                hunt_early_candidates(exclude_addresses={"addr-E1"}), [])


class TestDetectorIntegration(unittest.TestCase):
    def test_early_report_feeds_bonding_detector(self):
        report = SimpleNamespace(
            chain="solana", dex_id="pump.fun", market_cap_usd=80_000.0,
            fdv_usd=None, liquidity_usd=5_000.0, pair_age_seconds=600.0,
            buys_5m=30, sells_5m=10, volume_5m_usd=3_000.0,
            price_change_1h_pct=10.0)
        eligible, reasons, fit = evaluate_bonding_curve(
            DetectorCandidate.from_report(report))
        self.assertTrue(eligible, reasons)
        self.assertGreater(fit, 0.0)


if __name__ == "__main__":
    unittest.main()
