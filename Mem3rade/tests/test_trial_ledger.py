"""Trial ledger tests (docs/IMPROVEMENTS.md live-trial plan): BOT_TRIAL_MODE=1
must give the instance a COMPLETELY separate ledger inside the same DB —
prefixed risk_state, mode='trial' rows, filtered reads — while the control
($1k paper) instance stays untouched. Run: python tests/test_trial_ledger.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config            # noqa: E402
from src.models import Chain, TokenCandidate  # noqa: E402

cfg = load_config()
cfg.override({"risk": {"mode": "paper", "use_real_quotes": False}})


def cand(sym, addr):
    return TokenCandidate(chain=Chain.SOLANA, address=addr, symbol=sym,
                          dex="pumpfun", price_usd=0.001, liquidity_usd=20000,
                          volume_24h=100000, market_cap=300000,
                          age_seconds=7200)


print("1. risk_state keys are prefixed 'trial:' under BOT_TRIAL_MODE=1")
os.environ["BOT_TRIAL_MODE"] = "1"
import importlib
import src.db as db
importlib.reload(db)                       # re-read env at module level helpers
from src.db import (get_conn, get_risk, set_risk, get_open_positions,
                    active_mode)
assert active_mode() == "trial"
DB = "data/test_trial.db"
if os.path.exists(DB):
    os.remove(DB)
conn = get_conn(DB)
set_risk(conn, "paused", 1.0)
row = conn.execute("SELECT key FROM risk_state WHERE key LIKE 'trial:%'"
                   ).fetchall()
assert len(row) == 1, list(map(tuple, row))
# a control-style read (paper mode) must NOT see the trial value
os.environ.pop("BOT_TRIAL_MODE")
assert active_mode() == "paper"
assert get_risk(conn, "paused", 0.0) == 0.0, "trial state leaked into control!"
os.environ["BOT_TRIAL_MODE"] = "1"
assert get_risk(conn, "paused", 0.0) == 1.0
print("   ✔ trial:/plain namespaces are fully isolated")

print("2. PaperBroker stamps mode='trial'; ledger reads filter correctly")
from src.execution.paper import PaperBroker
assert db.active_mode() == "trial"
broker = PaperBroker(cfg, conn)
t = broker.buy(cand("TRYM", "TrialMint1111111111111111111111111111111111"),
               25, strategy="momentum")
assert t.mode == "trial", t.mode
assert len(get_open_positions(conn, mode="trial")) == 1
assert len(get_open_positions(conn, mode="paper")) == 0
assert len(get_open_positions(conn, mode=None)) == 1   # unfiltered sees all
sell = broker.sell(t.id, 0.002, 1.0, "test", 20000)
assert sell.mode == "trial"
print("   ✔ trial rows written; paper-mode reader sees NOTHING of them")

print("3. trial bankroll isolation: control's realized_pnl untouched by trial close")
os.environ.pop("BOT_TRIAL_MODE")
control_realized = get_risk(conn, "realized_pnl", 0.0)
os.environ["BOT_TRIAL_MODE"] = "1"
from src.risk.manager import RiskManager
tr = RiskManager(load_config(), conn)
tr.record_close(100.0, sell.pnl_usd)
assert abs(get_risk(conn, "realized_pnl", 0.0) - sell.pnl_usd) < 1e-9  # env=trial → key auto-prefixed
os.environ.pop("BOT_TRIAL_MODE")
assert get_risk(conn, "realized_pnl", 0.0) == control_realized
print("   ✔ trial PnL bookkeeping lives only under trial:realized_pnl")

print("4. load_config trial profile: driven by the `trial:` YAML section "
      "(NOT env — tunables live in git)")
os.environ["BOT_TRIAL_MODE"] = "1"
for k in ("TRIAL_STARTING_BANKROLL", "TRIAL_RISK_PER_TRADE_PCT",
          "TRIAL_MAX_POSITION_PCT", "TRIAL_MAX_OPEN_POSITIONS",
          "TRIAL_STRICT_CHECKS"):
    os.environ.pop(k, None)                # must be ignored now
import src.config as cfgmod
import yaml as _yaml
cfgmod._cfg = None                       # force a fresh load
tcfg = cfgmod.load_config()
assert tcfg.get("risk", "starting_bankroll_usd", default=1000) == 100.0
assert tcfg.get("risk", "risk_per_trade_pct") == 6.0
assert tcfg.get("risk", "max_position_pct") == 20.0
assert tcfg.get("risk", "max_open_positions") == 3
assert tcfg.get("safety", "require_sell_route", default="warn") == "block"
assert tcfg.get("risk", "mode") == "paper"     # trial is paper until guard flow
# PROVE yaml is the source: a temp yaml with different trial numbers must
# flow straight into the effective risk profile
import tempfile, pathlib
y = _yaml.safe_load(open("config.yaml"))
y["trial"].update({"starting_bankroll_usd": 55.0, "risk_per_trade_pct": 8.0,
                   "max_open_positions": 2, "strict_checks": False})
tmp = pathlib.Path(tempfile.mkdtemp()) / "trial.yaml"
tmp.write_text(_yaml.safe_dump(y))
cfgmod._cfg = None
tcfg2 = cfgmod.load_config(yaml_path=str(tmp))
assert tcfg2.get("risk", "starting_bankroll_usd") == 55.0
assert tcfg2.get("risk", "risk_per_trade_pct") == 8.0
assert tcfg2.get("risk", "max_open_positions") == 2
assert tcfg2.get("safety", "require_sell_route", default="warn") == "warn"
cfgmod._cfg = None                       # restore the real config
print("   ✔ yaml `trial:` section → profile (55/8%/2/no-strict honored)")

print("5. engine.mode + stats under trial env")
from src.engine import Engine
from src.stats import compute
eng = Engine.__new__(Engine)
eng.mode = db.active_mode()
assert eng.mode == "trial"
s = compute(conn, 100.0, mode="trial")
assert s["closed_trades"] == 1 and abs(s["realized_pnl"] - sell.pnl_usd) < 1e-9
s_paper = compute(conn, 1000.0, mode="paper")
assert s_paper["closed_trades"] == 0
print("   ✔ engine.mode='trial'; stats compute separates ledgers")

# cleanup: restore control env
os.environ.pop("BOT_TRIAL_MODE", None)
cfgmod._cfg = None
print("\nALL TRIAL-LEDGER TESTS PASSED ✔")
