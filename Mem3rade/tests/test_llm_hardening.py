"""LLM hardening tests — quota must NEVER be exhausted by known errors.

Covers: auth circuit breaker (401x2 → permanent disable, zero further HTTP),
daily budget (max_calls_per_day → silence until midnight), narrative cache
(memory), 429 cooldown window, 402 balance exhaustion. All HTTP is stubbed
(_post) — no real API calls.

Run:  python tests/test_llm_hardening.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config
from src.db import get_conn, get_llm_state, get_risk
from src.llm.engine import LLMProvider, NarrativeEngine
from src.models import Chain, TokenCandidate

cfg = load_config()
cfg.secrets["DEEPSEEK_API_KEY"] = "test-key"   # never used — HTTP is stubbed

TEST_DB = "data/test_llm.db"
if os.path.exists(TEST_DB):
    os.remove(TEST_DB)
conn = get_conn(TEST_DB)

OK_BODY = json.dumps({"choices": [{"message": {"content": json.dumps({
    "narrative_score": 0.7, "hype_vs_organic": "organic", "notes": "fine"})}}]})


def make_candidate(addr):
    return TokenCandidate(chain=Chain.SOLANA, address=addr, symbol="T" + addr[:4])


def make_engine():
    eng = NarrativeEngine(cfg, conn)
    eng._cache = {}
    return eng


# ------------------------------------------------------------------ #
print("1. auth breaker: 401 x2 → permanent disable, then ZERO HTTP")
eng = make_engine()
calls = {"n": 0}


def post_401(path, headers, body):
    calls["n"] += 1
    return 401, '{"error":{"message":"bad key"}}'


eng.llm._post = post_401
assert eng.narrative(make_candidate("AAA1")) is None
assert eng.narrative(make_candidate("AAA2")) is None     # 2nd failure trips breaker
assert eng.llm.status()["state"] == LLMProvider.STATE_AUTH
before = calls["n"]
assert eng.narrative(make_candidate("AAA3")) is None     # breaker open
assert eng.rationale({"x": 1}) is None                   # rationale also blocked
assert calls["n"] == before, "breaker must make zero HTTP calls"
row = get_llm_state(conn)
assert row and row["state"] == "auth_disabled", row
print("   ✔ breaker open after", before, "calls; state persisted:", row["state"])

# ------------------------------------------------------------------ #
print("2. daily budget: max_calls_per_day honored across tokens")
eng = make_engine()
eng.max_calls_per_day = 2
calls = {"n": 0}


def post_ok(path, headers, body):
    calls["n"] += 1
    return 200, OK_BODY


eng.llm._post = post_ok
assert eng.narrative(make_candidate("BBB1"))["narrative_score"] == 0.7
assert eng.narrative(make_candidate("BBB2"))["narrative_score"] == 0.7
assert calls["n"] == 2
assert eng.narrative(make_candidate("BBB3")) is None      # budget exhausted
assert eng.narrative(make_candidate("BBB4")) is None
assert calls["n"] == 2, "budget must block further HTTP calls"
print("   ✔ budget: 2 calls, then silence (no HTTP)")

# ------------------------------------------------------------------ #
print("3. narrative cache: same token → no repeat call")
eng = make_engine()
eng._cache = {}
calls = {"n": 0}
eng.llm._post = post_ok
c = make_candidate("CCC1")
r1 = eng.narrative(c)
r2 = eng.narrative(c)
assert r1 and r2 and r2.get("cached") is True
assert calls["n"] == 1, f"cache must prevent repeat calls (got {calls['n']})"
print("   ✔ cache hit on 2nd call (1 HTTP call total)")

# ------------------------------------------------------------------ #
print("4. 429 rate limit → cooldown window, zero HTTP while cooling")
eng = make_engine()
calls = {"n": 0}


def post_429(path, headers, body):
    calls["n"] += 1
    return 429, "rate limited"


eng.llm._post = post_429
assert eng.narrative(make_candidate("DDD1")) is None
assert eng.llm.status()["state"] == LLMProvider.STATE_COOLING
before = calls["n"]
assert eng.narrative(make_candidate("DDD2")) is None
assert calls["n"] == before, "cooling must make zero HTTP calls"
print("   ✔ 429 → cooling, no further HTTP")

# ------------------------------------------------------------------ #
print("5. 402 balance exhausted → latched until key/balance changes")
eng = make_engine()
calls = {"n": 0}


def post_402(path, headers, body):
    calls["n"] += 1
    return 402, "insufficient balance"


eng.llm._post = post_402
assert eng.narrative(make_candidate("EEE1")) is None
assert eng.llm.status()["state"] == LLMProvider.STATE_QUOTA
before = calls["n"]
assert eng.narrative(make_candidate("EEE2")) is None
assert calls["n"] == before
print("   ✔ 402 latched, no further HTTP")

# ------------------------------------------------------------------ #
print("6. transient 500s back off exponentially, then recover on 200")
eng = make_engine()
calls = {"code": []}


def post_flaky(path, headers, body):
    code = 500 if len(calls["code"]) < 2 else 200
    calls["code"].append(code)
    return (code, "boom") if code == 500 else (200, OK_BODY)


eng.llm._post = post_flaky
assert eng.narrative(make_candidate("FFF1")) is None      # 500 → backoff 30s
assert eng.narrative(make_candidate("FFF2")) is None      # inside backoff → NO HTTP
assert len(calls["code"]) == 1, "backoff must skip HTTP inside the window"
eng.llm._next_allowed_ts = 0.0                             # pretend time passed
assert eng.narrative(make_candidate("FFF3")) is None      # 500 again → backoff 60s
assert len(calls["code"]) == 2
assert eng.narrative(make_candidate("FFF4")) is None      # inside longer backoff
assert len(calls["code"]) == 2
eng.llm._next_allowed_ts = 0.0                             # pretend more time passed
r = eng.narrative(make_candidate("FFF5"))
assert r and r["narrative_score"] == 0.7 and eng.llm.status()["state"] == "ok"
assert len(calls["code"]) == 3 and calls["code"][-1] == 200
print("   ✔ backoff blocks retries in-window; recovers cleanly on success")

# ------------------------------------------------------------------ #
print("7. no API key → narrative is a pure no-op (no HTTP possible)")
cfg.secrets["DEEPSEEK_API_KEY"] = ""   # same cfg object make_engine() uses
eng = make_engine()
assert eng.enabled is False
assert eng.narrative(make_candidate("GGG1")) is None
print("   ✔ disabled engine makes zero calls")

print("\nALL LLM HARDENING TESTS PASSED ✔")
