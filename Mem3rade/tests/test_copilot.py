"""Copilot mode tests: 1-tap Telegram opportunity cards gate ENTRIES only;
exits stay machine-enforced; every failure mode is fail-closed (no entry).

Engine-level scenarios use a stub notifier; notifier-level scenarios use a
mocked Bot API (no network). Run: python tests/test_copilot.py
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
# yaml-driven mode tests: the env var (dashboard/.env) overrides yaml by
# design — pin it off so set_mode() below is actually consulted
os.environ.pop("BOT_ENTRY_MODE", None)
os.environ.pop("BOT_COPILOT_WAIT_SECONDS", None)
cfg.secrets.pop("BOT_ENTRY_MODE", None)
cfg.secrets.pop("BOT_COPILOT_WAIT_SECONDS", None)

TEST_DB = "data/test_copilot.db"
if os.path.exists(TEST_DB):
    os.remove(TEST_DB)

eng = Engine.__new__(Engine)
eng.config = cfg
eng.conn = get_conn(TEST_DB)
eng.mode = "paper"
eng.exit_cfg = {"stop_loss_pct": -30, "take_profits": [100, 200],
                "trailing_stop_pct": 25}
eng.risk = RiskManager(cfg, eng.conn)
eng.broker = PaperBroker(cfg, eng.conn)
eng.notifier = Notifier(cfg)
eng.notifier.enabled = False            # tests must NEVER text real Telegram
eng.llm = NarrativeEngine(cfg, eng.conn)
eng._assign_watch_wallet = lambda c, tid: None   # would hit RugCheck


def cand(address, chain=Chain.SOLANA, symbol="COPI"):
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


class StubNotifier(Notifier):
    """Real notifier (disabled — no Telegram traffic) with the two copilot
    methods scripted: records card calls, returns the scripted verdict."""
    def __init__(self, verdict):
        super().__init__(cfg)
        self.enabled = False            # hard-off: tests must never send
        self.verdict = verdict
        self.cards = []
        self.waits = []

    def send_opportunity_card(self, card, card_id):
        self.cards.append((card, card_id))
        return True

    def wait_for_approval(self, card_id, timeout_s):
        self.waits.append((card_id, timeout_s))
        return self.verdict


def set_mode(mode):
    cfg.yaml.setdefault("bot", {})["entry_mode"] = mode


ADDR = "CopiMint11111111111111111111111111111111111"

print("1. autopilot (default): no card, entry proceeds")
set_mode("autopilot")
stub = StubNotifier("approved")
eng.notifier = stub
r = FakeReport()
eng._enter(cand(ADDR), r)
assert len(stub.cards) == 0, "autopilot must not send cards"
assert len(get_open_positions(eng.conn)) == 1 and r.decision == "BUY"
print("   ✔ entered without any card")

print("2. copilot + APPROVED tap → entry executes, card was sent")
set_mode("copilot")
stub = StubNotifier("approved")
eng.notifier = stub
r = FakeReport()
eng._enter(cand("ApprovedMint11111111111111111111111111111", symbol="APPR"),
           r)
assert len(stub.cards) == 1 and stub.waits[0][1] == 45, \
    (len(stub.cards), stub.waits, os.environ.get("BOT_COPILOT_WAIT_SECONDS"),
     cfg.get("bot", "copilot_wait_seconds", default=None))
card = stub.cards[0][0]
assert card["symbol"] == "APPR" and card["stop_loss_pct"] == -30 \
    and card["tps"] == [100, 200] and card["trail_pct"] == 25
assert len(get_open_positions(eng.conn)) == 2 and r.decision == "BUY"
print("   ✔ card sent (full exit plan included), tap honored, entered")

print("3. copilot + DISMISS → WATCH, no position/trade rows")
n_open = len(get_open_positions(eng.conn))
stub = StubNotifier("dismissed")
eng.notifier = stub
r = FakeReport()
eng._enter(cand("DismissMint111111111111111111111111111111", symbol="DISM"),
           r)
assert len(get_open_positions(eng.conn)) == n_open, "position added on dismiss!"
assert r.decision == "WATCH" and any("dismissed" in x for x in r.reasons)
print("   ✔ no entry, decision WATCH")

print("4. copilot + TIMEOUT → same (fail-closed)")
stub = StubNotifier("timeout")
eng.notifier = stub
r = FakeReport()
eng._enter(cand("TimeOutMint1111111111111111111111111111111", symbol="TMO"),
           r)
assert len(get_open_positions(eng.conn)) == n_open
assert r.decision == "WATCH" and any("timeout" in x for x in r.reasons)
print("   ✔ no entry on timeout")

print("5. copilot + card-send failure → fail-closed, poll never called")
class DeadNotifier:
    def send_opportunity_card(self, card, card_id):
        return False
    def wait_for_approval(self, card_id, timeout_s):
        raise AssertionError("must not be polled when the card failed")
eng.notifier = DeadNotifier()
r = FakeReport()
eng._enter(cand("DeadCardMint111111111111111111111111111111", symbol="DEAD"),
           r)
assert len(get_open_positions(eng.conn)) == n_open and r.decision == "WATCH"
print("   ✔ no entry, no poll")

# ------------------------------------------------------------------ #
# notifier-level: Bot API mocked — keyboard shape, chat-id security,
# callback filtering, answerCallbackQuery, fail-closed on API error
# ------------------------------------------------------------------ #
print("6. notifier: card carries the inline keyboard; poll honors ONLY our chat")
n = Notifier(cfg)
n.enabled = True
n.token, n.chat_id = "123:fake", "42"
calls = []

def fake_api(method, payload, timeout_override=None):
    calls.append((method, payload))
    if method == "sendMessage":
        assert "inline_keyboard" in payload["reply_markup"]
        cb = payload["reply_markup"]["inline_keyboard"][0]
        assert cb[0]["callback_data"].startswith("copilot:") and \
            cb[0]["text"] == "⚡ Approve" and cb[1]["text"] == "✕ Dismiss"
        return {"message_id": 777}
    if method == "getUpdates":
        if not fake_api.updates:
            return []
        upd = fake_api.updates.pop(0)
        return upd
    if method == "answerCallbackQuery":
        return {"ok": True}
    return None

n._tg = fake_api
assert n.send_opportunity_card({"symbol": "X", "wait_s": 45}, "abc123") is True
fake_api.updates = [[{"update_id": 5, "callback_query": {
    "id": "q1", "data": "copilot:abc123:yes",
    "from": {"id": 999},                      # WRONG user id
    "message": {"chat": {"id": 42}}}}],
    [{"update_id": 6, "callback_query": {
    "id": "q2", "data": "copilot:abc123:yes",
    "from": {"id": 42}, "message": {"chat": {"id": 42}}}}]]
assert n.wait_for_approval("abc123", 5) == "approved"
answered = [p for m, p in calls if m == "answerCallbackQuery"]
assert any(p["callback_query_id"] == "q2" for p in answered), \
    "stranger tap must NOT be answered/honored"
print("   ✔ stranger tap ignored, owner tap approved, spinner answered")

print("7. notifier: API failure ⇒ timeout (fail-closed)")
n2 = Notifier(cfg)
n2.enabled = True
n2._tg = lambda m, p, timeout_override=None: None          # every API call fails
assert n2.wait_for_approval("zzz", 3) == "timeout"
print("   ✔ fail-closed verdict")

cfg.yaml.setdefault("bot", {})["entry_mode"] = "auto"   # restore default

# ------------------------------------------------------------------ #
# dashboard/env-driven mode (BOT_ENTRY_MODE): secrets OVERRIDE yaml;
# unknown values FAIL CLOSED to ask
# ------------------------------------------------------------------ #
print("8. BOT_ENTRY_MODE env overrides yaml; unknown ⇒ fail-closed ask")
from src.config import normalize_entry_mode   # noqa: E402  (canonical resolver)

cfg.secrets["BOT_ENTRY_MODE"] = "ask"
assert eng._entry_mode() == "ask"
cfg.secrets["BOT_ENTRY_MODE"] = "auto"
assert eng._entry_mode() == "auto"
cfg.secrets["BOT_ENTRY_MODE"] = ""            # empty ⇒ yaml fallback (auto)
assert eng._entry_mode() == "auto"
for weird in ("garbage", "trade_pls", "LIVE!!!"):
    assert normalize_entry_mode(weird) == "ask", weird
assert normalize_entry_mode("handsfree") == "auto"
assert normalize_entry_mode("AskFirst") == "ask"
assert normalize_entry_mode("") == "auto"     # empty ⇒ auto (engine maps unset env to yaml BEFORE the resolver)
cfg.secrets["BOT_ENTRY_MODE"] = ""
print("   ✔ override, fallback, aliases and fail-closed all correct")

print("9. wait seconds: env override, bounds, junk ⇒ 45")
cfg.secrets["BOT_COPILOT_WAIT_SECONDS"] = "20"
assert eng._copilot_wait() == 20
cfg.secrets["BOT_COPILOT_WAIT_SECONDS"] = "9999"
assert eng._copilot_wait() == 240
cfg.secrets["BOT_COPILOT_WAIT_SECONDS"] = "junk"
assert eng._copilot_wait() == 45
cfg.secrets["BOT_COPILOT_WAIT_SECONDS"] = ""
print("   ✔ wait resolution correct")

print("10. ask-mode END-TO-END via env: card sent, entry waits for tap")
cfg.secrets["BOT_ENTRY_MODE"] = "ask"
stub = StubNotifier("dismissed")
eng.notifier = stub
r = FakeReport()
eng._enter(cand("EnvModeMint1111111111111111111111111111111", symbol="ENV"),
           r)
assert len(stub.cards) == 1 and len(get_open_positions(eng.conn)) == n_open
cfg.secrets["BOT_ENTRY_MODE"] = ""
print("   ✔ env-driven ask mode gates entries")

print("\nALL COPILOT TESTS PASSED ✔")
