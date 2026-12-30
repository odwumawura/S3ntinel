"""Held-token guard tests (IMPROVEMENTS P1-1): periodic RugCheck re-check of
HELD Solana positions — LP unlock drop, rugged flag, newly-active
authorities, Token-2022 danger ⇒ full exit. Missing data is NOT evidence
(a None summary never exits). EVM positions are never checked.

Offline: rugcheck.summary stubbed. Run: python tests/test_held_guard.py
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config          # noqa: E402
from src.db import get_conn, get_open_positions   # noqa: E402
from src.engine import Engine               # noqa: E402
from src.safety.checker import SafetyChecker  # noqa: E402
from src.notify.telegram import Notifier    # noqa: E402

cfg = load_config()
cfg.override({"risk": {"mode": "paper", "use_real_quotes": False}})

TEST_DB = "data/test_heldguard.db"
if os.path.exists(TEST_DB):
    os.remove(TEST_DB)

eng = Engine.__new__(Engine)
eng.config = cfg
eng.conn = get_conn(TEST_DB)
eng.mode = "paper"
eng.exit_cfg = cfg.get("exits", default={})
eng.checker = SafetyChecker(cfg)
eng.notifier = Notifier(cfg)
eng.notifier.enabled = False            # tests must NEVER text real Telegram
eng._watch_last_check = {}
eng._guard_last_check = {}
eng._guard_last_lp = {}
eng.broker = __import__("src.execution.paper", fromlist=["PaperBroker"]).PaperBroker(cfg, eng.conn)
eng.risk = __import__("src.risk.manager", fromlist=["RiskManager"]).RiskManager(cfg, eng.conn)

ADDR = "GuardMint11111111111111111111111111111111111"
SCRIPTS = {}


def fake_summary(mint):
    return SCRIPTS.get("next", {"risks": [], "score_normalised": 90})


eng.checker.rugcheck.summary = fake_summary

CAND = ("GuardMint11111111111111111111111111111111111", "GUARD")
eng.broker.buy.__self__  # noqa: B018 — (existence check)


def make_position():
    from src.models import Chain, TokenCandidate
    c = TokenCandidate(chain=Chain.SOLANA, address=ADDR, symbol="GUARD",
                       dex="raydium", price_usd=0.001, liquidity_usd=60000,
                       volume_24h=100000, market_cap=300000, age_seconds=7200)
    eng.broker.buy(c, 50, strategy="momentum")
    eng.conn.execute(
        "UPDATE positions SET stop_loss_price=?, liq_at_entry=?, "
        "watch_wallet='', opened_at=? WHERE trade_id=(SELECT trade_id "
        "FROM positions WHERE closed=0)",
        (0.0001, 60000, time.time() - 600))
    eng.conn.commit()
    return dict(eng.conn.execute(
        "SELECT * FROM positions WHERE closed=0").fetchone())


def n_open():
    return len(get_open_positions(eng.conn))


print("1. healthy re-check: records LP, no exit")
pos = make_position()
SCRIPTS["next"] = {"risks": [], "score_normalised": 90, "lpLockedPct": 100.0,
                   "ok": True}
eng._manage_one(pos, 0.001, 60000, 1000, None)
assert n_open() == 1
assert eng._guard_last_lp.get(pos["trade_id"]) == 100.0
print("   ✔ LP baseline recorded, position intact")

print("2. LP drops 25pts (< 20 threshold) ⇒ exit with guard reason")
pos2 = dict(eng.conn.execute(
    "SELECT * FROM positions WHERE trade_id=?", (pos["trade_id"],)).fetchone())
eng._guard_last_check[pos["trade_id"]] = 0   # force the recheck (throttle proven in test 7)
SCRIPTS["next"] = {"risks": [], "lpLockedPct": 75.0, "ok": True}
eng._manage_one(pos2, 0.001, 60000, 1000, None)
assert n_open() == 0, "LP unlock must exit"
row = eng.conn.execute("SELECT exit_reason FROM trades WHERE status='closed' "
                       "ORDER BY closed_at DESC LIMIT 1").fetchone()
assert "guard: LP unlocked" in row["exit_reason"], row["exit_reason"]
print("   ✔ exited:", row["exit_reason"])

print("3. rugged flag ⇒ exit")
pos = make_position()
SCRIPTS["next"] = {"risks": [{"name": "Rugged", "level": "danger",
                              "description": "this token rugged"}],
                   "lpLockedPct": 100.0, "ok": True}
eng._manage_one(pos, 0.001, 60000, 1000, None)
assert n_open() == 0
print("   ✔ exited on RUGGED flag")

print("4. newly-active mint authority ⇒ exit")
pos = make_position()
SCRIPTS["next"] = {"risks": [{"name": "Mint authority still enabled",
                              "level": "danger", "description": "x"}],
                   "lpLockedPct": 100.0, "ok": True}
eng._manage_one(pos, 0.001, 60000, 1000, None)
assert n_open() == 0
print("   ✔ exited on authority")

print("5. missing data (None summary) ⇒ NO exit (not evidence)")
pos = make_position()
SCRIPTS["next"] = None
eng._manage_one(pos, 0.001, 60000, 1000, None)
assert n_open() == 1
print("   ✔ survived a data gap")

print("6. creator rug HISTORY does not false-trigger the rugged flag")
pos = dict(eng.conn.execute("SELECT * FROM positions WHERE closed=0 "
                            "LIMIT 1").fetchone())
SCRIPTS["next"] = {"risks": [{"name": "Creator history of rugged tokens",
                              "level": "warn", "description": "x"}],
                   "lpLockedPct": 100.0, "ok": True}
eng._manage_one(pos, 0.001, 60000, 1000, None)
assert n_open() == 1, "creator history must NOT trip the held-token guard"
print("   ✔ history ≠ rugged flag (no exit)")

print("7. recheck throttle: 2nd call within 300s is skipped")
calls = {"n": 0}
def counting_summary(mint):
    calls["n"] += 1
    return {"risks": [], "lpLockedPct": 100.0, "ok": True}
eng.checker.rugcheck.summary = counting_summary
eng._manage_one(pos, 0.001, 60000, 1000, None)
n_after_first = calls["n"]
eng._manage_one(dict(eng.conn.execute("SELECT * FROM positions WHERE closed=0 "
                                      "LIMIT 1").fetchone()),
                0.001, 60000, 1000, None)
assert calls["n"] == n_after_first, "throttle failed — double RugCheck call"
print("   ✔ throttled to one call per", int(cfg.get("exits", "emergency_exit_on",
      default={}).get("held_guard_recheck_seconds", 300)), "s")

print("\nALL HELD-GUARD TESTS PASSED ✔")
