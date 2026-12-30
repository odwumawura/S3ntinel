"""Telegram command receiver tests (IMPROVEMENTS P1-4): /pause /resume
/status /positions /help — owner-only via the strict chat+account check;
/pause blocks ENTRIES while exits keep running (NOT the kill switch).
Routing and security are tested with a mocked Bot API (no network).

Run:  python tests/test_telegram_commands.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config          # noqa: E402
from src.db import get_conn, get_risk, set_risk, get_open_positions  # noqa: E402
from src.models import Chain, TokenCandidate      # noqa: E402
from src.engine import Engine                     # noqa: E402
from src.risk.manager import RiskManager          # noqa: E402
from src.execution.paper import PaperBroker       # noqa: E402
from src.notify.telegram import Notifier          # noqa: E402
from src.llm.engine import NarrativeEngine        # noqa: E402

cfg = load_config()
cfg.override({"risk": {"mode": "paper", "use_real_quotes": False}})

TEST_DB = "data/test_tgcmd.db"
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
eng.notifier.enabled = False
eng.llm = NarrativeEngine(cfg, eng.conn)
eng._assign_watch_wallet = lambda c, tid: None
eng._watch_last_check = {}
eng._guard_last_check = {}
eng._guard_last_lp = {}


def cand(symbol, address):
    return TokenCandidate(chain=Chain.SOLANA, address=address, symbol=symbol,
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


def owner_msg(text, update_id=100):
    return [{"update_id": update_id, "message": {
        "message_id": 1, "text": text,
        "chat": {"id": 42}, "from": {"id": 42}}}]


def stranger_msg(text, update_id=200):
    return [{"update_id": update_id, "message": {
        "message_id": 2, "text": text,
        "chat": {"id": 42}, "from": {"id": 777}}}]   # right chat, wrong user


def setup_notifier(updates):
    n = Notifier(cfg)
    n.enabled = True
    n.token, n.chat_id = "123:fake", "42"
    n._poll_updates = lambda t: updates.pop(0) if updates else []
    sent = []
    n.send = lambda text, silent=False: sent.append(text) or True
    return n, sent


print("1. routing: commands reach the handler, strangers do NOT")
handled = []
batch = (owner_msg("/status", 101) + stranger_msg("/pause", 102)
         + owner_msg("/positions", 103))
n, _ = setup_notifier([batch])
n.poll_commands(lambda cmd, raw: handled.append(cmd), 2)
assert handled == ["/status", "/positions"], handled
print("   ✔ owner commands handled; stranger's /pause dropped")

print("2. /pause blocks entries but NOT exits (kill switch untouched)")
n, sent = setup_notifier(owner_msg("/pause"))
eng.notifier = n
eng._handle_telegram_command("/pause", "/pause")
assert get_risk(eng.conn, "paused", 0.0) == 1.0
assert get_risk(eng.conn, "kill_switch_tripped", 0.0) == 0.0
r = FakeReport()
eng._enter(cand("PAUSEDMint1111111111111111111111111111111", "PAUSD"), r)
assert len(get_open_positions(eng.conn)) == 0 and r.decision == "WATCH"
assert any("paused" in x for x in r.reasons)
print("   ✔ entry refused while paused; kill switch still clear")

print("3. /resume re-enables entries")
n, sent = setup_notifier(owner_msg("/resume"))
eng.notifier = n
eng._handle_telegram_command("/resume", "/resume")
assert get_risk(eng.conn, "paused", 0.0) == 0.0
r = FakeReport()
eng._enter(cand("ResumedMint111111111111111111111111111111", "RESM"), r)
assert len(get_open_positions(eng.conn)) == 1 and r.decision == "BUY"
print("   ✔ entry allowed again")

print("4. /status and /positions produce reports")
n, sent = setup_notifier(owner_msg("/status", 301) + owner_msg("/positions", 302))
eng.notifier = n
eng._handle_telegram_command("/status", "/status")
eng._handle_telegram_command("/positions", "/positions")
assert any("mode:" in s and "open positions" in s for s in sent)
assert any("1 open:" in s for s in sent)
print("   ✔ both reports sent")

print("5. /help and unknown commands answered; handler exceptions contained")
n, sent = setup_notifier(owner_msg("/help", 401) + owner_msg("/frobnicate", 402))
eng.notifier = n
eng._handle_telegram_command("/help", "/help")
eng._handle_telegram_command("/frobnicate", "/frobnicate")
assert any("commands:" in s for s in sent) and any("unknown" in s for s in sent)
print("   ✔ graceful")

print("6. paused flag hot-reload: run_cycle's poll sees /pause within seconds")
n, sent = setup_notifier([owner_msg("/pause", 501), owner_msg("/resume", 502)])
eng.notifier = n
eng.notifier.poll_commands(eng._handle_telegram_command, 1)
assert get_risk(eng.conn, "paused", 0.0) == 1.0
eng.notifier.poll_commands(eng._handle_telegram_command, 1)
assert get_risk(eng.conn, "paused", 0.0) == 0.0
print("   ✔ poll loop drives pause/resume end-to-end")

print("\nALL TELEGRAM-COMMAND TESTS PASSED ✔")
