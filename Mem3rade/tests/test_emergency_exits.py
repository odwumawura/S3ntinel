"""Emergency-exit tests: dev/whale-sell detection (Helius) + only-buys stall.

All network is stubbed — Helius client gets crafted transaction payloads,
DexScreener pairs are faked. Deterministic, offline.

Run:  python tests/test_emergency_exits.py
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config
from src.db import get_conn
from src.models import Chain, CheckResult, CheckStatus, TokenCandidate
from src.engine import Engine
from src.safety.checker import SafetyChecker
from src.safety.helius import HeliusClient
from src.safety.rugcheck import RugCheckClient
from src.scoring.scorer import Scorer
from src.strategies.strategies import build_strategies
from src.execution.paper import PaperBroker
from src.risk.manager import RiskManager
from src.notify.telegram import Notifier
from src.llm.engine import NarrativeEngine

cfg = load_config()
cfg.override({"risk": {"mode": "paper", "use_real_quotes": False}})
TEST_DB = "data/test_emerg.db"
if os.path.exists(TEST_DB):
    os.remove(TEST_DB)

eng = Engine.__new__(Engine)
eng.config = cfg
eng.conn = get_conn(TEST_DB)
eng.mode = "paper"
eng.exit_cfg = cfg.get("exits", default={})
eng.last_reports = []
eng._seen = {}
eng.checker = SafetyChecker(cfg)
eng.scorer = Scorer(cfg)
eng.strategies = build_strategies(cfg)
eng.llm = NarrativeEngine(cfg, eng.conn)
eng.broker = PaperBroker(cfg, eng.conn)
eng.risk = RiskManager(cfg, eng.conn)
eng.notifier = Notifier(cfg)
eng.notifier.enabled = False            # tests must never send real Telegram
eng._watch_last_check = {}
eng._guard_last_check = {}
eng._guard_last_lp = {}
eng.checker.rugcheck.summary = lambda mint: None   # held-guard inert OFFLINE (None ⇒ no exit)


class FakeHelius:
    def __init__(self, sold):
        self.sold = sold
        self.checked_with = None

    @property
    def enabled(self):
        return True

    def wallet_sold_token(self, wallet, mint, since_ts):
        self.checked_with = (wallet, mint, since_ts)
        return {"sold": self.sold, "detail": "stub",
                "checked": True} if self.sold else \
               {"sold": False, "detail": "stub", "checked": True}


ADDR = "WatchMint11111111111111111111111111111111"
WALLET = "DevWallet111111111111111111111111111111111"
market = {"price": 0.001, "liq": 60000, "buys5": 40, "sells5": 20,
          "buys1": 150, "sells1": 80}


def fake_pairs(addrs):
    return {a.lower(): {
        "chainId": "solana", "dexId": "raydium",
        "baseToken": {"address": a, "symbol": "WATCH", "name": "Watch Test"},
        "priceUsd": str(market["price"]),
        "liquidity": {"usd": market["liq"]},
        "volume": {"h24": 100000, "m5": 2000},
        "txns": {"m5": {"buys": market["buys5"], "sells": market["sells5"]},
                 "h1": {"buys": market["buys1"], "sells": market["sells1"]}},
        "priceChange": {"m5": 2, "h1": 8, "h24": 20},
        "marketCap": 300000, "pairCreatedAt": (time.time() - 7200) * 1000,
        "info": {}} for a in addrs}


def fake_check(c):
    c.extra["safety"] = {"rejected": False, "safety_score": 90, "warnings": [],
                         "fail_reasons": []}
    c.extra["safety_data_ok"] = True
    return [CheckResult("lp_locked", CheckStatus.PASS, 1.0, "LP locked 100%")]


eng.discovery = type("D", (), {"discover": staticmethod(lambda: [])})()
eng.discovery.ds = type("DS", (), {"get_pairs": staticmethod(fake_pairs)})()
eng.checker.check = fake_check
eng.checker.activity_checks = lambda c: []


def open_position(opened_ago_s=0):
    c = TokenCandidate(chain=Chain.SOLANA, address=ADDR, symbol="WATCH",
                       dex="raydium", price_usd=market["price"],
                       liquidity_usd=60000, volume_24h=100000, volume_5m=2000,
                       market_cap=300000, age_seconds=7200, buys_5m=40,
                       sells_5m=20, buys_1h=150, sells_1h=80)
    eng.checker.check = fake_check
    eng.risk._set("kill_switch_tripped", 0.0)
    eng.broker.buy(c, 50, strategy="momentum")
    eng.conn.execute(
        "UPDATE positions SET stop_loss_price=?, liq_at_entry=?, "
        "tp_hit=?, watch_wallet=?, watch_wallet_since=?, opened_at=? "
        "WHERE trade_id=(SELECT trade_id FROM positions WHERE closed=0)",
        (c.price_usd * 0.7, 60000, json.dumps([False]), WALLET,
         time.time() - opened_ago_s - 10, time.time() - opened_ago_s))
    eng.conn.commit()
    return eng.conn.execute(
        "SELECT * FROM positions WHERE closed=0").fetchone()


print("1. dev/whale sell → immediate full exit")
eng.helius = FakeHelius(sold=True)
pos = open_position(opened_ago_s=300)
market.update(price=0.00102)   # slightly up; nothing else triggers
eng._manage_one(dict(pos), market["price"], 60000, 1000, fake_pairs([ADDR])[ADDR.lower()])
row = eng.conn.execute("SELECT * FROM positions WHERE trade_id=?",
                       (pos["trade_id"],)).fetchone()
assert row["closed"] == 1, "dev-sell must close the position"
assert "watch wallet sold" in row["exit_reason"], row["exit_reason"]
assert eng.helius.checked_with[0] == WALLET and eng.helius.checked_with[1] == ADDR
print("   ✔ closed with reason:", row["exit_reason"])

print("2. only-buys stall (zero sells, age > 5min) → exit")
eng.helius = FakeHelius(sold=False)
market.update(price=0.001, buys5=40, sells5=0, buys1=150, sells1=0)
pos = open_position(opened_ago_s=420)   # 7 min old > 5 min threshold
eng._manage_one(dict(pos), market["price"], 60000, 1000, fake_pairs([ADDR])[ADDR.lower()])
row = eng.conn.execute("SELECT * FROM positions WHERE trade_id=?",
                       (pos["trade_id"],)).fetchone()
assert row["closed"] == 1, "stall must close the position"
assert "no sell-side activity" in row["exit_reason"], row["exit_reason"]
print("   ✔ closed with reason:", row["exit_reason"])

print("3. healthy market (buys AND sells) → NO stall exit, position stays")
pos = open_position(opened_ago_s=420)
market.update(sells5=15, sells1=70)
eng._manage_one(dict(pos), market["price"], 60000, 1000, fake_pairs([ADDR])[ADDR.lower()])
row = eng.conn.execute("SELECT * FROM positions WHERE trade_id=?",
                       (pos["trade_id"],)).fetchone()
assert row["closed"] == 0, "healthy flow must not trigger any exit"
print("   ✔ position alive")

print("4. HeliusClient.wallet_sold_token parsing (crafted real-shape payloads)")
cli = HeliusClient("stub-key")
NOW = time.time()
txs = [
    {"type": "SWAP", "timestamp": NOW - 30, "transactionError": None,
     "tokenTransfers": [{"mint": ADDR, "fromUserAccount": WALLET,
                         "toUserAccount": "pool", "tokenAmount": 500}]},
]
cli.wallet_transactions = lambda w, limit=25: txs
res = cli.wallet_sold_token(WALLET, ADDR, NOW - 600)
assert res["sold"] is True, res
print("   ✔ outgoing SWAP of the mint → sold")
cli.wallet_transactions = lambda w, limit=25: [
    {"type": "SWAP", "timestamp": NOW - 30, "transactionError": None,
     "tokenTransfers": [{"mint": ADDR, "fromUserAccount": "pool",
                         "toUserAccount": WALLET, "tokenAmount": 500}]}]
res = cli.wallet_sold_token(WALLET, ADDR, NOW - 600)
assert res["sold"] is False, "incoming transfer is a BUY, not a sell"
print("   ✔ incoming transfer → not a sell")
cli.wallet_transactions = lambda w, limit=25: [
    {"type": "SWAP", "timestamp": NOW - 9000, "transactionError": None,
     "tokenTransfers": [{"mint": ADDR, "fromUserAccount": WALLET,
                         "toUserAccount": "pool", "tokenAmount": 500}]}]
res = cli.wallet_sold_token(WALLET, ADDR, NOW - 600)
assert res["sold"] is False, "sell BEFORE our entry timestamp must be ignored"
print("   ✔ pre-entry sell ignored (since_ts filter)")
cli.wallet_transactions = lambda w, limit=25: [
    {"type": "SWAP", "timestamp": NOW - 30, "transactionError": "SlError",
     "tokenTransfers": [{"mint": ADDR, "fromUserAccount": WALLET,
                         "toUserAccount": "pool", "tokenAmount": 500}]}]
res = cli.wallet_sold_token(WALLET, ADDR, NOW - 600)
assert res["sold"] is False, "failed transaction must be ignored"
print("   ✔ failed tx ignored")

print("\nALL EMERGENCY-EXIT TESTS PASSED ✔")
