"""SQLite persistence: candidates, checks, reports, trades, positions, blacklist.

Lightweight and crash-safe enough for a single-process bot. All tables are
created on import. Restarting the process keeps history (important for the
loss-streak cooldown, blacklist and the strategy self-audit).
"""
from __future__ import annotations

import os
import sqlite3
import time
from typing import Dict, List, Optional

from .models import Chain, TokenReport, Trade, Position

DEFAULT_DB = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "bot.db")


def get_conn(path: str = None):
    """Returns the DB connection for the active backend:
    - an EXPLICIT path argument always opens that local SQLite file (tests,
      local tooling) — Turso env keys must never hijack a named test DB
    - path=None (the cloud/engine default): TURSO_DATABASE_URL +
      TURSO_AUTH_TOKEN set -> Turso (cloud, HTTP libsql); otherwise the
      local SQLite file (BOT_DB_PATH env overrides; Vercel uses /tmp/bot.db)
    Schema init runs on both (idempotent CREATE IF NOT EXISTS + ALTERs)."""
    explicit = path is not None
    local_pin = os.environ.get("BOT_DB_LOCAL", "").strip() == "1"
    path = path or os.environ.get("BOT_DB_PATH") or DEFAULT_DB
    turso_url = "" if (explicit or local_pin) else os.environ.get(
        "TURSO_DATABASE_URL", "").strip()
    turso_token = "" if (explicit or local_pin) else os.environ.get(
        "TURSO_AUTH_TOKEN", "").strip()
    if not turso_url and not explicit and not local_pin:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))
        turso_url = os.environ.get("TURSO_DATABASE_URL", "").strip()
        turso_token = os.environ.get("TURSO_AUTH_TOKEN", "").strip()
    if turso_url and turso_token:
        from .db_remote import make_turso_conn
        conn = make_turso_conn(turso_url, turso_token)
        _init(conn)
        return conn
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    _init(conn)
    return conn


def _init(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chain TEXT, address TEXT, symbol TEXT, name TEXT, dex TEXT,
            price_usd REAL, liquidity_usd REAL, volume_24h REAL, market_cap REAL,
            age_seconds REAL, safety_score REAL, alpha_score REAL,
            narrative_score REAL, decision TEXT, strategy TEXT,
            reasons TEXT, checks TEXT, created_at REAL
        );
        CREATE TABLE IF NOT EXISTS trades (
            id TEXT PRIMARY KEY, chain TEXT, address TEXT, symbol TEXT, side TEXT,
            size_usd REAL, price_usd REAL, pnl_usd REAL, status TEXT,
            opened_at REAL, closed_at REAL, exit_reason TEXT, strategy TEXT, mode TEXT
        );
        CREATE TABLE IF NOT EXISTS positions (
            trade_id TEXT PRIMARY KEY, chain TEXT, address TEXT, symbol TEXT,
            size_usd REAL, entry_price REAL, current_price REAL,
            tp_hit TEXT, stop_loss_price REAL, trailing_peak REAL,
            break_even INTEGER, strategy TEXT, opened_at REAL, mode TEXT,
            closed INTEGER DEFAULT 0, sold_fraction REAL DEFAULT 0,
            closed_at REAL, exit_reason TEXT DEFAULT '',
            realized_pnl REAL DEFAULT 0, liq_at_entry REAL DEFAULT 0,
            watch_wallet TEXT DEFAULT '', watch_wallet_since REAL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS blacklist (
            chain TEXT, address TEXT, reason TEXT, until REAL, PRIMARY KEY (chain, address)
        );
        CREATE TABLE IF NOT EXISTS risk_state (
            key TEXT PRIMARY KEY, value REAL, updated_at REAL
        );
        CREATE TABLE IF NOT EXISTS llm_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            state TEXT, reason TEXT, until REAL, updated_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_reports_addr ON reports(chain, address);
        CREATE INDEX IF NOT EXISTS idx_reports_created ON reports(created_at);
        """
    )
    conn.commit()
    # migrations for databases created before these columns existed
    for stmt in (
        "ALTER TABLE positions ADD COLUMN closed INTEGER DEFAULT 0",
        "ALTER TABLE positions ADD COLUMN sold_fraction REAL DEFAULT 0",
        "ALTER TABLE positions ADD COLUMN closed_at REAL",
        "ALTER TABLE positions ADD COLUMN exit_reason TEXT DEFAULT ''",
        "ALTER TABLE positions ADD COLUMN realized_pnl REAL DEFAULT 0",
        "ALTER TABLE positions ADD COLUMN liq_at_entry REAL DEFAULT 0",
        "ALTER TABLE positions ADD COLUMN watch_wallet TEXT DEFAULT ''",
        "ALTER TABLE positions ADD COLUMN watch_wallet_since REAL DEFAULT 0",
        "ALTER TABLE positions ADD COLUMN entry_costs_usd REAL DEFAULT 0",
    ):
        try:
            conn.execute(stmt)
        except sqlite3.OperationalError:
            pass  # column already exists


def save_report(conn: sqlite3.Connection, r: TokenReport) -> None:
    import json
    conn.execute(
        """INSERT INTO reports
           (chain,address,symbol,name,dex,price_usd,liquidity_usd,volume_24h,
            market_cap,age_seconds,safety_score,alpha_score,narrative_score,
            decision,strategy,reasons,checks,created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            r.candidate.chain.value, r.candidate.address, r.candidate.symbol,
            r.candidate.name, r.candidate.dex, r.candidate.price_usd,
            r.candidate.liquidity_usd, r.candidate.volume_24h, r.candidate.market_cap,
            r.candidate.age_seconds, r.safety_score, r.alpha_score,
            r.narrative_score if r.narrative_score is not None else -1,
            r.decision, r.strategy, json.dumps(r.reasons),
            json.dumps([{"name": c.name, "status": c.status.value,
                         "weight": c.weight, "reason": c.reason,
                         "source": c.source} for c in r.checks]), r.created_at,
        ),
    )
    conn.commit()


def save_trade(conn: sqlite3.Connection, t: Trade) -> None:
    conn.execute(
        """INSERT OR REPLACE INTO trades
           (id,chain,address,symbol,side,size_usd,price_usd,pnl_usd,status,
            opened_at,closed_at,exit_reason,strategy,mode)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (t.id, t.chain.value, t.address, t.symbol, t.side, t.size_usd,
         t.price_usd, t.pnl_usd, t.status, t.opened_at,
         t.closed_at, t.exit_reason, t.strategy, t.mode),
    )
    conn.commit()


def save_position(conn: sqlite3.Connection, p: Position) -> None:
    import json
    conn.execute(
        """INSERT OR REPLACE INTO positions
           (trade_id,chain,address,symbol,size_usd,entry_price,current_price,
            tp_hit,stop_loss_price,trailing_peak,break_even,strategy,opened_at,mode,
            entry_costs_usd)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (p.trade_id, p.chain.value, p.address, p.symbol, p.size_usd,
         p.entry_price, p.current_price, json.dumps(p.tp_hit),
         p.stop_loss_price, p.trailing_peak, int(p.break_even),
         p.strategy, p.opened_at, p.mode, float(p.entry_costs_usd)),
    )
    conn.commit()


def get_open_positions(conn: sqlite3.Connection,
                       mode: Optional[str] = None) -> List[Dict]:
    if mode:
        rows = conn.execute(
            "SELECT * FROM positions WHERE closed=0 AND mode=? ORDER BY opened_at",
            (mode,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM positions WHERE closed=0").fetchall()
    return [dict(r) for r in rows]


def get_recent_trades(conn: sqlite3.Connection, limit: int = 50) -> List[Dict]:
    rows = conn.execute(
        "SELECT * FROM trades ORDER BY opened_at DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


def add_blacklist(conn: sqlite3.Connection, chain: Chain, address: str,
                  reason: str, hours: int = 24 * 30) -> None:
    until = time.time() + hours * 3600
    conn.execute(
        "INSERT OR REPLACE INTO blacklist (chain,address,reason,until) VALUES (?,?,?,?)",
        (chain.value, address.lower(), reason, until),
    )
    conn.commit()


def is_blacklisted(conn: sqlite3.Connection, chain: Chain, address: str) -> Optional[str]:
    row = conn.execute(
        "SELECT reason,until FROM blacklist WHERE chain=? AND address=?",
        (chain.value, address.lower()),
    ).fetchone()
    if not row:
        return None
    if row["until"] and row["until"] < time.time():
        return None
    return row["reason"]


def set_risk(conn: sqlite3.Connection, key: str, value: float,
             ledger: str = None) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO risk_state (key,value,updated_at) VALUES (?,?,?)",
        (_risk_key(key, ledger), value, time.time()),
    )
    conn.commit()


def get_risk(conn: sqlite3.Connection, key: str, default: float = 0.0,
             ledger: str = None) -> float:
    row = conn.execute("SELECT value FROM risk_state WHERE key=?",
                       (_risk_key(key, ledger),)).fetchone()
    return row["value"] if row else default


# ------------------------------------------------------------------ #
# TRIAL LEDGER (docs/IMPROVEMENTS.md live-trial plan): when BOT_TRIAL_MODE=1
# the instance writes a SEPARATE ledger into the SAME database — every
# risk_state key is prefixed "trial:" and every trade/position row gets
# mode='trial'. The control ($1k paper) instance stays untouched because it
# never sets that env. active_mode() is read per call (no caching) so tests
# can switch ledgers in-process.
# ------------------------------------------------------------------ #
def active_mode() -> str:
    return "trial" if os.environ.get("BOT_TRIAL_MODE", "").strip() == "1" \
        else "paper"


def _risk_key(key: str, ledger: str = None) -> str:
    # explicit ledger argument (dashboard ?ledger=trial views) wins over the
    # process env — same rule the env flip uses, just per-request
    effective = ledger or active_mode()
    return f"trial:{key}" if effective == "trial" else key


def set_llm_state(conn: sqlite3.Connection, state: str, reason: str,
                  until: float = 0.0) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO llm_state (id, state, reason, until, updated_at) "
        "VALUES (1, ?, ?, ?, ?)", (state, reason, until, time.time()))
    conn.commit()


def get_llm_state(conn: sqlite3.Connection) -> Optional[Dict]:
    row = conn.execute(
        "SELECT state, reason, until, updated_at FROM llm_state WHERE id=1"
    ).fetchone()
    return dict(row) if row else None
