"""Offline end-to-end pipeline test (no network, no API calls).

Simulates: discovery -> safety pass -> strategy match -> scoring -> BUY
-> paper position -> price doubles (TP1 fires) -> price moons (peak tracked)
-> trail stops out the moon bag. Verifies risk state afterwards.

Run:  python tests/test_offline.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config
from src.db import get_conn
from src.models import Chain, CheckResult, CheckStatus, TokenCandidate
from src.engine import Engine

cfg = load_config()
cfg.override({"risk": {"mode": "paper", "use_real_quotes": False}})
TEST_DB = "data/test_offline.db"
if os.path.exists(TEST_DB):
    os.remove(TEST_DB)

# --- build engine and stub out all network paths ---
eng = Engine.__new__(Engine)
from src.config import Config
from src.db import get_conn as _gc
from src.safety.checker import SafetyChecker
from src.scoring.scorer import Scorer
from src.strategies.strategies import build_strategies
from src.execution.paper import PaperBroker
from src.risk.manager import RiskManager
from src.notify.telegram import Notifier
from src.llm.engine import NarrativeEngine

eng.config = cfg
eng.conn = _gc(TEST_DB)
eng.mode = "paper"
eng.exit_cfg = cfg.get("exits", default={})
eng.last_reports = []
eng._seen = {}
eng.checker = SafetyChecker(cfg)
eng.scorer = Scorer(cfg)
eng.strategies = build_strategies(cfg)
eng.llm = NarrativeEngine(cfg, eng.conn)   # disabled without API key -> no calls
from src.safety.helius import HeliusClient
eng.helius = HeliusClient("")              # no key in offline tests -> disabled
eng._watch_last_check = {}
eng._guard_last_check = {}
eng._guard_last_lp = {}
eng.broker = PaperBroker(cfg, eng.conn)
eng.risk = RiskManager(cfg, eng.conn)
eng.notifier = Notifier(cfg)            # not configured -> no-ops
eng.notifier.enabled = False            # HARD OFF: tests must never send real
                                        # Telegram alerts (it did once — spam)

ADDR = "TestMint0000000000000000000000000000000"
price_state = {"now": 0.001, "liq": 60000}


def fake_candidate():
    return TokenCandidate(
        chain=Chain.SOLANA, address=ADDR, symbol="MOON", name="Moon Test",
        dex="raydium", price_usd=price_state["now"], liquidity_usd=price_state["liq"],
        volume_24h=200000, volume_5m=8000, market_cap=400000, fdv=500000,
        age_seconds=3 * 3600, buys_5m=50, sells_5m=20, buys_1h=250, sells_1h=120,
        price_change_1h_pct=15, price_change_5m_pct=6,
        socials=["https://t.me/moontest"], websites=["https://moontest.xyz"])


def fake_check(c):
    c.extra["safety"] = {"rejected": False, "safety_score": 88, "warnings": [],
                         "fail_reasons": []}
    c.extra["safety_data_ok"] = True   # pretend RugCheck data was present
    return [
        CheckResult("lp_locked", CheckStatus.PASS, 1.0, "LP locked 100%"),
        CheckResult("mint_authority", CheckStatus.PASS, 1.0, "revoked"),
        CheckResult("honeypot_sim", CheckStatus.PASS, 1.0, "exit ok"),
    ]


def fake_pairs(addrs):
    return {a.lower(): {
        "chainId": "solana", "dexId": "raydium",
        "baseToken": {"address": a, "symbol": "MOON", "name": "Moon Test"},
        "priceUsd": str(price_state["now"]),
        "liquidity": {"usd": price_state["liq"]},
        "volume": {"h24": 200000, "m5": 8000},
        "txns": {"m5": {"buys": 50, "sells": 20}, "h1": {"buys": 250, "sells": 120}},
        "priceChange": {"m5": 6, "h1": 15, "h24": 40},
        "marketCap": 400000, "fdv": 500000,
        "pairCreatedAt": (time.time() - 3 * 3600) * 1000,
        "info": {},
    } for a in addrs}


# stub network-dependent pieces
eng.discovery = type("D", (), {"discover": staticmethod(lambda: [fake_candidate()]),
                               "ds": type("DS", (), {"get_pairs": staticmethod(fake_pairs)})})()
eng.checker.check = fake_check
eng.checker.activity_checks = lambda c: []

# --- 1. scan: expect BUY + paper entry ---
reports = eng.scan_once()
assert len(reports) == 1, "expected 1 report"
r = reports[0].to_dict()
print("decision:", r["decision"], "alpha:", round(r["alpha_score"], 1),
      "safety:", round(r["safety_score"], 1), "strategy:", r["strategy"])
assert r["decision"] == "BUY", f"expected BUY, got {r['decision']}"
pos = eng.conn.execute("SELECT * FROM positions").fetchone()
assert pos, "no position opened"
print("entry size:", pos["size_usd"], "@", pos["entry_price"])

# --- 2. price 2.2x -> TP1 sells 50% ---
price_state["now"] = 0.001 * 2.2
eng.manage_open_positions()
pos = eng.conn.execute("SELECT * FROM positions").fetchone()
sold = pos["sold_fraction"]
print("after 2.2x: sold_fraction =", sold)
assert abs(sold - 0.5) < 0.01, f"TP1 should sell 50%, sold={sold}"
assert pos["stop_loss_price"] >= pos["entry_price"] * 0.999, "break-even not armed"

# --- 3. price rockets to 6x, then fades -> trailing stop closes moon bag ---
price_state["now"] = 0.001 * 6.0
eng.manage_open_positions()          # updates peak (no TP2/TP3 yet at 6x? TP2 at 4x fires)
pos = eng.conn.execute("SELECT * FROM positions").fetchone()
print("after 6x: sold_fraction =", pos["sold_fraction"], "peak =", pos["trailing_peak"])
assert abs(pos["sold_fraction"] - 0.75) < 0.01, "TP2 (4x) should fire"

price_state["now"] = 0.001 * 4.0      # fades 33% off peak -> trail 25% triggers
eng.manage_open_positions()
pos = eng.conn.execute("SELECT * FROM positions").fetchone()
print("after fade: closed =", pos["closed"], "exit:", pos["exit_reason"])
assert pos["closed"] == 1, "moon bag should have trailed out"

# --- 4. risk state after a profitable close ---
trades = eng.conn.execute("SELECT * FROM trades WHERE side='sell'").fetchall()
total_pnl = sum(t["pnl_usd"] for t in trades)
print("closed trades:", len(trades), "total realized pnl:", round(total_pnl, 2))
assert total_pnl > 0, "this simulated round-trip must be profitable"

from src.db import get_risk
print("risk: bankroll =", 1000 + get_risk(eng.conn, "realized_pnl", 0),
      "streak =", get_risk(eng.conn, "loss_streak", 0))

# --- 5. kill switch test: hammer losses ---
for i in range(5):
    eng.risk.record_close(1000, -60)
gate = eng.risk.can_enter(1000, 0, "solana:x")
print("gate after heavy losses:", gate.allowed, "-", gate.reason[:60])
assert not gate.allowed, "kill switch / daily limit must block entries"

print("\nALL OFFLINE TESTS PASSED ✔")
