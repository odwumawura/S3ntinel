"""C1 safety probes (vision §13.1): Jupiter sell-sim, Token-2022 gate,
holder/creator evidence.

- probes.py parsers are pure/offline; sell-sim transport is faked at
  urllib level (no network in tests, per suite convention).
- Scanner integration: URL-routed fake DexScreener/RugCheck/Jupiter.
- Fail-closed law: sell-sim fail/unknown and Token-2022 danger reach
  the executor hard block (score >= 80 / is_honeypot) — unverified
  tokens are never guessed safe.
- Card rendering: probe lines appear when fields exist, absent
  (no crash) on older gem shapes.
"""
import io
import json
import unittest
import urllib.error
import urllib.parse
from types import SimpleNamespace
from unittest import mock

from s3ntinel.modes.sniper import probes, scanner
from s3ntinel.modes.sniper.tracking import build_meme_card

SOL = probes.SOL_MINT


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _quote_router(*, buy_out="2000000000", sell_pct=0.9, sell_fails=False,
                  buy_fails=False, impact="0.01"):
    def fake(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        amount = int((q.get("amount") or ["0"])[0])
        if (q.get("inputMint") or [""])[0] == SOL:
            if buy_fails:
                raise urllib.error.HTTPError(url, 400, "no route", None, None)
            return _FakeResp(json.dumps(
                {"outAmount": buy_out, "priceImpactPct": "0.001"}).encode())
        if sell_fails:
            raise urllib.error.HTTPError(url, 400, "no route", None, None)
        # Sell output is denominated in lamports: a clean round trip
        # returns sell_pct of the original BUY_LAMPORTS spend.
        return _FakeResp(json.dumps(
            {"outAmount": str(int(probes.BUY_LAMPORTS * sell_pct)),
             "priceImpactPct": impact}).encode())
    return fake


class TestSellSim(unittest.TestCase):
    def _run(self, **kw):
        with mock.patch.object(probes.urllib.request, "urlopen",
                               side_effect=_quote_router(**kw)):
            return probes.run_sell_sim("MintX111")

    def test_pass_round_trip(self):
        r = self._run()
        self.assertEqual(r["status"], "pass")
        self.assertEqual(r["roundtrip_pct"], 90.0)
        # impact "0.01" is a fraction -> 1.0 percent
        self.assertEqual(r["impact_pct"], 1.0)

    def test_round_trip_below_half_fails(self):
        r = self._run(sell_pct=0.4)
        self.assertEqual(r["status"], "fail")
        self.assertEqual(r["roundtrip_pct"], 40.0)

    def test_sell_quote_failure_is_fail_honeypot_class(self):
        r = self._run(sell_fails=True)
        self.assertEqual(r["status"], "fail")

    def test_no_buy_quote_is_unknown_not_pass(self):
        r = self._run(buy_fails=True)
        self.assertEqual(r["status"], "unknown")
        self.assertIsNone(r["roundtrip_pct"])

    def test_no_route_4xx_skips_fallback_host(self):
        # Hardening: a 400 no-route from lite must not burn a second
        # timed call on the v6 fallback (pair property, not host).
        calls = []

        def fake(req, timeout=None):
            calls.append(1)
            url = req.full_url if hasattr(req, "full_url") else str(req)
            raise urllib.error.HTTPError(url, 400, "no route", None, None)

        with mock.patch.object(probes.urllib.request, "urlopen",
                               side_effect=fake):
            r = probes.run_sell_sim("MintX111")
        self.assertEqual(r["status"], "unknown")
        self.assertEqual(len(calls), 1)  # lite only, no v6 attempt

    def test_impact_normalization(self):
        self.assertEqual(probes.quote_price_impact_pct({"priceImpactPct": "0.02"}), 2.0)
        self.assertEqual(probes.quote_price_impact_pct({"priceImpactPct": "2.5"}), 2.5)
        self.assertEqual(probes.quote_price_impact_pct({"priceImpactPct": 0}), 0.0)
        self.assertIsNone(probes.quote_price_impact_pct({}))
        self.assertIsNone(probes.quote_price_impact_pct(None))
        self.assertIsNone(probes.quote_price_impact_pct({"priceImpactPct": "x"}))


class TestRugcheckProbeParsing(unittest.TestCase):
    def test_token2022_danger_keywords(self):
        for name in ("Transfer Fee", "Transfer Hook Program",
                     "Permanent Delegate", "Non-Transferable",
                     "Pausable", "Default Account State"):
            out = probes.parse_rugcheck_probes(
                {"risks": [{"name": name, "level": "danger"}]})
            self.assertTrue(out["token_2022_danger"], name)

    def test_clean_risks_not_danger(self):
        out = probes.parse_rugcheck_probes(
            {"risks": [{"name": "Low Liquidity", "level": "warn"}]})
        self.assertFalse(out["token_2022_danger"])
        self.assertEqual(out["danger_extensions"], [])

    def test_missing_risks_is_unknown(self):
        self.assertIsNone(probes.parse_rugcheck_probes({})["token_2022_danger"])
        self.assertIsNone(probes.parse_rugcheck_probes(None)["token_2022_danger"])

    def test_holders_top10_and_creator(self):
        holders = [{"owner": "CreatorW", "pct": 12.0}] + [
            {"owner": f"H{i}", "pct": 5.0} for i in range(9)]
        out = probes.parse_rugcheck_probes(
            {"risks": [], "creator": "CreatorW", "topHolders": holders})
        self.assertTrue(out["holders_verified"])
        self.assertEqual(out["top10_holder_pct"], 57.0)
        self.assertEqual(out["top1_holder_pct"], 12.0)
        self.assertEqual(out["creator_address"], "CreatorW")
        self.assertEqual(out["creator_holdings_pct"], 12.0)

    def test_creator_not_in_top_holders(self):
        out = probes.parse_rugcheck_probes({
            "risks": [], "creator": "SmallCreator",
            "topHolders": [{"address": "OtherW", "percent": 3.0}]})
        self.assertEqual(out["creator_address"], "SmallCreator")
        self.assertIsNone(out["creator_holdings_pct"])
        self.assertEqual(out["top10_holder_pct"], 3.0)

    def test_fraction_shaped_holders_scaled_to_percent(self):
        # Hardening: some RugCheck surfaces return fractions
        # (0.05 = 5%). All values <=1 summing <=1 scale x100;
        # percent-shaped values (covered above) pass through.
        holders = [{"owner": "CreatorW", "pct": 0.12}] + [
            {"owner": f"H{i}", "pct": 0.05} for i in range(9)]
        out = probes.parse_rugcheck_probes(
            {"risks": [], "creator": "CreatorW", "topHolders": holders})
        self.assertEqual(out["top10_holder_pct"], 57.0)
        self.assertEqual(out["creator_holdings_pct"], 12.0)

    def test_no_holders_unverified(self):
        out = probes.parse_rugcheck_probes({"risks": [], "topHolders": []})
        self.assertFalse(out["holders_verified"])
        self.assertIsNone(out["top10_holder_pct"])


def _dex():
    return json.dumps({"pairs": [{
        "baseToken": {"name": "Probe Token", "symbol": "PRB",
                      "address": "MintX111"},
        "chainId": "solana", "priceUsd": "0.01",
        "liquidity": {"usd": 50000}, "fdv": 100000,
        "volume": {"h24": 5000}, "pairAddress": "pair1", "dexId": "pumpswap",
    }]}).encode()


def _rug(**over):
    payload = {
        "tokenInfo": {"mintAuthority": None, "freezeAuthority": None},
        "markets": [{"lp": {"lpLockedPct": 90.0}}],
        "risks": [],
        "creator": "CreatorW",
        "topHolders": [{"owner": "CreatorW", "pct": 4.0},
                       {"owner": "H2", "pct": 3.0}],
    }
    payload.update(over)
    return json.dumps(payload).encode()


class TestScannerProbeIntegration(unittest.TestCase):
    def _scan(self, *, rug=None, **quote_kw):
        router = _quote_router(**quote_kw)

        def fake(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "jup.ag" in url:
                return router(req, timeout=timeout)
            if "dexscreener" in url:
                return _FakeResp(_dex())
            return _FakeResp(rug if rug is not None else _rug())

        with mock.patch.object(scanner.urllib.request, "urlopen",
                               side_effect=fake):
            return scanner.scan_onchain_token("MintX111")

    def test_clean_token_passes_probes(self):
        rep = self._scan()
        self.assertEqual(rep.sell_sim_status, "pass")
        self.assertEqual(rep.sell_sim_roundtrip_pct, 90.0)
        self.assertFalse(rep.token_2022_danger)
        self.assertEqual(rep.top10_holder_pct, 7.0)
        self.assertEqual(rep.creator_holdings_pct, 4.0)
        self.assertLessEqual(rep.risk_score, 25)

    def test_sell_sim_fail_blocks(self):
        rep = self._scan(sell_fails=True)
        self.assertEqual(rep.sell_sim_status, "fail")
        self.assertTrue(rep.is_honeypot)
        self.assertGreaterEqual(rep.risk_score, 80)

    def test_sell_sim_unknown_blocks(self):
        rep = self._scan(buy_fails=True)
        self.assertEqual(rep.sell_sim_status, "unknown")
        self.assertGreaterEqual(rep.risk_score, 80)

    def test_token2022_danger_blocks(self):
        rep = self._scan(rug=_rug(risks=[
            {"name": "Permanent Delegate", "level": "danger"}]))
        self.assertTrue(rep.token_2022_danger)
        self.assertGreaterEqual(rep.risk_score, 80)
        self.assertTrue(any("Token-2022" in f for f in rep.red_flags))

    def test_concentrated_holders_flagged(self):
        holders = [{"owner": "Whale", "pct": 55.0}] + [
            {"owner": f"H{i}", "pct": 1.0} for i in range(9)]
        rep = self._scan(rug=_rug(topHolders=holders, creator="Whale"))
        self.assertEqual(rep.top10_holder_pct, 64.0)
        self.assertTrue(any("Top-10 holders own" in f for f in rep.red_flags))
        self.assertTrue(any("Creator still holds" in f for f in rep.red_flags))

    def test_high_sell_impact_flagged(self):
        rep = self._scan(impact="0.08")  # 8%
        self.assertEqual(rep.sell_price_impact_pct, 8.0)
        self.assertTrue(any("price impact" in f for f in rep.red_flags))


class TestCardProbeLines(unittest.TestCase):
    def _gem(self, **over):
        gem = SimpleNamespace(
            address="MintX111", name="Probe Token", symbol="PRB",
            dex_id="pumpswap", liquidity_usd=50000.0, volume_24h_usd=5.0,
            price_usd=0.01, risk_score=10, green_flags=[])
        for k, v in over.items():
            setattr(gem, k, v)
        return gem

    def test_probe_lines_rendered(self):
        gem = self._gem(sell_sim_status="pass", sell_sim_roundtrip_pct=87.0,
                        token_2022_danger=False, top10_holder_pct=43.0,
                        creator_holdings_pct=2.1)
        text, _ = build_meme_card(gem, "paper")
        self.assertIn("Sell-sim:</b> PASS", text)
        self.assertIn("87%", text)
        self.assertIn("top-10 43%", text)
        self.assertIn("creator 2.1%", text)
        self.assertNotIn("Token-2022:", text)  # only when dangerous

    def test_danger_and_fail_rendered(self):
        gem = self._gem(sell_sim_status="fail", token_2022_danger=True)
        text, _ = build_meme_card(gem, "paper")
        self.assertIn("Sell-sim:</b> FAIL", text)
        self.assertIn("Token-2022:</b> DANGEROUS", text)

    def test_older_gem_shape_no_probe_lines_no_crash(self):
        text, _ = build_meme_card(self._gem(), "paper")
        self.assertNotIn("Sell-sim:", text)
        self.assertNotIn("Holders:", text)


class TestTrackingBlindGuard(unittest.TestCase):
    """C1 hardening: a probe-blind re-audit (transient provider
    outage inflating score/honeypot from missing data) must not
    manufacture rug-death for a starred token or overwrite its
    stored audit; sighted deaths still fire."""

    def _record(self):
        return SimpleNamespace(
            address="MintX111", name="Probe Token", symbol="PRB", state="starred",
            milestones=[], baseline_price=1.0, first_seen_price=1.0,
            first_liquidity_usd=50_000.0, last_seen_at=None,
            peak_price=1.0, last_price=1.0, last_liquidity_usd=50_000.0,
            last_risk_score=10, first_risk_score=10,
            first_seen_at=0.0,
            archived_at=None, audit_details={"keep": "me"},
            touch_from_report=mock.MagicMock())

    def _run_pass(self, record, fresh):
        from s3ntinel.modes.sniper import worker
        upserts = []
        registry = SimpleNamespace(
            list_by_state=lambda s: [record] if s == "starred" else [],
            upsert=lambda rec, sync=False: upserts.append(rec))
        sent = []
        dispatcher = SimpleNamespace(
            send_telegram=lambda text, reply_markup=None: sent.append(text) or True)
        with mock.patch.object(worker, "scan_onchain_token",
                               return_value=fresh):
            worker._run_tracking_pass(registry, dispatcher, "paper", 1000.0)
        return upserts, sent

    def _fresh(self, **over):
        base = dict(price_usd=1.0, liquidity_usd=50_000.0, risk_score=90,
                    is_honeypot=True, sell_sim_status="unknown",
                    authorities_verified=False)
        base.update(over)
        return SimpleNamespace(**base)

    def test_blind_reaudit_never_archives(self):
        record = self._record()
        upserts, sent = self._run_pass(record, self._fresh())
        self.assertEqual(record.state, "starred")
        self.assertEqual(record.milestones, [])
        self.assertEqual(record.audit_details, {"keep": "me"})
        record.touch_from_report.assert_not_called()
        self.assertEqual(record.last_seen_at, 1000.0)  # throttle stamp only
        self.assertEqual(sent, [])
        self.assertTrue(upserts)

    def test_sighted_death_still_archives(self):
        record = self._record()
        fresh = self._fresh(sell_sim_status="pass", authorities_verified=True)
        self._run_pass(record, fresh)
        self.assertEqual(record.state, "archived")
        self.assertIn("death", record.milestones)
        record.touch_from_report.assert_called_once()


class TestSlippageEstimator(unittest.TestCase):
    """C2 (vision §13.2): pure CPMM liquidity-aware estimate."""

    def test_cpmm_math(self):
        est = probes.estimate_slippage_pct
        # $10 into $100k pool: impact = 10/50000 = 0.02% -> 0.3 + 1.5*0.02
        self.assertAlmostEqual(est(10.0, 100_000.0), 0.33, places=6)
        # $10 into $10k pool: impact 0.2% -> 0.3 + 0.3
        self.assertAlmostEqual(est(10.0, 10_000.0), 0.6, places=6)
        # $10 into a thin $1k pool: impact 2% -> 0.3 + 3.0
        self.assertAlmostEqual(est(10.0, 1_000.0), 3.3, places=6)

    def test_clamps(self):
        est = probes.estimate_slippage_pct
        # Absurd size vs pool saturates at the 50% ceiling.
        self.assertEqual(est(10.0, 20.0), 50.0)
        # Dust trade in a deep pool floors at the 0.1% minimum band
        # (overhead alone is 0.3, so just assert the floor holds).
        self.assertGreaterEqual(est(0.001, 10_000_000.0), 0.1)

    def test_fallback_when_liquidity_unknown(self):
        est = probes.estimate_slippage_pct
        for liq in (0.0, None, -100.0, float("nan"), float("inf")):
            self.assertEqual(est(10.0, liq), 2.5)
        # Configured fallback is honoured (executor env knob).
        self.assertEqual(est(10.0, 0.0, fallback_pct=4.0), 4.0)

    def test_nan_inputs_never_propagate(self):
        est = probes.estimate_slippage_pct
        self.assertEqual(est(float("nan"), 100_000.0), 2.5)
        self.assertEqual(est(10.0, 100_000.0, overhead_pct=float("nan")), 2.5)
        self.assertEqual(est("bogus", 100_000.0), 2.5)

    def test_zero_size_charges_overhead_only(self):
        self.assertAlmostEqual(probes.estimate_slippage_pct(0.0, 100_000.0), 0.3)


class TestQuoteBuyImpact(unittest.TestCase):
    """C2: exact-size Jupiter buy-route impact (mocked transport)."""

    def _run(self, fn, **kw):
        with mock.patch.object(probes.urllib.request, "urlopen", side_effect=fn):
            return probes.quote_buy_impact_pct("MintX111", 10.0, **kw)

    def test_returns_percent_impact(self):
        # Router's buy payload carries priceImpactPct "0.001" (a
        # fraction) -> 0.1 percent.
        r = self._run(_quote_router(), sol_price=100.0)
        self.assertAlmostEqual(r, 0.1, places=6)

    def test_no_route_returns_none(self):
        r = self._run(_quote_router(buy_fails=True), sol_price=100.0)
        self.assertIsNone(r)

    def test_bad_inputs_return_none_without_network(self):
        self.assertIsNone(probes.quote_buy_impact_pct("MintX111", 0.0, sol_price=100.0))
        self.assertIsNone(probes.quote_buy_impact_pct("MintX111", -5.0, sol_price=100.0))
        self.assertIsNone(probes.quote_buy_impact_pct("MintX111", 10.0, sol_price=0.0))
        self.assertIsNone(probes.quote_buy_impact_pct("MintX111", 10.0,
                                                     sol_price=float("nan")))


class TestSolPriceUsd(unittest.TestCase):
    def setUp(self):
        probes._SOL_PRICE_CACHE.update({"ts": 0.0, "px": None})
        self.addCleanup(lambda: probes._SOL_PRICE_CACHE.update({"ts": 0.0, "px": None}))

    def test_parses_first_pair_price(self):
        payload = json.dumps({"pairs": [{
            "baseToken": {"address": probes.SOL_MINT}, "priceUsd": "150.5",
        }]}).encode()
        with mock.patch.object(probes.urllib.request, "urlopen",
                               return_value=_FakeResp(payload)):
            self.assertEqual(probes.sol_price_usd(), 150.5)

    def test_non_sol_base_pairs_are_ignored(self):
        # priceUsd prices the BASE token: a meme/SOL pair must never
        # be read as the SOL price (hardening: donor read any pair).
        meme_first = json.dumps({"pairs": [
            {"baseToken": {"address": "SomeMemeMint"}, "priceUsd": "0.001"},
            {"baseToken": {"address": probes.SOL_MINT}, "priceUsd": "150.5"},
        ]}).encode()
        with mock.patch.object(probes.urllib.request, "urlopen",
                               return_value=_FakeResp(meme_first)):
            self.assertEqual(probes.sol_price_usd(), 150.5)
        probes._SOL_PRICE_CACHE.update({"ts": 0.0, "px": None})
        meme_only = json.dumps({"pairs": [
            {"baseToken": {"address": "SomeMemeMint"}, "priceUsd": "0.001"},
        ]}).encode()
        with mock.patch.object(probes.urllib.request, "urlopen",
                               return_value=_FakeResp(meme_only)):
            self.assertIsNone(probes.sol_price_usd())

    def test_failure_returns_none_with_empty_cache(self):
        with mock.patch.object(probes.urllib.request, "urlopen",
                               side_effect=OSError("down")):
            self.assertIsNone(probes.sol_price_usd())


if __name__ == "__main__":
    unittest.main()
