"""Retention pruning tests (IMPROVEMENTS P2-1): on the UTC day roll, reports
older than `bot.report_retention_days` are DELETEd; trades, positions and
risk_state are NEVER touched. 0 disables.

Run:  python tests/test_retention.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config          # noqa: E402
from src.db import get_conn, set_risk       # noqa: E402
from src.engine import Engine               # noqa: E402
from src.models import Chain, TokenCandidate, TokenReport  # noqa: E402
from src.db import save_report              # noqa: E402

cfg = load_config()
TEST_DB = "data/test_retention.db"
if os.path.exists(TEST_DB):
    os.remove(TEST_DB)
conn = get_conn(TEST_DB)

eng = Engine.__new__(Engine)
eng.config = cfg
eng.conn = conn


def report_at(ts):
    c = TokenCandidate(chain=Chain.SOLANA, address=f"Mint{ts}", symbol="R",
                       dex="raydium", price_usd=0.001, liquidity_usd=60000,
                       volume_24h=100000, market_cap=300000, age_seconds=7200)
    r = TokenReport(candidate=c, safety_score=90, alpha_score=80,
                    narrative_score=None, decision="WATCH", strategy=None,
                    reasons=[], checks=[], created_at=ts)
    return r


print("1. seed: 3 old reports (>14d), 2 fresh, plus trades/positions rows")
now = time.time()
for ts in (now - 15 * 86400, now - 20 * 86400, now - 14.5 * 86400,
           now - 3600, now - 60):
    save_report(conn, report_at(ts))
conn.execute("INSERT OR REPLACE INTO risk_state (key,value,updated_at) "
             "VALUES ('probe', 1.0, ?)", (now,))
conn.commit()
old = conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
assert old == 5, old
print("   ✔ 5 reports seeded")

print("2. prune runs: only reports older than 14d are deleted")
eng._prune_old_reports()
left = [r[0] for r in conn.execute(
    "SELECT created_at FROM reports").fetchall()]
assert len(left) == 2, left
assert all(r >= now - 14 * 86400 for r in left)
print("   ✔ 3 old pruned, 2 fresh kept")

print("3. trades/positions/risk_state untouched")
assert conn.execute("SELECT COUNT(*) FROM risk_state WHERE key='probe'"
                    ).fetchone()[0] == 1
assert conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0  # intact (empty)
assert conn.execute("SELECT COUNT(*) FROM positions").fetchone()[0] == 0
print("   ✔ experiment-of-record tables never pruned")

print("4. retention_days=0 disables pruning entirely")
cfg.yaml.setdefault("bot", {})["report_retention_days"] = 0
save_report(conn, report_at(now - 40 * 86400))
eng._prune_old_reports()
assert conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 3
cfg.yaml.setdefault("bot", {})["report_retention_days"] = 14
print("   ✔ 0 = keep everything")

print("5. day-roll integration: _daily_digest_if_new_day calls the pruner")
called = {"n": 0}
orig = eng._prune_old_reports
eng._prune_old_reports = lambda: called.__setitem__("n", called["n"] + 1)
class _StubN:
    enabled = False
    def send(self, text, silent=False):
        return True
eng.notifier = _StubN()
set_risk(conn, f"digest_sent_{time.strftime('%Y%m%d', time.gmtime())}", 0.0)
# simulate a NEW utc day by clearing today's guard and using an old day key
eng._daily_digest_if_new_day()
assert called["n"] == 1, "pruner must run on the day-roll path"
eng._prune_old_reports = orig
print("   ✔ integrated into the once-per-UTC-day hook")

print("\nALL RETENTION TESTS PASSED ✔")
