"""Web dashboard — pure stdlib (http.server), zero extra dependencies.

Reads the bot's SQLite DB directly, so it works alongside a running bot (or
alone). Endpoints (all relative, same origin):
    /               dashboard page (inline CSS/JS, no external resources)
    /api/status     bankroll, risk state, mode, open positions
    /api/reports    recent scanned/recommended tokens
    /api/positions  open positions
    /api/trades     closed trades (pnl)
    /api/blacklist  currently blacklisted tokens
    POST /api/scan  ask the bot to scan on its next cycle

Start:  python -m dashboard.server  (or python bot.py --dashboard-only)
Bind:   0.0.0.0:8787 (override with PORT env var)
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config, normalize_entry_mode  # noqa: E402
from src.db import (get_risk, get_llm_state,  # noqa: E402
                    active_mode, get_conn)
from src.log import logger  # noqa: E402
from src.stats import compute as compute_stats  # noqa: E402


# --- key setup -------------------------------------------------------------
# Fields shown on /setup. Blank input = leave unchanged; the "clear" checkbox
# empties the slot. Values are written ONLY to the workspace .env and are
# never logged or echoed back (masked previews only).
SETUP_FIELDS = [
    ("DEEPSEEK_API_KEY", "Deepseek API key",
     "narrative scoring + plain-language rationales in alerts"),
    ("TELEGRAM_BOT_TOKEN", "Telegram bot token",
     "from @BotFather — then message your bot 'hi' once so the chat id can be discovered"),
    ("TELEGRAM_CHAT_ID", "Telegram chat id",
     "optional — auto-discovered via scripts/check_keys.py --fix after you message the bot"),
    ("HELIUS_API_KEY", "Helius API key",
     "unblocks dev-sell / only-buys emergency exits (wallet monitoring)"),
    ("HELIUS_RPC_URL", "Helius RPC URL",
     "optional — auto-built from the api key if blank"),
    ("BIRDEYE_API_KEY", "Birdeye API key", "optional enrichment feed"),
    ("GMGN_API_KEY", "GMGN API key", "optional wallet/curve intel"),
    ("RUGCHECK_API_KEY", "RugCheck API key", "optional rate-limit headroom"),
    ("GITHUB_PAT", "GitHub PAT (push token)",
     "fine-grained token: Contents read/write on ONE repo, short expiry advised — used to push this code, then sanitized from git config"),
    ("GITHUB_REPO", "GitHub repo (user/name)",
     "create it on github.com first — PRIVATE recommended for trading logic"),
    ("GITHUB2_PAT", "GitHub PAT #2 (secondary repo push)",
     "optional — token with Contents read/write on a SECOND repo; used by git_push.py --to-secondary to copy this project into <repo>/Mem3rade/"),
    ("GITHUB2_REPO", "GitHub repo #2 (user/name)",
     "optional — target repo that already has a project; Mem3rade lands in its /Mem3rade/ folder"),
    ("TURSO_DATABASE_URL", "Turso DB URL",
     "free cloud SQLite (libsql) — from app.turso.tech after creating a database (libsql://…-….turso.io)"),
    ("TURSO_AUTH_TOKEN", "Turso auth token",
     "turso db tokens create <dbname> — or the web 'Create token' button"),
    ("CRON_SECRET", "Cron trigger secret",
     "any long random string — cron-job.org sends it so ONLY your scheduler can trigger cloud cycles"),
    ("BOT_ENTRY_MODE", "Trading mode",
     "how BUYS are decided (sells are ALWAYS automatic): Hands-Free trades on its own; Ask First sends a Telegram card and waits for your ⚡ tap",
     {"kind": "select", "options": [
         ("auto", "Hands-Free — trades on its own"),
         ("ask", "Ask First — every buy needs your ⚡ tap on Telegram"),
     ]}),
    ("BOT_COPILOT_WAIT_SECONDS", "Ask-First wait (seconds)",
     "how long an Ask-First card waits for your tap before auto-dismissing (15–90 recommended)",
     {"kind": "number", "min": 10, "max": 240}),
]

ALLOWED_KEYS = {f[0] for f in SETUP_FIELDS} | {"DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL"}


def _mask(s: str) -> str:
    if not s:
        return ""
    return (s[:4] + "…" + s[-4:]) if len(s) > 10 else (s[:2] + "…")


# fields whose CURRENT value is safe to show unmasked on the setup page
# (they are settings, not credentials)
NON_SECRET_FIELDS = {"BOT_ENTRY_MODE", "BOT_COPILOT_WAIT_SECONDS"}


def _env_values() -> dict:
    cfg = load_config()
    return {k: cfg.secrets.get(k, "") for k in ALLOWED_KEYS}


def _env_status_rows() -> list:
    """Masked per-field status (safe to return to the client). Non-secret
    setting fields (BOT_ENTRY_MODE etc.) show their real value so the
    select preselects the active mode."""
    vals = _env_values()
    rows = []
    for f in SETUP_FIELDS:
        n, lb = f[0], f[1]
        v = vals.get(n, "")
        if n in NON_SECRET_FIELDS:
            rows.append({"name": n, "label": lb, "set": bool(v),
                         "masked": v or None})
        else:
            rows.append({"name": n, "label": lb, "set": bool(v),
                         "masked": _mask(v) or None})
    return rows


def _env_status_html() -> str:
    rows = []
    for r in _env_status_rows():
        cell = f"set ({r['masked']})" if r["set"] else "empty"
        cls = "ok" if r["set"] else "no"
        rows.append(f"<tr><td>{r['label']}</td>"
                    f"<td class=\"{cls}\">{cell}</td></tr>")
    return "".join(rows)


def _setup_fields_html(vals: dict) -> str:
    parts = []
    for f in SETUP_FIELDS:
        name, label, why = f[0], f[1], f[2]
        kind = (f[3] if len(f) > 3 else {}) or {}
        cur = vals.get(name, "")
        if kind.get("kind") == "select":
            opts = []
            for value, lbl in kind["options"]:
                sel = " selected" if cur == value else ""
                opts.append(f'<option value="{value}"{sel}>{lbl}</option>')
            parts.append(
                f'<label>{label}<select name="{name}">'
                + "".join(opts) +
                f'</select><div class="why">{why}</div></label>\n')
        elif kind.get("kind") == "number":
            mn, mx = kind.get("min"), kind.get("max")
            parts.append(
                f'<label>{label}<input type="number" name="{name}" '
                f'value="{cur or ""}" min="{mn}" max="{mx}" '
                f'autocomplete="off"><div class="why">{why}</div></label>\n'
                f'<div class="row"><input type="checkbox" name="clear_{name}" '
                f'id="c_{name}"><span>reset to default</span></div>')
        else:
            parts.append(
                f'<label>{label}<input type="password" name="{name}" '
                f'autocomplete="off"><div class="why">{why}</div></label>\n'
                f'<div class="row"><input type="checkbox" name="clear_{name}" '
                f'id="c_{name}"><span>clear this key</span></div>')
    return "\n".join(parts)


def update_env(posted: dict) -> list:
    """Write non-blank posted values into .env (update or append), honoring
    clear-checkboxes. Returns names changed. Never logs values."""
    import re
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    lines = open(path).read().splitlines() if os.path.exists(path) else []
    changed = []
    for name in sorted(ALLOWED_KEYS):
        clear = f"clear_{name}" in posted
        new_val = (posted.get(name) or [""])[0].strip()
        if not clear and not new_val:
            continue
        new_line = f"{name}={new_val if not clear else ''}"
        done = False
        for i, ln in enumerate(lines):
            if re.match(rf"^{name}=", ln):
                lines[i] = new_line
                done = True
                break
        if not done:
            lines.append(new_line)
        changed.append(f"{name} → {'(cleared)' if clear else _mask(new_val)}")
    if changed:
        with open(path, "w") as f:
            f.write("\n".join(lines) + "\n")
    return changed


def q(conn: sqlite3.Connection, sql: str, args=()) -> list:
    rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def status_payload(conn: sqlite3.Connection, ledger: str = None) -> dict:
    from src.db import get_open_positions
    import time as _t
    cfg = load_config()
    if ledger == "trial":
        starting = float(cfg.get("trial", "starting_bankroll_usd", default=100))
    else:
        starting = float(cfg.get("risk", "starting_bankroll_usd", default=1000))
    realized = get_risk(conn, "realized_pnl", 0.0, ledger=ledger)
    positions = get_open_positions(conn, mode=ledger or active_mode())
    unrealized = sum(
        (p.get("size_usd") or 0) * (1 - (p.get("sold_fraction") or 0))
        * ((p.get("current_price") or p.get("entry_price") or 0)
           / max(p.get("entry_price") or 1, 1e-12) - 1)
        for p in positions)
    return {
        "mode": ("trial" if (ledger or active_mode()) == "trial"
                 else "live" if cfg.secrets.get("ALLOW_LIVE_TRADING")
                 else "paper"),
        "ledger": ledger or active_mode(),
        "entry_mode": normalize_entry_mode(
            cfg.secrets.get("BOT_ENTRY_MODE")
            or cfg.get("bot", "entry_mode", default="auto")),
        "starting_bankroll": starting,
        "bankroll": starting + realized,
        "realized_pnl": realized,
        "unrealized_pnl": unrealized,
        "total_pnl": realized + unrealized,
        "peak_bankroll": get_risk(conn, "peak_bankroll", starting, ledger=ledger),
        "daily_pnl": get_risk(conn, "daily_pnl", 0.0, ledger=ledger),
        "loss_streak": int(get_risk(conn, "loss_streak", 0, ledger=ledger)),
        "drawdown_pct": max(0.0, ((max(get_risk(conn, "peak_bankroll", starting, ledger=ledger), starting + realized)
                          - (starting + realized)) / max(get_risk(conn, "peak_bankroll", starting, ledger=ledger), 1e-9)) * 100),
        "cooldown_until": get_risk(conn, "cooldown_until", 0.0, ledger=ledger),
        "kill_switch_tripped": get_risk(conn, "kill_switch_tripped", 0.0, ledger=ledger) > 0.5,
        "last_scan_ts": get_risk(conn, "last_scan_ts", 0.0, ledger=ledger),
        "n_open_positions": len(positions),
        "chains": cfg.get("bot", "chains", default=[]),
        "llm_enabled": bool(cfg.secrets.get("DEEPSEEK_API_KEY"))
                       and bool(cfg.get("llm", "enabled", default=True)),
        "llm_status": _llm_status_payload(conn, cfg, get_llm_state, _t,
                                          ledger=ledger),
        "telegram_enabled": bool(cfg.secrets.get("TELEGRAM_BOT_TOKEN")),
    }


def _llm_status_payload(conn, cfg, get_llm_state, _t,
                        ledger: str = None) -> dict:
    row = get_llm_state(conn) or {}
    calls = get_risk(conn, f"llm_calls_{_t.strftime('%Y%m%d', _t.gmtime())}",
                     0.0, ledger=ledger)
    return {
        "state": row.get("state") or "ok",
        "reason": row.get("reason") or "",
        "until": row.get("until") or 0.0,
        "calls_today": int(calls),
        "budget": int(cfg.get("llm", "max_calls_per_day", default=150)),
    }


# ---- shared payload builders (used by the local server AND the Vercel
# serverless functions via api/_lib.py) ------------------------------------
def json_payload(conn, path: str, qs: dict) -> dict:
    # TRIAL LEDGER: a trial instance (BOT_TRIAL_MODE=1) shows only its own
    # rows; the control instance shows only paper rows. ANY deployment can
    # also serve the other ledger per-request via ?ledger=trial|paper —
    # ONE project, both dashboards (docs/IMPROVEMENTS.md live-trial plan).
    ledger = (qs.get("ledger") or [None])[0] or active_mode()
    if ledger not in ("paper", "trial"):
        ledger = active_mode()
    if path == "/api/status":
        return status_payload(conn, ledger=ledger)
    if path == "/api/reports":
        limit = int((qs.get("limit") or ["60"])[0])
        # reports are SHARED (both ledgers scan the same universe — no
        # duplicated API load); trades/positions are ledger-filtered
        return {"reports": q(conn,
            "SELECT * FROM reports ORDER BY created_at DESC LIMIT ?", (limit,))}
    if path == "/api/positions":
        return {"positions": q(conn,
            "SELECT * FROM positions WHERE closed=0 AND mode=? "
            "ORDER BY opened_at DESC", (ledger,))}
    if path == "/api/trades":
        limit = int((qs.get("limit") or ["80"])[0])
        return {"trades": q(conn,
            "SELECT * FROM trades WHERE mode=? ORDER BY opened_at DESC "
            "LIMIT ?", (ledger, limit))}
    if path == "/api/stats":
        starting = float(load_config().get(
            "risk", "starting_bankroll_usd", default=1000))
        days = (qs.get("days") or [None])[0]
        return {"stats": compute_stats(
            conn, starting, days=int(days) if days else None, mode=ledger)}
    if path == "/api/blacklist":
        return {"blacklist": q(conn,
            "SELECT * FROM blacklist WHERE until > ? ORDER BY until DESC",
            (time.time(),))}
    return {"ok": False, "error": "not found"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quiet
        pass

    def _json(self, obj: dict, code: int = 200):
        body = json.dumps(obj, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _html(self, html: str, code: int = 200):
        body = html.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/setup":
            self._handle_setup()
            return
        if path == "/api/scan":
            conn = get_conn()      # dispatches: Turso when keys present
            conn.row_factory = sqlite3.Row
            conn.execute(
                "INSERT OR REPLACE INTO risk_state (key,value,updated_at) "
                "VALUES ('scan_requested',1,?)", (time.time(),))
            conn.commit()
            conn.close()
            self._json({"ok": True, "msg": "scan requested — runs on next cycle"})
            return
        self._json({"ok": False, "error": "unknown endpoint"}, 404)

    def _handle_setup(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8", "replace")
        posted = parse_qs(body, keep_blank_values=True)
        via_fetch = self.headers.get("X-Requested-With") == "fetch"
        n_fields = len([k for k in posted if not k.startswith("clear_")])
        try:
            changed = update_env(posted)
            logger.info("setup save: %d fields posted, %d changed (values not logged)",
                        n_fields, len(changed))
        except Exception as e:  # never leak the value into logs
            logger.warning("setup save FAILED: %s", type(e).__name__)
            if via_fetch:
                self._json({"ok": False,
                            "error": f"write failed: {type(e).__name__}"}, 500)
            else:
                self._html(f"<h1>✖ save failed ({type(e).__name__})</h1>"
                           f"<a href='/setup'>back</a>", 500)
            return
        status_rows = _env_status_rows()
        if via_fetch:
            self._json({"ok": True, "changed": changed,
                        "status": status_rows,
                        "msg": "saved — running bot hot-reloads keys within ~30s"})
        else:
            names = ", ".join(c.split(" →")[0] for c in changed) or "nothing new"
            self._html(f"""<h1>✔ saved: {names}</h1>
<p>The running bot hot-reloads keys within ~30s.
<a href="/setup">back to setup</a> · <a href="/">dashboard</a></p>""")

    def do_GET(self):
        u = urlparse(self.path)
        path, qs = u.path, parse_qs(u.query)
        conn = get_conn()          # dispatches: Turso when keys present
        conn.row_factory = sqlite3.Row
        try:
            if path == "/":
                self._html(PAGE)
            elif path == "/setup":
                vals = _env_values()
                self._html(SETUP_PAGE.replace("__STATUS__", _env_status_html())
                           .replace("__FIELDS__", _setup_fields_html(vals)))
            elif path.startswith("/api/"):
                self._json(json_payload(conn, path, qs))
            else:
                self._json({"ok": False, "error": "not found"}, 404)
        finally:
            conn.close()


SETUP_PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Memecoin Bot — Key Setup</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
  :root{--bg:#0b0e14;--card:#121722;--line:#1e2636;--txt:#dce3ee;--dim:#7c8798;
        --green:#2ecc71;--blue:#5b8def}
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:var(--bg);color:var(--txt);font:14px/1.5 ui-monospace,Menlo,
       Consolas,monospace;padding:20px;max-width:760px;margin:0 auto}
  h1{font-size:17px;margin-bottom:2px}
  .sub{color:var(--dim);font-size:12px;margin-bottom:16px}
  table{width:100%;border-collapse:collapse;background:var(--card);
        border:1px solid var(--line);border-radius:10px;overflow:hidden;
        margin-bottom:16px}
  td{padding:6px 12px;border-bottom:1px solid var(--line);font-size:12px}
  tr:last-child td{border-bottom:none}
  td.ok{color:var(--green)}td.no{color:var(--dim)}
  label{display:block;margin:14px 0 4px;font-size:12px;color:var(--txt)}
  .why{color:var(--dim);font-size:11px;margin-top:2px}
  input[type=password],input[type=text]{width:100%;background:#0e121b;color:var(--txt);
      border:1px solid var(--line);border-radius:8px;padding:9px 12px;font:inherit}
  input:focus{outline:none;border-color:var(--blue)}
  .row{display:flex;align-items:center;gap:8px;margin-top:6px}
  .row input[type=checkbox]{accent-color:var(--blue)}
  .row span{color:var(--dim);font-size:11px}
  .btn{background:var(--blue);color:#fff;border:none;border-radius:8px;
       padding:10px 22px;font:inherit;font-size:14px;cursor:pointer;margin-top:18px}
  .btn:hover{filter:brightness(1.15)}
  #msg{margin-top:14px;font-size:13px;min-height:20px;white-space:pre-wrap}
  .ok{color:var(--green)}
  .note{background:var(--card);border:1px solid var(--line);border-radius:10px;
        padding:10px 14px;font-size:11.5px;color:var(--dim);margin-bottom:16px}
</style></head><body>
<h1>🔑 Key Setup</h1>
<div class="sub">paste keys once — they go straight into the workspace <code>.env</code>,
never into chat, never logged</div>
<div class="note">This page is served by <b>your</b> sandbox preview only. Values are
stored in the workspace <code>.env</code> and shown back to you masked
(<code>sk-7f…c2a1</code>). Blank field = unchanged. The running bot
hot-reloads keys within ~30 s of saving.</div>
<h2 style="font-size:13px;color:var(--dim);margin-bottom:8px">CURRENT STATUS</h2>
<table>__STATUS__</table>
<form id="f">
__FIELDS__
<button class="btn" type="submit">Save keys</button>
</form>
<div id="msg"></div>
<script>
function renderStatus(rows){
  const tbl=document.querySelector('table');
  tbl.innerHTML=rows.map(r=>`<tr><td>${r.label}</td><td class="${r.set?'ok':'no'}">${r.set?('set ('+r.masked+')'):'empty'}</td></tr>`).join('');
}
document.getElementById('f').addEventListener('submit', async e=>{
  e.preventDefault();
  const m=document.getElementById('msg');
  m.textContent='saving…';
  const fd=new FormData(e.target);
  try{
    const r=await fetch('/setup',{method:'POST',headers:{'X-Requested-With':'fetch'},
      body:new URLSearchParams(fd)});
    const j=await r.json();
    if(j.ok){
      if(j.status) renderStatus(j.status);
      m.innerHTML='<span class="ok">✔ saved '+(j.changed.length?
        j.changed.map(c=>c.split(' →')[0]).join(', '):'nothing new')+
        ' — bot hot-reloads within ~30s. <a href="/">back to dashboard</a></span>';
    } else { m.textContent='✖ '+(j.error||'failed'); }
  }catch(err){
    m.textContent='⚠ direct save failed ('+err+'), retrying with form submit…';
    e.target.removeEventListener('submit', arguments.callee, true);
    e.target.submit();   // native fallback: server returns an HTML result page
  }
});
</script>
</body></html>
"""

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Memecoin Bot</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
  :root{--bg:#0b0e14;--card:#121722;--line:#1e2636;--txt:#dce3ee;--dim:#7c8798;
        --green:#2ecc71;--red:#e74c3c;--amber:#f1c40f;--blue:#5b8def}
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:var(--bg);color:var(--txt);font:14px/1.5 ui-monospace,
       'JetBrains Mono',Menlo,Consolas,monospace;padding:18px}
  h1{font-size:18px;letter-spacing:1px;margin-bottom:4px}
  .sub{color:var(--dim);font-size:12px;margin-bottom:16px}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
        gap:10px;margin-bottom:18px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:10px;
        padding:12px 14px}
  .card .k{color:var(--dim);font-size:11px;text-transform:uppercase;
           letter-spacing:.8px}
  .card .v{font-size:20px;margin-top:2px}
  .pos{color:var(--green)}.neg{color:var(--red)}.warn{color:var(--amber)}
  .pill{display:inline-block;padding:2px 10px;border-radius:999px;font-size:11px;
        border:1px solid var(--line)}
  .pill.paper{color:var(--blue)}.pill.live{color:var(--red)}
  .pill.on{color:var(--green)}.pill.off{color:var(--dim)}
  section{margin-bottom:22px}
  h2{font-size:13px;color:var(--dim);text-transform:uppercase;letter-spacing:1px;
     margin-bottom:8px}
  table{width:100%;border-collapse:collapse;background:var(--card);
        border:1px solid var(--line);border-radius:10px;overflow:hidden}
  th,td{padding:7px 10px;text-align:left;border-bottom:1px solid var(--line);
        font-size:12px;white-space:nowrap}
  th{color:var(--dim);font-weight:600;background:#0e121b}
  tr:last-child td{border-bottom:none}
  .btn{background:var(--blue);color:#fff;border:none;border-radius:8px;
       padding:8px 16px;font:inherit;cursor:pointer}
  .btn:hover{filter:brightness(1.15)}
  .buy{color:var(--green)}.rej{color:var(--red)}.watch{color:var(--amber)}
  .addr{max-width:120px;overflow:hidden;text-overflow:ellipsis}
  @media(max-width:700px){.addr{max-width:70px}}
</style></head><body>
<h1>MEMECOIN BOT <span id="mode" class="pill paper">?</span>
  <a href="/setup" style="float:right;font-size:12px;color:var(--blue);
     text-decoration:none;border:1px solid var(--line);border-radius:8px;
     padding:6px 12px">🔑 keys</a></h1>
<div class="sub">paper-first disciplined meme-coin screener · solana + evm</div>
<div class="grid" id="stats"></div>
<div>
  <button class="btn" onclick="fetch('/api/scan'+QS,{method:'POST'})
    .then(()=>load())">Scan now</button>
  <span class="sub" id="lastscan"></span>
</div>
<section><h2>Open positions</h2><div id="positions"></div></section>
<section><h2>Recent evaluations</h2><div id="reports"></div></section>
<section><h2>Trades</h2><div id="trades"></div></section>
<section><h2>Performance</h2><div id="perf"></div></section>
<section><h2>Blacklist (active)</h2><div id="blacklist"></div></section>
<script>
const $=id=>document.getElementById(id);
const usd=n=>(n==null?'-':Number(n).toLocaleString('en-US',{maximumFractionDigits:2,
  minimumFractionDigits:2}));
const cls=n=>n>0?'pos':(n<0?'neg':'');
function pill(txt,on){return `<span class="pill ${on?'on':'off'}">${txt}</span>`}
const QS=location.search;   // ?ledger=trial sticks to every data fetch
async function load(){
  try{
    const s=await (await fetch('/api/status'+QS)).json();
    $('mode').textContent=s.mode.toUpperCase();
    $('mode').className='pill '+s.mode;
    const cool=s.cooldown_until*1000>Date.now();
    $('stats').innerHTML=[
      ['Bankroll',usd(s.bankroll),''],
      ['Total P&L',usd(s.total_pnl),cls(s.total_pnl)],
      ['Realized',usd(s.realized_pnl),cls(s.realized_pnl)],
      ['Unrealized',usd(s.unrealized_pnl),cls(s.unrealized_pnl)],
      ['Today P&L',usd(s.daily_pnl),cls(s.daily_pnl)],
      ['Drawdown',s.drawdown_pct.toFixed(1)+'%',
        s.drawdown_pct>15?'neg':''],
      ['Positions',s.n_open_positions,''],
      ['Entries',s.entry_mode==='ask'?
        '<span class=\"pill on\">ASK FIRST</span>':
        '<span class=\"pill paper\">HANDS-FREE</span>',''],
      ['Loss streak',s.loss_streak,cool?'neg':''],
      ['Status',cool?'COOLDOWN':'ACTIVE',cool?'neg':'pos'],
      ['LLM',`<span class="pill ${s.llm_enabled&&s.llm_status.state==='ok'?'on':'off'}"
         title="${s.llm_status.reason||''}">${s.llm_enabled?
         (s.llm_status.state==='ok'?'on':s.llm_status.state+
          ' ('+s.llm_status.calls_today+'/'+s.llm_status.budget+' today)')
         :'off'}</span>`,''],
      ['Telegram',pill(s.telegram_enabled?'on':'off',s.telegram_enabled),''],
      ['Chains',(s.chains||[]).join(' ')||'-',''],
    ].map(([k,v,c])=>`<div class="card"><div class="k">${k}</div>
       <div class="v ${c}">${v}</div></div>`).join('');
    const age=s.last_scan_ts?Math.round((Date.now()/1000-s.last_scan_ts)):-1;
    $('lastscan').textContent=age>=0?`last scan ${age}s ago`:'no scan yet';

    const p=await (await fetch('/api/positions'+QS)).json();
    $('positions').innerHTML=table(['token','chain','size $','entry','now','x',
      'stop','p&l $','strategy','age'],
      (p.positions||[]).map(o=>[o.symbol,o.chain,usd(o.size_usd),
        o.entry_price.toPrecision(4),o.current_price.toPrecision(4),
        (o.current_price/o.entry_price).toFixed(2)+'x',
        (o.stop_loss_price||0).toPrecision(4),
        usd(o.realized_pnl||0),o.strategy||'-',
        Math.round((Date.now()/1000-o.opened_at)/60)+'m']));

    const r=await (await fetch('/api/reports'+QS)).json();
    $('reports').innerHTML=table(['time','token','chain','decision','alpha',
      'safety','mcap $','liq $','strategy','address'],
      (r.reports||[]).map(o=>[
        new Date(o.created_at*1000).toLocaleTimeString(),o.symbol,o.chain,
        `<span class="${(o.decision||'').toLowerCase()}">${o.decision}</span>`,
        (o.alpha_score||0).toFixed(0),(o.safety_score||0).toFixed(0),
        usd(o.market_cap),usd(o.liquidity_usd),o.strategy||'-',
        `<span class="addr" title="${o.address}">${o.address}</span>`]));

    const t=await (await fetch('/api/trades'+QS)).json();
    $('trades').innerHTML=table(['time','side','token','size $','price',
      'p&l $','exit','mode'],
      (t.trades||[]).map(o=>[
        new Date(o.opened_at*1000).toLocaleTimeString(),o.side,o.symbol,
        usd(o.size_usd),o.price_usd.toPrecision(4),usd(o.pnl_usd||0),
        o.exit_reason||'-',o.mode]));
    if(!(t.trades||[]).length)$('trades').innerHTML='<div class="sub">no trades yet</div>';

    const b=await (await fetch('/api/blacklist'+QS)).json();
    $('blacklist').innerHTML=table(['token','chain','reason','until'],
      (b.blacklist||[]).map(o=>[o.symbol||o.address,o.chain,o.reason,
        new Date(o.until*1000).toLocaleString()]));
    if(!(b.blacklist||[]).length)$('blacklist').innerHTML='<div class="sub">empty</div>';

    const st=(await (await fetch('/api/stats'+QS)).json()).stats;
    const pct=x=>x==null?'-':(x*100).toFixed(0)+'%';
    const pf=st.profit_factor===Infinity?'∞':(st.profit_factor||0).toFixed(2);
    const perf=[['Closed trades',st.closed_trades],
      ['Win rate',pct(st.win_rate)],
      ['Realized P&L',usd(st.realized_pnl)],
      ['Unrealized P&L',usd(st.unrealized_pnl)],
      ['Expectancy / trade',usd(st.expectancy_usd)],
      ['Profit factor',pf],
      ['Avg win / loss','$'+usd(st.avg_win_usd)+' / '+usd(st.avg_loss_usd)],
      ['Best / worst trade','$'+usd(st.best_trade_usd)+' / '+usd(st.worst_trade_usd)],
      ['Max drawdown',st.max_drawdown_pct.toFixed(1)+'%'],
      ['Open positions',st.open_positions]];
    $('perf').innerHTML=table(['metric','value'],perf)+
      table(['strategy','trades','win %','pnl $'],
        (st.by_strategy||[]).map(s=>[s.strategy,s.trades,
          (s.win_rate*100).toFixed(0),usd(s.pnl)]));
  }catch(e){console.error(e)}
}
function table(head,rows){
  if(!rows.length)return '<div class="sub">empty</div>';
  return `<table><tr>${head.map(h=>`<th>${h}</th>`).join('')}</tr>`+
    rows.map(r=>`<tr>${r.map(c=>`<td>${c==null?'-':c}</td>`).join('')}</tr>`).join('')+
    '</table>';
}
load();setInterval(load,30000);
</script></body></html>
"""


def serve(port: int = None) -> None:
    port = port or int(os.environ.get("PORT", 8787))
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"dashboard on http://0.0.0.0:{port}")
    srv.serve_forever()


if __name__ == "__main__":
    serve()
