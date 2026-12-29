"""Token-2022 dangerous-extension gate: a mint whose RugCheck risks include
transfer fee / transfer hook / permanent delegate / pausable / non-transferable
/ default-frozen must FAIL the safety check (research 2026-12: permanent
delegate can move or burn ANY holder's tokens; pausable/hook can block sells;
transfer fee is a mutable hidden tax).

Offline: rugcheck.summary is stubbed. Run: python tests/test_token2022_gate.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config                 # noqa: E402
from src.models import Chain, TokenCandidate       # noqa: E402
from src.safety.checker import SafetyChecker       # noqa: E402
from src.safety.checker import CheckResult, CheckStatus  # noqa: E402  (re-export)

cfg = load_config()


def candidate(mint):
    return TokenCandidate(chain=Chain.SOLANA, address=mint, symbol="T22",
                          dex="raydium", price_usd=0.001, liquidity_usd=60000,
                          volume_24h=100000, market_cap=300000, age_seconds=7200)


def run_with_risks(risks):
    ch = SafetyChecker(cfg)
    ch.rugcheck.summary = lambda mint: {"risks": risks}
    c = candidate("T22Mint1111111111111111111111111111111111")
    return ch.check(c), c


print("1. transfer-fee extension risk ⇒ FAIL check, safety gate trips")
results, c = run_with_risks([{"name": "Transfer fee", "level": "warn",
                              "description": "has a transfer fee"}])
bad = [r for r in results if r.name == "token_2022_danger"]
assert bad and bad[0].status == CheckStatus.FAIL, \
    [(r.name, r.status) for r in results]
print("   ✔ token_2022_danger FAIL present")

print("2. clean token ⇒ PASS")
results, _ = run_with_risks([{"name": "LP locked 100%", "level": "ok",
                              "description": ""}])
bad = [r for r in results if r.name == "token_2022_danger"]
assert bad and bad[0].status == CheckStatus.PASS
print("   ✔ no false positive")

print("3. pausable + non-transferable ⇒ FAIL (flag off ⇒ downgrade to PASS path)")
results, _ = run_with_risks([{"name": "Pausable", "level": "warn", "description": "p"},
                             {"name": "Non-transferable", "level": "warn", "description": "n"}])
bad = [r for r in results if r.name == "token_2022_danger"]
assert bad and bad[0].status == CheckStatus.FAIL
cfg.override({"safety": {"reject_token_2022_danger": False}})
results, _ = run_with_risks([{"name": "Pausable", "level": "warn", "description": "p"}])
bad = [r for r in results if r.name == "token_2022_danger"]
assert bad and bad[0].status == CheckStatus.PASS, \
    "flag off must disable the hard fail"
cfg.override({"safety": {"reject_token_2022_danger": True}})
print("   ✔ reject + config-flag off switch both behave")

print("\nALL TOKEN-2022 GATE TESTS PASSED ✔")
