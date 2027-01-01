"""Wider meme perception (§12 backlog #1, probe-gated evidence).

Presence/identity fields parsed from the DexScreener pair payload
(socials/websites/image, boosts, labels) + txn-activity
acceleration. Contract: absent = None (unknown, never guessed),
present-but-empty is a measured zero/false, link URLs are COUNTED
never fetched, and perception NEVER enters risk_score.
"""
import io
import json
import unittest
from unittest import mock

from s3ntinel.modes.sniper import scanner
from s3ntinel.modes.sniper.scanner import (
    compute_activity_acceleration,
    parse_perception_fields,
)


class TestParsePerception(unittest.TestCase):
    def test_full_payload(self):
        pair = {
            "info": {
                "imageUrl": "https://img.example/x.png",
                "socials": [{"type": "twitter", "url": "https://x.example/a"},
                            {"type": "telegram", "url": "https://t.example/a"},
                            {"type": "discord"}],  # no url: not counted
                "websites": [{"url": "https://site.example"}],
            },
            "boosts": {"active": 3},
            "labels": ["pumped", "  padded  "],
        }
        got = parse_perception_fields(pair)
        self.assertEqual(got["social_link_count"], 2)
        self.assertIs(got["website_present"], True)
        self.assertIs(got["has_image"], True)
        self.assertIs(got["boost_active"], True)
        self.assertEqual(got["pair_labels"], ["pumped", "padded"])

    def test_present_but_empty_is_measured(self):
        pair = {"info": {"imageUrl": "", "socials": [], "websites": []},
                "boosts": {"active": 0}, "labels": []}
        got = parse_perception_fields(pair)
        self.assertEqual(got["social_link_count"], 0)
        self.assertIs(got["website_present"], False)
        self.assertIs(got["has_image"], False)
        self.assertIs(got["boost_active"], False)
        self.assertEqual(got["pair_labels"], [])

    def test_absent_and_malformed_are_unknown(self):
        for pair in ({}, {"info": "nope"}, {"info": {"socials": "x"}},
                     {"boosts": {"active": "lots"}}, {"labels": "pumped"},
                     None, ["not", "dict"]):
            got = parse_perception_fields(pair)
            self.assertIsNone(got["social_link_count"], pair)
            self.assertIsNone(got["website_present"], pair)
            self.assertIsNone(got["has_image"], pair)
            self.assertIsNone(got["boost_active"], pair)
            self.assertIsNone(got["pair_labels"], pair)

    def test_bool_and_nonfinite_never_count_as_numbers(self):
        got = parse_perception_fields({"boosts": {"active": True}})
        self.assertIsNone(got["boost_active"])
        got = parse_perception_fields({"boosts": {"active": float("inf")}})
        self.assertIsNone(got["boost_active"])


class TestActivityAcceleration(unittest.TestCase):
    def test_steady_pace_is_one(self):
        self.assertEqual(compute_activity_acceleration(10, 10, 240, 240), 1.0)

    def test_accelerating_pace(self):
        # 120 txns in the last hour vs 240 over 24h -> 12x the avg pace.
        self.assertEqual(compute_activity_acceleration(80, 40, 120, 120), 12.0)

    def test_unknown_inputs(self):
        self.assertIsNone(compute_activity_acceleration())
        self.assertIsNone(compute_activity_acceleration(1, 1, 0, 0))
        self.assertIsNone(compute_activity_acceleration(-1, 1, 10, 10))
        self.assertIsNone(compute_activity_acceleration(True, 1, 10, 10))
        self.assertIsNone(
            compute_activity_acceleration(float("nan"), 1, 10, 10))


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _scan(pair_extra):
    pair = {
        "baseToken": {"name": "Percy", "symbol": "PERC", "address": "MintP"},
        "chainId": "solana", "priceUsd": "0.5",
        "liquidity": {"usd": 40_000}, "fdv": 300_000,
        "volume": {"h24": 90_000},
        "pairAddress": "pair-p", "dexId": "raydium",
        "txns": {"h1": {"buys": 80, "sells": 40},
                 "h24": {"buys": 120, "sells": 120}},
        "pairCreatedAt": 1_700_000_000_000,
    }
    pair.update(pair_extra)
    dex = json.dumps({"pairs": [pair]}).encode()
    rug = json.dumps({
        "tokenInfo": {"mintAuthority": None, "freezeAuthority": None},
        "markets": [{"lp": {"lpLockedPct": 95.0}}],
        "topHolders": [{"owner": "w1", "pct": 5.0}],
    }).encode()

    def fake(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        return _FakeResp(dex if "dexscreener" in url else rug)

    with mock.patch.object(scanner.urllib.request, "urlopen",
                           side_effect=fake), \
         mock.patch.object(scanner, "run_sell_sim",
                           return_value={"status": "pass",
                                         "roundtrip_pct": 99.0,
                                         "impact_pct": 0.1}):
        return scanner.scan_onchain_token("MintP")


class TestScanIntegration(unittest.TestCase):
    RICH = {
        "info": {"imageUrl": "https://img.example/x.png",
                 "socials": [{"url": "https://x.example/a"}],
                 "websites": [{"url": "https://site.example"}]},
        "boosts": {"active": 1},
        "labels": ["pumped"],
    }

    def test_fields_parsed_and_never_scored(self):
        rich = _scan(self.RICH)
        bare = _scan({})
        self.assertEqual(rich.social_link_count, 1)
        self.assertIs(rich.website_present, True)
        self.assertIs(rich.has_image, True)
        self.assertIs(rich.boost_active, True)
        self.assertEqual(rich.pair_labels, ["pumped"])
        self.assertEqual(rich.activity_acceleration, 12.0)
        self.assertIsNone(bare.social_link_count)
        self.assertIsNone(bare.website_present)
        self.assertIsNone(bare.has_image)
        self.assertIsNone(bare.boost_active)
        self.assertIsNone(bare.pair_labels)
        self.assertEqual(bare.activity_acceleration, 12.0)
        # Evidence only: identical payloads except perception fields
        # must produce identical risk scores/levels and flag sets.
        self.assertEqual(rich.risk_score, bare.risk_score)
        self.assertEqual(rich.risk_level, bare.risk_level)
        self.assertEqual(rich.red_flags, bare.red_flags)
        self.assertEqual(rich.green_flags, bare.green_flags)

    def test_report_dict_carries_fields(self):
        report = _scan(self.RICH)
        data = report.to_dict()
        self.assertEqual(data["activity_acceleration"], 12.0)
        self.assertEqual(data["pair_labels"], ["pumped"])


if __name__ == "__main__":
    unittest.main()
