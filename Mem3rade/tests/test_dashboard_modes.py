"""Dashboard trading-mode configurator tests: the setup page renders
BOT_ENTRY_MODE as a SELECT (Hands-Free / Ask First), non-secret setting
fields show their real value (unmasked), secrets stay masked, and
update_env persists a mode choice to .env (backed up + restored).

Run:  python tests/test_dashboard_modes.py
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config            # noqa: E402
import dashboard.server as ds                 # noqa: E402

cfg = load_config()

print("1. setup page renders BOT_ENTRY_MODE as a select with both modes")
html = ds._setup_fields_html({"BOT_ENTRY_MODE": "ask"})
assert '<select name="BOT_ENTRY_MODE">' in html
assert '<option value="auto">Hands-Free' in html
assert '<option value="ask" selected>Ask First' in html, "ask must be preselected"
html2 = ds._setup_fields_html({"BOT_ENTRY_MODE": "auto"})
assert 'value="auto" selected>' in html2
print("   ✔ select + correct preselection")

print("2. plain secret fields still render as password inputs")
assert 'type="password" name="TELEGRAM_BOT_TOKEN"' in html2
assert 'type="password" name="GITHUB2_PAT"' in html2
print("   ✔ secrets unaffected")

print("3. status rows: setting fields unmasked, secrets masked")
# stub the env reader (production re-reads .env per request — the masking
# RULES are what we test here)
ds._env_values = lambda: {"BOT_ENTRY_MODE": "ask",
                          "BOT_COPILOT_WAIT_SECONDS": "",
                          "GITHUB2_PAT": "ghp_" + "a" * 36,
                          "TELEGRAM_BOT_TOKEN": "123:AAA"}
rows = {r["name"]: r for r in ds._env_status_rows()}
assert rows["BOT_ENTRY_MODE"]["masked"] == "ask"
assert rows["BOT_COPILOT_WAIT_SECONDS"]["masked"] in (None, "")
assert rows["GITHUB2_PAT"]["masked"] and rows["GITHUB2_PAT"]["masked"] != \
    "ghp_" + "a" * 36
print("   ✔ masking rules correct")

print("4. update_env persists a mode choice (real .env backed up + restored)")
ENV = os.path.join(os.getcwd(), ".env")
backup = ENV + ".testbak"
shutil.copy2(ENV, backup)
try:
    changed = ds.update_env({"BOT_ENTRY_MODE": ["ask"]})
    assert any(c.startswith("BOT_ENTRY_MODE") for c in changed), changed
    on_disk = [ln for ln in open(ENV).read().splitlines()
               if ln.startswith("BOT_ENTRY_MODE=")]
    assert on_disk == ["BOT_ENTRY_MODE=ask"], on_disk
    # reload sees it
    cfg2 = load_config()
    assert cfg2.secrets["BOT_ENTRY_MODE"] == "ask"
    # restore: clear via update_env clear-checkbox path
    ds.update_env({"clear_BOT_ENTRY_MODE": ["on"]})
    on_disk = [ln for ln in open(ENV).read().splitlines()
               if ln.startswith("BOT_ENTRY_MODE=")]
    assert on_disk in ([], ["BOT_ENTRY_MODE="]), on_disk
    print("   ✔ save + clear round-trip OK (engine hot-reload picks it up)")
finally:
    shutil.copy2(backup, ENV)
    os.remove(backup)
    # load_dotenv(override=True) only overrides keys PRESENT in .env — the
    # value set during test 4 lingers in os.environ after restore; pop it
    os.environ.pop("BOT_ENTRY_MODE", None)

print("5. status_payload exposes entry_mode for the dashboard pill")
from src.db import get_conn                   # noqa: E402
import tempfile
tmpdb = os.path.join(tempfile.mkdtemp(), "m.db")
payload = ds.status_payload(get_conn(tmpdb))
assert payload["entry_mode"] in ("auto", "ask")
print("   ✔ payload entry_mode =", payload["entry_mode"])

print("\nALL DASHBOARD-MODE TESTS PASSED ✔")
