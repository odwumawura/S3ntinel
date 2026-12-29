"""Duplicate-entry guard test: the same token must never hold two CONCURRENT
positions. Seen live in run-2 (2026-12-29): "Max" was entered twice within
seconds because nothing checked open positions by chain+address.

Offline: paper broker with use_real_quotes=False, notifier hard-disabled,
watch-wallet assignment stubbed (it would hit RugCheck).

Run:  python tests/test_duplicate_guard.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config          # noqa: E402
from src.db import get_conn, get_open_positions   # noqa: E402
from src.models import Chain, TokenCandidate      # noqa: E402
from src.engine import Engine                     # noqa: E402
from src.risk.manager import RiskManager          # noqa: E402
from src.execution.paper import PaperBroker       # noqa: E402
from src.notify.telegram import Notifier          # noqa: E402
from src.llm.engine import NarrativeEngine        # noqa: E402

cfg = load_config()   # singleton — mutate the same object (convention)
cfg.override({"risk": {"mode": "paper", "use_real_quotes": False}})

TEST_DB = "data/test_dupe.db"
if os.path.exists(TEST_DB):
    os.remove(TEST_DB)

eng = Engine.__new__(Engine)
eng.config = cfg
eng.conn = get_conn(TEST_DB)
eng.mode = "paper"
eng.exit_cfg = cfg.get("exits", default={})
eng.risk = RiskManager(cfg, eng.conn)
eng.broker = PaperBroker(cfg, eng.conn)
eng.notifier = Notifier(cfg)
eng.notifier.enabled = False            # tests must NEVER text real Telegram
eng.llm = NarrativeEngine(cfg, eng.conn)
eng._assign_watch_wallet = lambda c, tid: None   # would hit RugCheck


def cand(address, chain=Chain.SOLANA, symbol="DUPE"):
    return TokenCandidate(chain=chain, address=address, symbol=symbol,
                          dex="raydium", price_usd=0.001, liquidity_usd=60000,
                          volume_24h=100000, volume_5m=2000, market_cap=300000,
                          age_seconds=7200, buys_5m=40, sells_5m=20,
                          buys_1h=150, sells_1h=80)


class FakeReport:
    decision = "BUY"
    strategy = "momentum"
    alpha_score = 80.0
    safety_score = 90.0

    def __init__(self):
        self.reasons = []


ADDR = "DupeMint111111111111111111111111111111111"
OTHER = "OtherMint222222222222222222222222222222222"

print("1. control: a token with NO open position enters normally")
r1 = FakeReport()
eng._enter(cand(OTHER, symbol="OTHER"), r1)
n_open = len(get_open_positions(eng.conn))
assert n_open == 1 and r1.decision == "BUY", (n_open, r1.decision, r1.reasons)
n_trades = eng.conn.execute("SELECT COUNT(*) AS n FROM trades").fetchone()["n"]
assert n_trades == 1
print("   ✔ 1 position, 1 trade, decision stayed BUY")

print("2. duplicate: entering the SAME chain+address again is refused")
r2 = FakeReport()
eng._enter(cand(OTHER, symbol="OTHER"), r2)   # same chain+address as step 1's open position
n_open = len(get_open_positions(eng.conn))
n_trades = eng.conn.execute("SELECT COUNT(*) AS n FROM trades").fetchone()["n"]
assert n_open == 1, f"position count changed: {n_open}"
assert n_trades == 1, f"trade row created for duplicate entry: {n_trades}"
assert r2.decision == "WATCH", r2.decision
assert any("duplicate" in x for x in r2.reasons), r2.reasons
print("   ✔ guard tripped: decision→WATCH, no new position/trade rows")

print("3. guard checks chain identity too (same address string, other chain)")
r3 = FakeReport()
eng._enter(cand(OTHER, chain=Chain.BASE, symbol="OTHERB"), r3)
n_open = len(get_open_positions(eng.conn))
assert n_open == 2 and r3.decision == "BUY", (n_open, r3.decision, r3.reasons)
print("   ✔ base-chain token with same address string entered (correct)")

print("\nALL DUPLICATE-GUARD TESTS PASSED ✔")
