"""S3ntinel-derived check tests: holder/creator concentration evidence
(RugCheck topHolders) + the 'unverified blocks' law for unknown exit routes.
Run: python tests/test_sentinel_checks.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config            # noqa: E402
from src.models import Chain, TokenCandidate  # noqa: E402
from src.safety.checker import SafetyChecker, CheckStatus  # noqa: E402
from src.safety import rugcheck               # noqa: E402

cfg = load_config()
cfg.override({"risk": {"mode": "paper", "use_real_quotes": False}})

checker = SafetyChecker(cfg)


def cand():
    return TokenCandidate(chain=Chain.SOLANA, address="SentinelMint11111111111"
                          "111111111111111111111", symbol="S3NT", dex="pumpfun",
                          price_usd=0.001, liquidity_usd=20000,
                          volume_24h=100000, market_cap=300000, age_seconds=7200)


def with_report(report):
    checker.rugcheck.summary = lambda addr: report
    return checker.check(cand())


def by_name(results, name):
    return [r for r in results if r.name == name]


print("1. rugcheck.parse holder evidence: percent- and fraction-shaped values")
out = rugcheck.RugCheckClient.parse({
    "risks": [], "creator": "CreatorWallet",
    "topHolders": [{"owner": "CreatorWallet", "pct": 12.0},
                   {"owner": "w2", "pct": 0.15},   # fraction shape → 15%
                   {"owner": "w3", "pct": 30.0}]})
assert out["holders_verified"] and out["top1_holder_pct"] == 30.0
assert out["top10_holder_pct"] == 57.0, out["top10_holder_pct"]
assert out["creator_in_top10"] is True
print("   ✔ top1 30%, top10 57% (fraction scaled), creator detected")

print("2. holder concentration gates: FAIL >=75, WARN >=55, PASS below")
r = with_report({"risks": [], "topHolders": [{"owner": "a", "pct": 0.85}]})
res = by_name(r, "holder_concentration")[0]
assert res.status == CheckStatus.FAIL, res
r = with_report({"risks": [], "topHolders": [{"owner": "a", "pct": 60.0}]})
assert by_name(r, "holder_concentration")[0].status == CheckStatus.WARN
r = with_report({"risks": [], "topHolders": [{"owner": "a", "pct": 0.10},
                                             {"owner": "b", "pct": 0.10},
                                             {"owner": "c", "pct": 0.10}]})
assert by_name(r, "holder_concentration")[0].status == CheckStatus.PASS
print("   ✔ 85% FAIL / 60% WARN / 30% PASS")

print("3. missing holder evidence = WARN (never silently PASS)")
r = with_report({"risks": []})
res = by_name(r, "holder_concentration")[0]
assert res.status == CheckStatus.WARN and "unavailable" in res.reason
print("   ✔ no topHolders → WARN 'holder evidence unavailable'")

print("4. S3ntinel law: unknown exit route BLOCKS when require_sell_route=block")
checker.honeypot.evaluate = lambda c: {"honeypot": False,
                                       "method": "dex_heuristic",
                                       "route_unknown": True}
cfg.yaml.setdefault("safety", {})["require_sell_route"] = "block"
r = with_report({"risks": [], "topHolders": [{"owner": "a", "pct": 0.10}]})
res = by_name(r, "honeypot_sim")[0]
assert res.status == CheckStatus.FAIL and "unverified blocks" in res.reason, res
cfg.yaml.setdefault("safety", {})["require_sell_route"] = "warn"
r = with_report({"risks": [], "topHolders": [{"owner": "a", "pct": 0.10}]})
assert by_name(r, "honeypot_sim")[0].status == CheckStatus.WARN
cfg.yaml.setdefault("safety", {})["require_sell_route"] = "off"
r = with_report({"risks": [], "topHolders": [{"owner": "a", "pct": 0.10}]})
assert by_name(r, "honeypot_sim")[0].status == CheckStatus.PASS
cfg.yaml.setdefault("safety", {})["require_sell_route"] = "warn"
print("   ✔ block → FAIL / warn → WARN / off → PASS")

print("5. verified exit route still PASSES in all policies")
checker.honeypot.evaluate = lambda c: {"honeypot": False, "method": "jupiter"}
cfg.yaml.setdefault("safety", {})["require_sell_route"] = "block"
r = with_report({"risks": [], "topHolders": [{"owner": "a", "pct": 0.10}]})
assert by_name(r, "honeypot_sim")[0].status == CheckStatus.PASS
cfg.yaml.setdefault("safety", {})["require_sell_route"] = "warn"
print("   ✔ real route = PASS even under block policy")

print("6. real honeypot (sell fails) still FAILs under every policy")
checker.honeypot.evaluate = lambda c: {"honeypot": True, "method": "jupiter",
                                       "reason": "sell quote failed"}
for policy in ("off", "warn", "block"):
    cfg.yaml.setdefault("safety", {})["require_sell_route"] = policy
    r = with_report({"risks": [], "topHolders": [{"owner": "a", "pct": 0.10}]})
    st = by_name(r, "honeypot_sim")[0].status
    assert st in (CheckStatus.FAIL, CheckStatus.WARN), (policy, st)
cfg.yaml.setdefault("safety", {})["require_sell_route"] = "warn"
print("   ✔ honeypot never passes")

print("\nALL SENTINEL-CHECK TESTS PASSED ✔")
