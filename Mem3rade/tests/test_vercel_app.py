"""Vercel entrypoint tests — offline, via Flask's test client. Covers the
single-app routing (page, data API, /setup note), the cron secret gate, and
the single-flight lock path. NEVER runs a real engine cycle (the lock test
returns before the Engine import; the 403 paths reject earlier still).

GOTCHA honored: load_config() RE-creates the Config — tests mutate the
shared singleton returned by cfg() instead (same object the handler uses).

Run:  python tests/test_vercel_app.py
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# temp DB BEFORE importing api.app (its setdefault must not override)
_TMP = os.path.join(tempfile.mkdtemp(prefix="vercel_app_test_"), "test.db")
os.environ["BOT_DB_PATH"] = _TMP
# BOT_DB_LOCAL=1: config.py does load_dotenv(override=True) which would
# re-inject the real Turso keys from .env — this pin forces every get_conn()
# in this process onto the local file (offline law)
os.environ["BOT_DB_LOCAL"] = "1"

from src.config import cfg as get_cfg       # noqa: E402
from src.db import get_conn, get_risk, set_risk   # noqa: E402

from api.app import app                     # noqa: E402

SECRET = "test-secret-123"
# in os.environ: the trial-ledger path rebuilds the config singleton from
# the environment (that's the point of the flip) — a dict-level value alone
# would not survive the rebuild
os.environ["CRON_SECRET"] = SECRET
app.config["TESTING"] = True
c = app.test_client()

print("1. dashboard page at /")
r = c.get("/")
assert r.status_code == 200 and "<!doctype html>" in r.data.decode().lower()
assert r.headers["Cache-Control"] == "no-store"
print("   ✔ / serves the dashboard (%d bytes, no-store)" % len(r.data))

print("2. /setup explains Vercel env vars on cloud")
r = c.get("/setup")
assert r.status_code == 200 and "Environment Variables" in r.data.decode()
print("   ✔ cloud /setup is an explanatory page (no key form)")

print("3. data API endpoints")
for path in ("/api/status", "/api/stats", "/api/blacklist",
             "/api/positions", "/api/trades", "/api/reports"):
    r = c.get(path)
    assert r.status_code == 200 and r.is_json, (path, r.status_code)
r = c.get("/api/stats?days=7")
assert r.is_json and "stats" in r.get_json()
r = c.get("/api/reports?limit=5")
assert r.is_json and "reports" in r.get_json()
print("   ✔ all 6 data endpoints return JSON from the temp DB")

print("4. POST /api/scan is a friendly no-op on cloud")
r = c.post("/api/scan")
assert r.status_code == 200 and r.get_json()["ok"] is True
print("   ✔ button no longer errors on the hosted dashboard")

print("5. cron-run rejects missing/wrong secret (403)")
# hold the control lock for the whole scenario: the correct-secret request
# must return skipped:true WITHOUT running a real scan (offline law — no
# engine import here; scenario 9's trial flip also relies on locks)
set_risk(get_conn(_TMP), "cycle_lock_until", time.time() + 90)
r = c.get("/api/cron-run")
assert r.status_code == 403
r = c.get("/api/cron-run?secret=WRONG")
assert r.status_code == 403
r = c.get("/api/cron-run?secret=SECRET", headers={"X-Cron-Secret": "WRONG"})
assert r.status_code == 403   # HEADER takes precedence over query param
r = c.get("/api/cron-run?secret=" + SECRET, headers={"X-Cron-Secret": SECRET})
assert r.status_code == 200 and r.get_json().get("skipped") is True
print("   ✔ absent/wrong ⇒ 403; header precedence; correct ⇒ skipped (locked)")

print("6. secret-unset config refuses everything")
get_cfg().secrets["CRON_SECRET"] = ""
r = c.get("/api/cron-run?secret=whatever")
assert r.status_code == 403
get_cfg().secrets["CRON_SECRET"] = SECRET
print("   ✔ unset CRON_SECRET ⇒ 403 even with a guessable param")

print("7. single-flight lock: held lock ⇒ skipped:true, no engine run")
get_cfg().secrets["CRON_SECRET"] = SECRET
set_risk(get_conn(_TMP), "cycle_lock_until", time.time() + 90)
r = c.get("/api/cron-run?secret=" + SECRET)
body = r.get_json()
assert r.status_code == 200 and body.get("skipped") is True, body
assert not any(m == "src.engine" for m in sys.modules), \
    "Engine must NOT be imported when the lock is held"
r = c.get("/api/cron-run", headers={"X-Cron-Secret": SECRET})
assert r.status_code == 200 and r.get_json().get("skipped") is True
print("   ✔ lock held ⇒ {'skipped': true} via query AND header auth")

print("8. unknown path → 404")
assert c.get("/api/nope").status_code == 404
assert c.get("/nothing").status_code == 404
print("   ✔ 404s handled")

print("9. ledger param: ?ledger=trial runs the TRIAL ledger in the SAME "
      "project (one deployment, two cron jobs)")
# namespaced lock held ⇒ the trial invocation skips WITHOUT a scan, but the
# whole param/env-flip/config-profile plumbing still runs
set_risk(get_conn(_TMP), "cycle_lock_until", time.time() + 90, ledger="trial")
r = c.get("/api/cron-run?ledger=trial", headers={"X-Cron-Secret": SECRET})
body = r.get_json()
assert r.status_code == 200 and body.get("skipped") is True, body
assert body.get("ledger") == "trial", body
assert get_risk(get_conn(_TMP), "cycle_lock_until", 0.0,
                ledger="trial") > time.time()   # the TRIAL lock was checked
# control lock untouched by the trial invocation
r = c.get("/api/cron-run", headers={"X-Cron-Secret": SECRET})
assert r.get_json().get("ledger") == "paper", r.get_json()
r = c.get("/api/cron-run?ledger=bogus", headers={"X-Cron-Secret": SECRET})
assert r.status_code == 400, r.get_json()
print("   ✔ trial ledger flips config+state namespaces; control intact; "
      "bogus ⇒ 400")

print("10. dashboard/API ?ledger=trial view")
conn = get_conn(_TMP)
set_risk(conn, "realized_pnl", -7.5, ledger="trial")
set_risk(conn, "peak_bankroll", 100.0, ledger="trial")
from dashboard.server import json_payload, status_payload
sp = status_payload(conn, ledger="trial")
assert sp["ledger"] == "trial" and sp["mode"] == "trial"
assert abs(sp["realized_pnl"] - (-7.5)) < 1e-9
assert abs(sp["bankroll"] - 92.5) < 1e-9     # trial starting = 100
assert sp["n_open_positions"] == 0
spc = status_payload(conn, ledger="paper")
assert spc["ledger"] == "paper" and spc["realized_pnl"] == 0.0
r = c.get("/api/status?ledger=trial")
assert r.get_json().get("ledger") == "trial"
print("   ✔ ?ledger=trial serves the $100 ledger; paper view separate")

print("\nALL VERCEL APP TESTS PASSED ✔")
