from __future__ import annotations
import hmac
import json
import math
import os
import re
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Add package root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from s3ntinel.config import settings
from s3ntinel.core.collectors import collect_all_evidence
from s3ntinel.core.radar import classify_regime, compute_signals, find_contradictions
from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.execution.mode import (
    get_effective_mode,
    get_mode_payload,
    live_adapter_available,
    request_mode,
)
from s3ntinel.execution.operating_mode import (
    EXPERT,
    MEME_APPROVAL_TTL_SECONDS,
    SUPPORTED_TYPES,
    VALID_TYPES,
    consume_meme_approval,
    create_meme_approval,
    get_enabled_types,
    get_operating_mode,
    get_operating_payload,
    request_operating_mode,
)

journal = ExecutionJournal()

# --- UI rebuild read endpoints (cache: upstreams are slow/rate-limited) ---
_CHART_CACHE: dict = {}
_FEED_CHECK_CACHE: dict = {"at": 0.0, "result": None}
_CHART_SYMBOLS = {"BTCUSDT", "ETHUSDT", "SOLUSDT"}
_CHART_TIMEFRAMES = {"15m", "1h", "4h", "1d"}
_ALERTS_PATH = settings.state_dir / "price_alerts.json"
_WATCH_PREFS_PATH = settings.state_dir / "watch_prefs.json"
_NOTIF_READS_PATH = settings.state_dir / "notification_reads.json"
_CHAT_LAST_AT = 0.0


def _env_presence() -> dict:
    """Config presence booleans only — values never leave the server."""
    return {
        "database_url": bool(os.getenv("DATABASE_URL") or os.getenv("NEON_DATABASE_URL")),
        "llm_api_key": bool(os.getenv("LLM_API_KEY")),
        "telegram": bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID")),
        "listing_watch_enabled": str(os.getenv("LISTING_WATCH_ENABLED", "")).strip().lower()
        in {"1", "true", "yes", "on"},
        "api_token_configured": bool(_configured_api_token()),
    }


# --- F1 API authentication (vision §14-F1) ---
# Shared-secret gate for /api/*: when S3NTINEL_API_TOKEN is
# configured, EVERY caller must present it (X-API-Token header or
# Authorization: Bearer) -- loopback included. The earlier
# loopback-first shortcut was live-verified broken on Render
# (2027-01-01): requests arrive via Render's local proxy as
# 127.0.0.1, so "loopback is exempt" authorized the entire internet
# despite a configured token. Loopback-only access applies solely
# when NO token is configured (local dev + Vite proxy + tests);
# an unset token still fails closed for remote callers. The
# dashboard sends VITE_S3NTINEL_API_TOKEN the same way (value lives
# in the deployed bundle -- this is a single-owner shared secret,
# not per-user accounts; that is F2).
def _configured_api_token() -> str:
    return (os.getenv("S3NTINEL_API_TOKEN") or "").strip()


def _api_token_env_present() -> bool:
    """True when S3NTINEL_API_TOKEN exists in the env at all (even
    blank). Distinguishes 'unset' (local dev) from 'set but blank'
    (misconfiguration): the latter must fail closed everywhere,
    because treating it as unset reopens the loopback path that
    Render's proxy makes public."""
    return os.getenv("S3NTINEL_API_TOKEN") is not None


def _provided_api_token(headers) -> str:
    raw = headers.get("X-API-Token") or ""
    if raw and str(raw).strip():
        return str(raw).strip()
    auth = headers.get("Authorization") or ""
    if str(auth).lower().startswith("bearer "):
        return str(auth)[7:].strip()
    return ""


def _chart_payload(symbol: str, timeframe: str, limit: int) -> dict:
    key = (symbol, timeframe, limit)
    now = time.time()
    hit = _CHART_CACHE.get(key)
    if hit and now - hit[0] < 30:
        return hit[1]
    from s3ntinel.core.market_data import get_market_candles
    df = get_market_candles(symbol=symbol, timeframe=timeframe, limit=limit)
    candles = [
        {"t": int(r["timestamp"]), "o": float(r["open"]), "h": float(r["high"]),
         "l": float(r["low"]), "c": float(r["close"]), "v": float(r.get("volume") or 0.0)}
        for r in df.to_dict("records")
    ]
    payload = {"symbol": symbol, "timeframe": timeframe, "candles": candles,
               "source": "live exchange candles (Bitget→OKX→Binance fallback)"}
    _CHART_CACHE[key] = (now, payload)
    return payload


def _feed_check_payload() -> dict:
    now = time.time()
    if _FEED_CHECK_CACHE["result"] is not None and now - _FEED_CHECK_CACHE["at"] < 120:
        return _FEED_CHECK_CACHE["result"]
    import importlib.util
    # parents[1] is the engine dir (Render deploys it as src/); the probe
    # lives in engine/scripts/. parents[2] was wrong in both layouts and
    # made Feed Check fail on the hosted engine (Errno 2, 2026-12-30).
    probe_path = Path(__file__).resolve().parents[1] / "scripts" / "probe_feeds.py"
    spec = importlib.util.spec_from_file_location("_s3ntinel_probe_feeds", probe_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    probes = module.run_probes()
    result = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "ok_count": sum(1 for r in probes if r.get("ok")),
        "total": len(probes),
        "probes": probes,
    }
    _FEED_CHECK_CACHE.update({"at": now, "result": result})
    return result
STATE_FILE = settings.state_dir / "engine_state.json"

# Serializes short state-mutating critical sections (instruct execute,
# sniper execute, season start/end): ThreadingHTTPServer serves each
# request on its own thread, and check-then-write without a lock loses
# concurrent updates. Held only around local state/journal work (the
# sniper pre-flight scan is the one deliberate exception — see there);
# the meme worker takes the same lock around its slot re-check + save.
_STATE_MUTATION_LOCK = threading.Lock()
_MAX_BODY_BYTES = 65536


def _clamped_content_length(headers) -> int:
    """Content-Length clamped to [0, _MAX_BODY_BYTES]: an absurd or
    malformed header must not force a giant read."""
    try:
        n = int(headers.get("Content-Length", 0) or 0)
    except (TypeError, ValueError):
        return 0
    return max(0, min(n, _MAX_BODY_BYTES))


def _with_mode_fields(st: dict) -> dict:
    """Stamp the effective execution mode onto a state dict (docs §5/§6).

    The stored value is always the *effective* mode: env ceiling wins over
    state memory, and paper is the fallback. Mutating responses echo this
    via ``_mode_echo`` so clients can never guess the mode locally.
    """
    st["execution_mode"] = get_effective_mode()
    # M4: stamp the operating-mode authority too (sanitized by the module;
    # the stored file can never smuggle an invalid mode past this point).
    op = get_operating_payload()
    st["operating_mode"] = op["operating_mode"]
    st["operating_mode_label"] = op["operating_mode_label"]
    st["enabled_types"] = op["enabled_types"]
    st["supported_types"] = op["supported_types"]
    st["settings_source"] = op.get("settings_source", "local")
    return st


def _signal_expired(sig: dict) -> bool:
    """Enforce ``expires_in_seconds`` server-side (docs §8.5).

    Signals carry ``issued_at`` (epoch float, or ISO-8601 UTC string) from
    the daemon. Legacy signals without a timestamp cannot be aged, so they
    are treated as not expired rather than bricking the approve path.
    """
    if not isinstance(sig, dict):
        return False
    try:
        ttl = float(sig.get("expires_in_seconds"))
    except Exception:
        return False
    issued = sig.get("issued_at")
    issued_epoch: float | None = None
    if isinstance(issued, bool):
        issued_epoch = None  # bool is an int subclass — never a timestamp
    elif isinstance(issued, (int, float)):
        issued_epoch = float(issued)
    elif isinstance(issued, str) and issued:
        try:
            issued_epoch = datetime.fromisoformat(issued.replace("Z", "+00:00")).timestamp()
        except Exception:
            issued_epoch = None
    if issued_epoch is None:
        return False
    return (time.time() - issued_epoch) > ttl


def _mode_echo() -> dict:
    payload = get_mode_payload()
    op = get_operating_payload()
    return {
        "mode": payload["execution_mode"],
        "execution_mode": payload["execution_mode"],
        "simulated": payload["simulated"],
        "live_allowed": payload["live_allowed"],
        "live_block_reason": payload["live_block_reason"],
        "operating_mode": op["operating_mode"],
        "operating_mode_label": op["operating_mode_label"],
        "enabled_types": op["enabled_types"],
        "supported_types": op["supported_types"],
        "settings_source": op.get("settings_source", "local"),
    }


def _s2_advisory_enabled() -> bool:
    """S2 advisory display (§12): shadow Reviewer verdicts shown on
    Co-Pilot cards. Display only -- enforcement stays S3-gated and
    nothing reads this to allow/block/size. Default ON
    (owner-directed build-all, 2027-01-01); opt out with
    S3NTINEL_S2_ADVISORY=0."""
    return str(os.getenv("S3NTINEL_S2_ADVISORY", "1")).strip() != "0"


def _pending_signal_since(pending: dict) -> float:
    """Lower-bound epoch for the shadow join, parsed from the
    pending signal id (SIG-YYYYMMDD-HHMM, UTC) minus tolerance.
    Falls back to 24h ago when the id is unparseable."""
    m = re.match(r"SIG-(\d{8})-(\d{4})", str(pending.get("id") or ""))
    if m:
        try:
            dt = datetime.strptime(
                m.group(1) + m.group(2), "%Y%m%d%H%M").replace(
                tzinfo=timezone.utc)
            return dt.timestamp() - 300
        except Exception:
            pass
    return datetime.now(timezone.utc).timestamp() - 86400


def _shadow_review_for_pending(pending: dict) -> dict | None:
    """Latest validator-sound REVIEWER_SHADOW row for the pending
    symbol at/after the signal's creation (S2 advisory join)."""
    symbol = str(pending.get("symbol") or "")
    if not symbol:
        return None
    from s3ntinel.modes.sniper.gate import read_journal_entries
    entries, _corrupt = read_journal_entries(max_lines=2000)
    since = _pending_signal_since(pending)
    best: dict | None = None
    best_ts: float | None = None
    for e in entries:
        if not isinstance(e, dict) or e.get("event") != "REVIEWER_SHADOW":
            continue
        data = e.get("data") or {}
        if not isinstance(data, dict):
            continue
        if str(data.get("symbol") or "") != symbol:
            continue
        if data.get("validator_ok") is not True:
            continue
        if str(data.get("reviewer_decision") or "").upper() not in ("APPROVE", "VETO"):
            continue
        try:
            ts = datetime.fromisoformat(
                str(e.get("timestamp") or "").replace("Z", "+00:00")).timestamp()
        except Exception:
            continue
        if ts < since:
            continue
        if best_ts is None or ts >= best_ts:
            best, best_ts = data, ts
    if best is None:
        return None
    return {
        "decision": str(best.get("reviewer_decision") or "").upper(),
        "confidence": best.get("reviewer_confidence"),
        "rationale": str(best.get("reviewer_rationale") or "")[:200],
        "regime": best.get("regime"),
        "provider": best.get("provider"),
        "validator_ok": True,
        "advisory": True,
    }


def get_engine_state() -> dict:
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                return _with_mode_fields(loaded)
        except Exception:
            pass
    # Default initial state. No fabricated pending_signal (review #7): the
    # Copilot card stays empty until the daemon produces a real signal.
    return _with_mode_fields({
        "kill_switch": False,
        "wallet_balance": settings.initial_equity,
        "active_position": None,
        "active_positions": [],
        "pending_signal": None,
    })


def save_engine_state(st: dict) -> None:
    _with_mode_fields(st)
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    # Atomic write (tmp + rename): concurrent GET /api/status readers on
    # the threaded server never observe a half-written state file.
    tmp_path = STATE_FILE.with_name(STATE_FILE.name + ".tmp")
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(st, f, indent=2)
        tmp_path.replace(STATE_FILE)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        return
    # Durability (owner, 2027-01-02): mirror money/position fields to
    # Neon so deploys on ephemeral disk don't reset the wallet to
    # starting equity and orphan open positions. Throttled/hash-
    # deduped and fail-soft inside state_snapshot; every writer
    # (daemon, worker, API, telegram bot) funnels through here.
    try:
        from s3ntinel.execution.state_snapshot import push_state_snapshot
        push_state_snapshot(st)
    except Exception:
        pass


_CHAT_SYSTEM = (
    "You are S3ntinel's assistant inside its paper-trading dashboard. "
    "You are given a JSON snapshot of live engine state (the ONLY facts you may use). "
    "Rules: (1) Quote figures exactly as they appear in the snapshot; never invent prices, "
    "positions, or results. (2) If something is not in the snapshot, say it is unknown or "
    "not available right now. (3) You can never place, approve, or cancel trades, and you "
    "must say so if asked. (4) Trading here is paper rehearsal only; live trading is locked "
    "in this build. (5) Meme trades always require the user's approval in the Memes page. "
    "(6) open_positions are majors paper trades; open_meme_position, "
    "open_listing_paper_positions and open_futures_paper_positions are also "
    "open positions — if any of them is present, never say no positions are "
    "open; name each open position by its kind. "
    "(7) paper_portfolio is the spot paper money: cash_usd is available "
    "after open spot stakes, equity_usd is at-cost equity including "
    "realized meme PnL, deployed_usd is stakes currently in open spot "
    "trades — quote cash_usd as the money available, not a flat balance. "
    "Answer concisely in plain words. Reply with JSON only: {\"reply\": \"...\"}."
)


_MOONBAG_OPEN_STATUSES = ("ACTIVE", "FREE_MOONBAG")


def _open_meme_position(state=None):
    """Sliced OPEN moonbag (meme paper) position, or None.

    The execute/worker lanes store the single open meme position as
    `active_moonbag` in engine state; status/chat previously never
    surfaced it, so an ACTIVE meme trade read as "no open positions"
    in chat and on every dashboard surface that only reads the
    majors `active_positions` (owner report 2026-12-31, reproduced
    against _chat_context before the fix). Fail-soft: any corrupt
    shape reads as None."""
    try:
        st = state if isinstance(state, dict) else get_engine_state()
        mb = st.get("active_moonbag") if isinstance(st, dict) else None
        if not isinstance(mb, dict):
            return None
        if str(mb.get("status") or "").upper() not in _MOONBAG_OPEN_STATUSES:
            return None
        out = {k: mb.get(k) for k in (
            "symbol", "name", "token_address", "status",
            "entry_price_usd", "current_price_usd", "initial_amount_usd",
            "tokens_total", "tokens_remaining", "capital_recovered",
            "trailing_stop_usd", "entry_time", "recovered_usd",
            "entry_slippage_pct", "entry_fee_pct",
            "time_stop_shadow_fired", "time_stop_shadow_at")}
        # Legacy stored positions predate Phase 5: surface the same
        # defaults the dataclass migrates to, not None.
        if out["time_stop_shadow_fired"] is None:
            out["time_stop_shadow_fired"] = False
        if out["time_stop_shadow_at"] is None:
            out["time_stop_shadow_at"] = ""
        return out
    except Exception:
        return None


def _open_listing_paper_positions() -> list:
    """Sliced open listing-watch paper positions. Fail-soft []."""
    try:
        from s3ntinel.modes.listing.paper import PaperTracker
        out = []
        for p in PaperTracker().open_positions() or []:
            d = p.to_dict() if hasattr(p, "to_dict") else (
                p if isinstance(p, dict) else {})
            out.append({k: d.get(k) for k in (
                "candidate_id", "venue", "symbol", "mint",
                "effective_entry_price", "stake_usd", "entry_ts")})
            if len(out) >= 10:
                break
        return out
    except Exception:
        return []


def _open_futures_paper_positions() -> list:
    """Sliced OPEN futures paper positions (raw state; no venue calls
    on the status/chat path). Fail-soft []."""
    try:
        from s3ntinel.execution.futures import get_futures_state
        state = get_futures_state()
        rows = state.get("positions") if isinstance(state, dict) else []
        out = []
        for p in rows or []:
            if isinstance(p, dict) and p.get("status") == "OPEN":
                out.append({k: p.get(k) for k in (
                    "instrument", "side", "leverage", "margin_usd",
                    "entry_price", "status")})
                if len(out) >= 5:
                    break
        return out
    except Exception:
        return []


def _paper_num(value) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _paper_portfolio(state=None, meme_position=None) -> dict:
    """Derived spot paper funds (owner bugfix 2026-12-31).

    The stored ``wallet_balance`` only ever moved on MAJORS closes, so
    meme paper trades left the dashboard on a flat $100 forever: the
    stake was never reserved while a moonbag was open, and a closed
    meme's PnL never landed (owner: "the 100$ never deducts... the
    money is still the same"). This read model makes the spot paper
    book honest without rewriting the stored ledger:

    - equity_at_cost = stored wallet (initial + realized majors PnL,
      the daemon's ledger) + realized meme PnL from the journal
      (MOONBAG_EXITED rows, excluding season/shadow/futures evidence
      rows exactly like merge_journal_summary);
    - deployed = open majors sizes + the open moonbag's stake still
      at risk (initial_amount minus banked tranche proceeds,
      floored at 0);
    - cash = equity_at_cost - deployed.

    Listing/futures/shadow simulators keep their own ledgers by
    design (futures evidence is explicitly excluded from wallet
    stats) and are NOT deducted here. Fail-soft by parts: if the
    journal cannot be read, realized meme PnL is unknown (available
    False, equity falls back to the stored wallet) but open stakes
    still deduct from cash.
    """
    try:
        st = state if isinstance(state, dict) else get_engine_state()
    except Exception:
        st = {}
    if not isinstance(st, dict):
        st = {}
    stored = _paper_num(st.get("wallet_balance"))
    if stored is None:
        stored = float(settings.initial_equity)
    # Open majors deployment (active_positions; legacy single
    # active_position only when the list is empty, to avoid
    # double-counting the mirror field).
    majors_rows = st.get("active_positions")
    if not isinstance(majors_rows, list) or not majors_rows:
        legacy = st.get("active_position")
        majors_rows = [legacy] if isinstance(legacy, dict) else []
    deployed_majors = 0.0
    for row in majors_rows:
        if isinstance(row, dict):
            size = _paper_num(row.get("size_usd"))
            if size is not None and size > 0:
                deployed_majors += size
    # Open meme deployment: stake still at risk after banked tranches.
    # Banked proceeds above the stake are realized profit on the sold
    # slices — credited to equity below so cash = equity - deployed
    # holds exactly even when a gap straight past 2x banks > stake.
    meme = meme_position if isinstance(meme_position, dict) else _open_meme_position(st)
    deployed_meme = 0.0
    banked_excess = 0.0
    if isinstance(meme, dict):
        stake = _paper_num(meme.get("initial_amount_usd")) or 0.0
        banked = _paper_num(meme.get("recovered_usd")) or 0.0
        deployed_meme = max(stake - banked, 0.0)
        banked_excess = max(banked - stake, 0.0)
    # Realized meme PnL from the journal (the lane's own ledger).
    realized_meme = None
    available = False
    try:
        from s3ntinel.modes.sniper.gate import read_journal_entries
        entries, _corrupt = read_journal_entries(max_lines=100000)
        total = 0.0
        for e in entries or []:
            if not isinstance(e, dict):
                continue
            if e.get("season") or e.get("shadow_sleeve") or e.get("futures_paper"):
                continue
            if e.get("event") != "MOONBAG_EXITED":
                continue
            pnl = _paper_num((e.get("data") or {}).get("net_profit_usd"))
            if pnl is not None:
                total += pnl
        realized_meme = round(total, 2)
        available = True
    except Exception:
        realized_meme = None
    equity = stored + (realized_meme or 0.0) + banked_excess
    deployed = deployed_majors + deployed_meme
    return {
        "available": available,
        "basis": ("Spot paper (majors+meme): equity = stored wallet "
                  "(incl. realized majors) + realized meme PnL + banked "
                  "tranche proceeds above stake; cash = equity - open "
                  "majors sizes - open meme stake still at risk. "
                  "Listing/futures/shadow simulators are separate. "
                  "Unrealized marks are excluded."),
        "initial_equity_usd": round(float(settings.initial_equity), 2),
        "stored_wallet_usd": round(stored, 2),
        "realized_meme_pnl_usd": realized_meme,
        "equity_usd": round(equity, 2),
        "deployed_majors_usd": round(deployed_majors, 2),
        "deployed_meme_usd": round(deployed_meme, 2),
        "deployed_usd": round(deployed, 2),
        "cash_usd": round(equity - deployed, 2),
    }


def _chat_context() -> dict:
    """Allowlisted read-only engine snapshot for the chat endpoint.

    Only fields a user could already see in the dashboard are included;
    no secrets, no raw journal payloads beyond event+symbol+time.
    """
    st = get_engine_state()
    pend = st.get("pending_signal") or {}
    ctx: dict = {
        "execution_mode": st.get("execution_mode"),
        "operating_mode": st.get("operating_mode"),
        "wallet_balance_usd": st.get("wallet_balance"),
        "kill_switch_on": bool(st.get("kill_switch")),
        "open_positions": [
            {k: pos.get(k) for k in ("symbol", "side", "entry_price", "current_stop", "size_usd", "strategy")}
            for pos in (st.get("active_positions") or [])
        ],
        "pending_suggestion": (
            {k: pend.get(k) for k in (
                "symbol", "strategy", "price", "stop_loss", "stop_distance_pct",
                "size_usd", "risk_usd", "timeframe", "deepseek_decision",
                "deepseek_confidence", "contradiction_status")}
            | ({"deepseek_rationale": str(pend.get("deepseek_rationale") or "")[:300]}
               if pend.get("deepseek_rationale") else {})
        ) if pend else None,
    }
    # Non-majors open paper positions (owner bug 2026-12-31): the chat
    # snapshot previously carried majors positions only, so an ACTIVE
    # meme moonbag answered as "no open positions".
    ctx["open_meme_position"] = _open_meme_position(st)
    ctx["open_listing_paper_positions"] = _open_listing_paper_positions()
    ctx["open_futures_paper_positions"] = _open_futures_paper_positions()
    # Spot paper funds incl. realized meme PnL minus open stakes, so
    # chat answers "what's my balance" with cash that actually moved.
    ctx["paper_portfolio"] = _paper_portfolio(st, ctx["open_meme_position"])
    ctx["wallet_balance_usd"] = ctx["paper_portfolio"]["equity_usd"]
    try:
        prof = settings.get_risk_profile()
        ctx["risk_profile"] = {k: prof.get(k) for k in (
            "risk_per_trade_pct", "max_system_exposure_pct",
            "max_daily_loss_pct", "max_open_positions")}
    except Exception:
        ctx["risk_profile"] = None
    try:
        summ = ExecutionJournal().summary()
        ctx["journal_summary"] = {k: summ.get(k) for k in (
            "closed_trades", "win_rate_pct", "expectancy_usd", "total_pnl_usd")}
    except Exception:
        ctx["journal_summary"] = None
    try:
        from s3ntinel.modes.sniper.gate import get_meme_gate_report
        gate = get_meme_gate_report()
        ctx["meme_gate"] = {
            "phase": gate.get("phase"),
            "closed_trades": (gate.get("counters") or {}).get("closed_trades"),
            "expectancy_usd": (gate.get("expectancy") or {}).get("expectancy_usd"),
        }
    except Exception:
        ctx["meme_gate"] = None
    try:
        from s3ntinel.modes.listing.watcher import get_watch_status
        watch = get_watch_status()
        ctx["listing_watch"] = {
            "enabled": watch.get("enabled"),
            "phase": watch.get("phase"),
            "venues": watch.get("venues"),
            "candidate_counts": watch.get("candidate_counts"),
            # Deep-audit 2026-12-31: names/counts the health slice had
            # but chat lacked — the model could not name what was seen.
            "recent_candidates": [
                {"symbol": c.get("symbol"), "venue": c.get("venue"),
                 "title": str(c.get("title") or "")[:120],
                 "ts": c.get("ts"), "event": c.get("event")}
                for c in (watch.get("recent_candidates") or [])
                if isinstance(c, dict)
            ],
            "paper_positions": watch.get("paper_positions"),
        }
    except Exception:
        ctx["listing_watch"] = None
    # Deep-audit 2026-12-31 slices: "when was the last market check",
    # "my alerts", "is meme trading on", "season day", "anything new"
    # were unanswerable from the snapshot (keys simply absent).
    try:  # lazy: daemon imports this module at top level
        from s3ntinel.daemon import get_tick_status
        tick = get_tick_status()
        ctx["majors_tick"] = {k: tick.get(k) for k in (
            "last_success_at", "interval_seconds", "consecutive_errors",
            "last_error_type", "cycles_completed")}
    except Exception:
        ctx["majors_tick"] = None
    try:
        from s3ntinel.execution.price_alerts import PriceAlertStore
        alerts = PriceAlertStore(_ALERTS_PATH).list_alerts()
        ctx["price_alerts"] = {
            "active": [
                {k: a.get(k) for k in ("symbol", "condition", "threshold",
                                       "status", "created_at")}
                for a in alerts
                if isinstance(a, dict) and a.get("status") == "active"
            ][:10],
            "fired_count": sum(1 for a in alerts
                                if isinstance(a, dict)
                                and a.get("status") == "fired"),
        }
    except Exception:
        ctx["price_alerts"] = None
    try:
        from s3ntinel.execution.operating_mode import get_enabled_types
        ctx["enabled_types"] = get_enabled_types()
    except Exception:
        ctx["enabled_types"] = None
    try:
        from s3ntinel.execution.season import get_season_state
        season = get_season_state()
        ctx["season"] = {k: season.get(k) for k in
                         ("active", "day", "days_remaining")}
    except Exception:
        ctx["season"] = None
    ctx["notifications_unread"] = None
    try:
        from s3ntinel.modes.sniper.gate import read_journal_entries
        entries, _corrupt = read_journal_entries()
        ctx["recent_activity"] = [
            {"event": e.get("event"),
             # futures rows carry instrument, snipes carry token —
             # symbol-only silently blanked those in chat answers.
             "symbol": ((e.get("data") or {}).get("symbol")
                        or (e.get("data") or {}).get("instrument")
                        or (e.get("data") or {}).get("token")),
             "timestamp": e.get("timestamp")}
            for e in entries[-5:] if isinstance(e, dict)
        ]
        try:
            from s3ntinel.execution.notifications import (
                NotificationReadStore, build_notifications)
            _read = NotificationReadStore(_NOTIF_READS_PATH).load()
            ctx["notifications_unread"] = sum(
                1 for n in build_notifications(entries, _read,
                                               limit=100000)
                if not n.get("read"))
        except Exception:
            ctx["notifications_unread"] = None
    except Exception:
        ctx["recent_activity"] = []
    return ctx


class S3ntinelAPIHandler(BaseHTTPRequestHandler):
    def _set_headers(self, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        # Single-owner deployment defaults to "*"; set
        # S3NTINEL_CORS_ORIGIN=https://<dashboard-origin> to pin it.
        self.send_header("Access-Control-Allow-Origin",
                         (os.getenv("S3NTINEL_CORS_ORIGIN") or "").strip() or "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers",
                         "Content-Type, X-API-Token, Authorization")
        self.end_headers()

    def _client_is_loopback(self) -> bool:
        try:
            ip = str(self.client_address[0]).strip().lower()
        except Exception:
            return False
        if ip.startswith("::ffff:"):  # IPv6-mapped IPv4 loopback
            ip = ip[len("::ffff:"):]
        return ip in ("127.0.0.1", "::1") or ip.startswith("127.")

    def _is_authorized(self) -> bool:
        token = _configured_api_token()
        if token:
            # Configured token => required from everyone, loopback
            # included (see the F1 note above: behind Render's proxy
            # all clients look loopback). Bytes compare:
            # compare_digest on str raises TypeError for non-ASCII --
            # an attacker-controlled header must never crash the
            # auth check itself.
            provided = _provided_api_token(self.headers)
            return hmac.compare_digest(provided.encode("utf-8", "replace"),
                                       token.encode("utf-8"))
        if _api_token_env_present():
            # Set but blank/whitespace: misconfiguration -- fail
            # closed rather than falling through to the loopback
            # path (public behind Render's proxy). For local dev,
            # unset the variable entirely.
            return False
        # No token configured (local dev): loopback only.
        return self._client_is_loopback()

    def _require_authorized(self) -> bool:
        """F1 gate: returns True to proceed; writes 401 otherwise."""
        if self._is_authorized():
            return True
        reason = "token unset/blank on engine" if not _configured_api_token() \
            else "missing/invalid token"
        try:
            where = self.client_address[0]
        except Exception:
            where = "?"
        print(f"[api] unauthorized {self.command} {self.path} from {where} ({reason})",
              file=sys.stderr)
        self._set_headers(401)
        self.wfile.write(json.dumps({
            "status": "error",
            "error": "unauthorized",
            "message": "Missing or invalid API token. Set S3NTINEL_API_TOKEN "
                       "on the engine and VITE_S3NTINEL_API_TOKEN on the dashboard.",
        }).encode("utf-8"))
        return False

    def do_OPTIONS(self):
        # Preflight carries no data or action; stays open. Actual
        # /api/* requests are gated in do_GET/do_POST/do_DELETE.
        self._set_headers(204)

    def do_GET(self):
        if self.path.startswith("/api/") and not self._require_authorized():
            return
        if self.path == "/api/telemetry":
            try:
                evidence = collect_all_evidence()
                sig = compute_signals(evidence)
                regime = classify_regime(sig)
                contradictions = find_contradictions(evidence, sig)
                state = get_engine_state()

                payload = {
                    "status": "online",
                    **_mode_echo(),
                    "signals": sig,
                    "regime": regime,
                    "contradictions": contradictions,
                    "state": state,
                    "evidence": [e.to_dict() for e in evidence],
                }
                self._set_headers(200)
                self.wfile.write(json.dumps(payload).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/status":
            state = get_engine_state()
            payload = {**state, **_mode_echo()}
            try:  # lazy: daemon imports this module at top level
                from s3ntinel.daemon import get_tick_status
                payload["majors_tick"] = get_tick_status()
            except Exception:
                payload["majors_tick"] = {"available": False}
            # S2 advisory (§12): attach the shadow Reviewer's verdict
            # to the pending signal for display. Advisory only --
            # never persisted into state, never read by any gate.
            if isinstance(payload.get("pending_signal"), dict) \
                    and _s2_advisory_enabled():
                try:
                    _shadow = _shadow_review_for_pending(
                        payload["pending_signal"])
                except Exception:
                    _shadow = None
                if _shadow:
                    payload["pending_signal"] = {
                        **payload["pending_signal"],
                        "shadow_review": _shadow,
                    }
            try:
                # Live listing-watch block (the dashboard's Listing
                # page + Copilot briefing read it from THIS payload).
                # Previously nothing reliably wrote a listing_watch
                # key into the persisted state file, so the UI read
                # an empty block forever while the dedicated
                # /api/listing-watch/status endpoint worked fine.
                from s3ntinel.modes.listing.watcher import get_watch_status
                payload["listing_watch"] = get_watch_status()
            except Exception:
                payload["listing_watch"] = {"available": False}
            # Open paper positions beyond the majors wallet (owner bug
            # 2026-12-31: an ACTIVE meme moonbag was invisible to chat
            # and every dashboard surface reading active_positions).
            # Helpers fail soft individually (None / []).
            payload["meme_position"] = _open_meme_position(state)
            payload["listing_paper_positions"] = _open_listing_paper_positions()
            payload["futures_paper_positions"] = _open_futures_paper_positions()
            # Derived spot paper funds (owner bugfix): wallet_balance
            # becomes at-cost equity incl. realized meme PnL, and
            # paper_portfolio carries the cash that deducts open
            # stakes. The stored state file is never rewritten here.
            payload["paper_portfolio"] = _paper_portfolio(
                state, payload.get("meme_position"))
            payload["wallet_balance"] = payload["paper_portfolio"]["equity_usd"]
            self._set_headers(200)
            self.wfile.write(json.dumps(payload).encode("utf-8"))

        elif self.path == "/api/watchlist":
            try:
                from s3ntinel.core.scanner import WatchlistScanner
                scanner = WatchlistScanner()
                snaps = scanner.scan()
                self._set_headers(200)
                self.wfile.write(json.dumps({"watchlist": [s.to_dict() for s in snaps]}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/sniper/hunt":
            try:
                from s3ntinel.modes.sniper.hunter import hunt_safe_memecoins
                # Full passing pool (hunter audits <=8), momentum-
                # ordered; SAFE filter below then keeps dashboard
                # top 5 undiluted by cautious rows.
                safe = hunt_safe_memecoins(max_results=8)
                # Owner: show only proper (SAFE) coins in the hunt —
                # CAUTION/RISKY/CRITICAL_RUG filtered out here so the
                # dashboard top 5 is never diluted. (Telegram radar
                # uses the hunter module directly, unaffected.)
                safe = [t for t in safe
                        if str(getattr(t, "risk_level", "")).upper() == "SAFE"]
                self._set_headers(200)
                self.wfile.write(json.dumps({"hunted_tokens": [t.to_dict() for t in safe]}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/sniper/trending":
            # Trending view (owner: two hunts): DexScreener source
            # order, audited + risk-labelled, honeypots excluded by
            # the hunter. Deliberately NO SAFE filter and NO momentum
            # sort here — that is /api/sniper/hunt's job (profit hunt).
            try:
                from s3ntinel.modes.sniper.hunter import hunt_trending_tokens
                trending = hunt_trending_tokens()
                self._set_headers(200)
                self.wfile.write(json.dumps({"trending_tokens": [t.to_dict() for t in trending]}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning":
            try:
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                st = learner.load_insights_state()
                st["prompt_addon"] = learner.get_learned_prompt_addon()
                self._set_headers(200)
                self.wfile.write(json.dumps(st).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/reflection/report":
            # Phase A2: deterministic reflection report derived from the
            # journal only. Fail-soft like other optional panels: the
            # dashboard degrades to an honest unavailable note, never
            # invented numbers.
            try:
                from s3ntinel.execution.reflection import build_report
                from s3ntinel.modes.sniper.gate import read_journal_entries
                entries, _corrupt = read_journal_entries()
                report = build_report(entries)
                # S4 Reflector narration (§12 step 5): labelled LLM
                # commentary over the deterministic facts above.
                # Numbers are pinned + validated inside; any failure
                # degrades to narration.available=False and never
                # touches the deterministic report. Successful
                # narrations are cached by facts hash, so repeat
                # loads cost no LLM calls.
                try:
                    from s3ntinel.brain.reflector import narrate_reflection
                    report["narration"] = narrate_reflection(report)
                except Exception:
                    report["narration"] = {
                        "available": False, "reason": "internal_error",
                        "narration": None, "takeaways": [],
                    }
                self._set_headers(200)
                self.wfile.write(json.dumps(report).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__,
                     "error": str(e)}).encode("utf-8"))

        elif self.path == "/api/season/status":
            # Training Season (B2): engine-owned season state + sleeve
            # digest computed on read. Fail-soft like /api/reflection:
            # available=False + error_type, never invented numbers.
            try:
                from s3ntinel.execution.season import (get_season_state,
                                                       season_digest)
                from s3ntinel.modes.sniper.gate import read_journal_entries
                _season = get_season_state()
                _entries, _corrupt = read_journal_entries()
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "season": _season,
                    "digest": season_digest(_entries, _season),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/research/status":
            # Research Plane (C3): hypothesis ledger + Explorer
            # shadow-sleeve stats computed on read from the journal.
            # Fail-soft like /api/season/status.
            try:
                from s3ntinel.execution.research import research_status
                from s3ntinel.modes.sniper.gate import read_journal_entries
                _entries, _corrupt = read_journal_entries()
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "research": research_status(_entries),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/agentic/inventory":
            # Agentic S0 inventory: fused-brain map + role contracts
            # (behaviour-neutral, read-only). Fail-soft envelope.
            try:
                from s3ntinel.brain.inventory import build_inventory
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "inventory": build_inventory(),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/agentic/calibration":
            # Fused-brain calibration scorecard (§12 #6): stated
            # confidence vs realised outcomes over BRAIN_REVIEW rows.
            # Fail-soft envelope like the inventory.
            try:
                from s3ntinel.brain.calibration import build_calibration
                from s3ntinel.modes.sniper.gate import read_journal_entries
                _entries, _corrupt = read_journal_entries()
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "calibration": build_calibration(_entries),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/agentic/strategist/proposals":
            # Strategist proposals for owner adopt/reject (§12 #4).
            # Fail-soft envelope like the other agentic reads.
            try:
                from s3ntinel.brain.strategist import list_proposals
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "proposals": list_proposals(),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif urlparse(self.path).path == "/api/agentic/cases":
            # Cited case memory (§12 #2): similar past setups and
            # their outcomes, queryable by symbol/side/exit/outcome.
            # Fail-soft envelope like the other agentic reads.
            try:
                from s3ntinel.execution.case_memory import find_similar_cases
                from s3ntinel.modes.sniper.gate import read_journal_entries
                _qs = parse_qs(urlparse(self.path).query)
                def _one(key):
                    vals = _qs.get(key) or []
                    return vals[0] if vals else None
                try:
                    _limit = int(_one("limit") or 5)
                except (TypeError, ValueError):
                    _limit = 5
                _entries, _corrupt = read_journal_entries()
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "cases": find_similar_cases(
                        _entries, symbol=_one("symbol"), side=_one("side"),
                        exit_reason=_one("exit_reason"),
                        outcome=_one("outcome"),
                        limit=max(0, min(20, _limit))),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/agentic/digest":
            # Latest Reporter daily digest (journaled DAILY_DIGEST
            # row; §12). Fail-soft envelope like other agentic reads.
            try:
                from s3ntinel.brain.digest import latest_digest
                from s3ntinel.modes.sniper.gate import read_journal_entries
                _entries, _corrupt = read_journal_entries()
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "digest": latest_digest(_entries),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/agentic/tasks":
            # Sidecar agent task queue (§12 #7): durable job records
            # (the audit trail). Fail-soft envelope like other reads.
            try:
                from s3ntinel.brain.tasks import list_jobs
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "tasks": list_jobs(),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/agentic/eval":
            # Eval harness scorecard (S5, §12 #9): per-role evidence
            # gates + replay-set summary. Advisory reporting only --
            # promotable never auto-promotes. Fail-soft envelope.
            try:
                from s3ntinel.brain.evalharness import build_eval_scorecard
                from s3ntinel.modes.sniper.gate import read_journal_entries
                _entries, _corrupt = read_journal_entries()
                try:
                    from s3ntinel.brain.strategist import list_proposals
                    _proposals = list_proposals()
                except Exception:
                    _proposals = None
                try:
                    from s3ntinel.brain.tasks import list_jobs
                    _tasks = list_jobs()
                except Exception:
                    _tasks = None
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "eval": build_eval_scorecard(_entries, _proposals, _tasks),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/evidence-review":
            # Evidence review: shadow/paper accumulations vs their
            # promotion gates (read-only; recommendations for the
            # owner, never auto-enforcement). Fail-soft envelope.
            try:
                from s3ntinel.execution.evidence_review import build_evidence_review
                from s3ntinel.execution.research import get_research_state
                from s3ntinel.modes.sniper.gate import (
                    build_meme_gate_report, read_journal_entries)
                _entries, _corrupt = read_journal_entries(max_lines=100000)
                _gate = build_meme_gate_report(_entries)
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "review": build_evidence_review(
                        _entries, research_state=get_research_state(),
                        gate_report=_gate),
                    "corrupt_rows": _corrupt,
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/smartmoney/status":
            # Smart-money tracker (Phase 4): owner wallet watchlist +
            # last persisted scores. `available` = the Helius feed is
            # configured; without a key the tracker is inert but the
            # watchlist still lists (fail-soft, never invented scores).
            try:
                from s3ntinel.modes.sniper.devwatch import helius_enabled
                from s3ntinel.modes.sniper.smartmoney import list_wallets
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "helius_enabled": bool(helius_enabled()),
                    "wallets": list_wallets(),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "wallets": [],
                     "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/futures/status":
            # Futures paper (D1): venue snapshots (OKX primary,
            # Bitget failover) + open-position views + funding-
            # costed evidence, computed on read. Fail-soft like
            # /api/season/status — venue outages degrade fields to
            # None with error labels, never invented numbers.
            try:
                from s3ntinel.execution import futures as _futures
                from s3ntinel.execution.venues import get_snapshot as _venue_snapshot
                from s3ntinel.modes.sniper.gate import read_journal_entries
                _snaps = {inst: _venue_snapshot(inst) for inst in ("BTC", "ETH")}
                _fstate = _futures.get_futures_state()
                # Decision-grade read window (worker precedent): the
                # default 20k rolling window would silently truncate
                # futures evidence totals as the journal grows.
                _entries, _corrupt = read_journal_entries(max_lines=100000)
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "venues": _snaps,
                    "futures": _futures.futures_view(_fstate, _snaps),
                    "evidence": _futures.futures_evidence(_entries),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/risk/config":
            try:
                self._set_headers(200)
                self.wfile.write(json.dumps(settings.get_risk_profile()).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/whales":
            try:
                from s3ntinel.core.whale_radar import WhaleNetflowRadar
                spot = None
                try:
                    from s3ntinel.core.market_data import get_market_candles
                    _df = get_market_candles(symbol="BTCUSDT", timeframe="1h", limit=2)
                    spot = float(_df["close"].iloc[-1])
                except Exception:
                    spot = None  # unknown price beats a fabricated one
                alerts = WhaleNetflowRadar().scan_whale_activity(spot_price=spot)
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "whale_alerts": [a.to_dict() for a in alerts],
                    "available": True,
                    "spot_price_usd": spot,
                }).encode("utf-8"))
            except Exception as e:
                # Fail-soft structured unavailability (UI panel renders an
                # honest error state) — never a bare 500 body the client
                # may never receive.
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "whale_alerts": [], "available": False,
                    "error_type": type(e).__name__,
                }).encode("utf-8"))

        elif self.path == "/api/journal":
            journal_path = settings.output_dir / "journal.jsonl"
            logs = []
            if journal_path.exists():
                try:
                    with open(journal_path, "r", encoding="utf-8") as f:
                        for line in f:
                            if line.strip():
                                logs.append(json.loads(line))
                except Exception:
                    pass
            # UI-1: journal history + expectancy summary + cumulative-PnL
            # equity curve in one payload (majors + meme exits credited
            # separately — see merge_journal_summary). No fake curve:
            # empty until real closes exist.
            try:
                from s3ntinel.execution.journal import ExecutionJournal, merge_journal_summary
                summary = merge_journal_summary(
                    ExecutionJournal().summary(), logs)
            except Exception:
                summary = {}
            self._set_headers(200)
            self.wfile.write(json.dumps(
                {"logs": logs[-200:], "summary": summary}).encode("utf-8"))

        elif self.path == "/api/trade-history":
            # Unified closed-trade history across all lanes (owner UX:
            # "history of all trades taken by the bot in all modes").
            # Full-journal window (futures-evidence precedent) — the
            # stream above is only the recent tail. Fail-soft like
            # /api/futures/status: available:false, never invented rows.
            try:
                from s3ntinel.execution.journal import build_trade_history
                from s3ntinel.modes.sniper.gate import read_journal_entries
                entries, _corrupt = read_journal_entries(max_lines=100000)
                hist = build_trade_history(entries)
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "available": True,
                    "trades": list(reversed(hist["trades"]))[:500],
                    "aggregates": hist["aggregates"],
                    "total_trades": hist["total_trades"],
                    "total_net_pnl_usd": hist["total_net_pnl_usd"],
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    {"available": False, "trades": [], "aggregates": {},
                     "total_trades": 0, "total_net_pnl_usd": 0.0,
                     "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/listing-watch/report":
            try:
                from s3ntinel.modes.listing.report import load_listing_report
                payload = load_listing_report()
                self._set_headers(200)
                self.wfile.write(json.dumps(payload).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/listing-watch/status":
            try:
                from s3ntinel.modes.listing.watcher import get_watch_status
                payload = get_watch_status()
                self._set_headers(200)
                self.wfile.write(json.dumps(payload).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/meme/gate":
            # M5 gate tracker: shakedown + paper-evidence report computed
            # live from this process's journal. Instrumentation only —
            # the report always states the micro-live pilot is blocked.
            try:
                from s3ntinel.modes.sniper.gate import get_meme_gate_report
                self._set_headers(200)
                self.wfile.write(json.dumps(get_meme_gate_report()).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/journal/summary":
            try:
                from s3ntinel.execution.journal import ExecutionJournal
                self._set_headers(200)
                self.wfile.write(json.dumps(ExecutionJournal().summary()).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        # F1: dead /api/report endpoint deleted (nothing called it;
        # it served a stale report.md). Requests now fall to the 404.

        elif self.path.startswith("/api/chart"):
            qs = parse_qs(urlparse(self.path).query)
            symbol = (qs.get("symbol") or ["ETHUSDT"])[0].upper()
            timeframe = (qs.get("timeframe") or ["1h"])[0]
            try:
                limit = int((qs.get("limit") or ["80"])[0])
            except ValueError:
                limit = 80
            limit = max(10, min(200, limit))
            if symbol not in _CHART_SYMBOLS or timeframe not in _CHART_TIMEFRAMES:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": "unsupported symbol/timeframe",
                                              "symbols": sorted(_CHART_SYMBOLS),
                                              "timeframes": sorted(_CHART_TIMEFRAMES)}).encode("utf-8"))
            else:
                try:
                    payload = _chart_payload(symbol, timeframe, limit)
                    self._set_headers(200)
                    self.wfile.write(json.dumps(payload).encode("utf-8"))
                except Exception as e:
                    self._set_headers(502)
                    self.wfile.write(json.dumps({"error": str(e), "unavailable": True,
                                                  "error_type": type(e).__name__}).encode("utf-8"))

        elif self.path == "/api/tokens/tracked":
            try:
                from s3ntinel.modes.sniper.tracking import MemeTokenRegistry
                registry = MemeTokenRegistry()
                tokens = []
                for rec in registry.list_by_state("starred"):
                    d = rec.to_dict()
                    d["multiple"] = rec.multiple()
                    tokens.append(d)
                self._set_headers(200)
                self.wfile.write(json.dumps({"tokens": tokens}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/system/health":
            try:
                from s3ntinel.daemon import get_tick_status
                tick = get_tick_status()
            except Exception:
                tick = {"available": False}
            try:
                from s3ntinel.modes.listing.watcher import get_watch_status
                listing = get_watch_status()
                listing = {k: listing.get(k) for k in
                           ("enabled", "venues", "phase", "poll_interval_seconds",
                            "paper_positions", "candidate_counts",
                            "recent_candidates", "venue_runtime")}
            except Exception:
                listing = {"available": False}
            payload = {"majors_tick": tick, "listing_watch": listing,
                       "env_presence": _env_presence(), **_mode_echo()}
            self._set_headers(200)
            self.wfile.write(json.dumps(payload).encode("utf-8"))

        elif self.path == "/api/system/feed-check":
            try:
                payload = _feed_check_payload()
                self._set_headers(200)
                self.wfile.write(json.dumps(payload).encode("utf-8"))
            except Exception as e:
                self._set_headers(502)
                self.wfile.write(json.dumps({"error": str(e), "unavailable": True}).encode("utf-8"))

        elif self.path.startswith("/api/notifications"):
            try:
                from s3ntinel.execution.notifications import (
                    NotificationReadStore, build_notifications)
                from s3ntinel.modes.sniper.gate import read_journal_entries
                qs = parse_qs(urlparse(self.path).query)
                try:
                    limit = int((qs.get("limit") or ["30"])[0])
                except ValueError:
                    limit = 30
                limit = max(1, min(100, limit))
                entries, _corrupt = read_journal_entries()
                read_ids = NotificationReadStore(_NOTIF_READS_PATH).load()
                items_all = build_notifications(entries, read_ids, limit=100000)
                unread = sum(1 for n in items_all if not n["read"])
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "notifications": items_all[:limit],
                    "unread_count": unread,
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/alerts":
            try:
                from s3ntinel.execution.price_alerts import PriceAlertStore
                alerts = PriceAlertStore(_ALERTS_PATH).list_alerts()
                self._set_headers(200)
                self.wfile.write(json.dumps({"alerts": alerts}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/watch-prefs":
            try:
                from s3ntinel.execution.watch_prefs import get_watch_prefs
                self._set_headers(200)
                self.wfile.write(json.dumps(
                    get_watch_prefs(_WATCH_PREFS_PATH)).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))

    def do_DELETE(self):
        if self.path.startswith("/api/") and not self._require_authorized():
            return
        if self.path.startswith("/api/alerts"):
            try:
                from s3ntinel.execution.price_alerts import PriceAlertStore
                qs = parse_qs(urlparse(self.path).query)
                alert_id = (qs.get("id") or [""])[0]
                if not alert_id:
                    self._set_headers(400)
                    self.wfile.write(json.dumps({
                        "error": "missing_id",
                        "message": "Pass ?id=<alert_id>."}).encode("utf-8"))
                    return
                deleted = PriceAlertStore(_ALERTS_PATH).delete(alert_id)
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "status": "success", "deleted": deleted}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))

    def do_POST(self):
        if self.path.startswith("/api/") and not self._require_authorized():
            return
        st = get_engine_state()

        if self.path == "/api/copilot/approve":
            # Mode gate (docs §6): fills are simulated unless a real adapter
            # backs live mode. live_adapter_available() is False until
            # Phase 3, so the effective mode here is always paper today.
            if get_effective_mode() == "live" and not live_adapter_available():
                self._set_headers(403)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "error": "live_mode_unavailable",
                    "message": "no exchange adapter configured",
                    **_mode_echo(),
                }).encode("utf-8"))
                return
            # Optional JSON body {"trade_type": "spot"}: in Co-Pilot the
            # user picks the type per trade idea; the engine validates it
            # below against enablement, support, and the signal's own type.
            approve_body = {}
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length > 0:
                    approve_body = json.loads(self.rfile.read(length).decode("utf-8")) or {}
            except Exception:
                approve_body = {}
            if not isinstance(approve_body, dict):
                approve_body = {}
            sig = st.get("pending_signal")
            if sig and not isinstance(sig, dict):
                # Corrupt state shape: refuse cleanly instead of crashing
                # the handler on sig.get(...).
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "message": "Pending signal is malformed; dismiss it and wait for a fresh signal.",
                    **_mode_echo(),
                }).encode("utf-8"))
            elif sig and _signal_expired(sig):
                st["pending_signal"] = None
                save_engine_state(st)
                journal.log("SIGNAL_EXPIRED", {"signal_id": sig.get("id"), "source": "COPILOT_CO_SIGNATURE"})
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "message": "Signal expired before approval. A fresh signal is required.",
                    "state": st,
                    **_mode_echo(),
                }).encode("utf-8"))
            elif sig:
                signal_type = str(sig.get("trade_type") or "spot").strip().lower()
                requested_type = str(approve_body.get("trade_type") or signal_type).strip().lower()
                type_error = None
                if signal_type not in VALID_TYPES:
                    type_error = (400, "invalid_type", f"Pending signal has unknown trade_type {signal_type!r}; dismiss it and wait for a fresh signal.")
                elif requested_type not in VALID_TYPES:
                    type_error = (400, "invalid_type", f"Unknown trade_type {requested_type!r}; valid types are {list(VALID_TYPES)}.")
                elif not SUPPORTED_TYPES.get(requested_type):
                    type_error = (403, "type_not_supported", f"{requested_type} execution is not implemented yet.")
                elif not get_enabled_types().get(requested_type):
                    type_error = (403, "type_disabled", f"{requested_type} trading is disabled in engine settings.")
                elif requested_type != signal_type:
                    type_error = (400, "type_mismatch", f"Pending signal is a {signal_type} setup; it cannot be approved as {requested_type}.")
                if type_error:
                    code, err, msg = type_error
                    self._set_headers(code)
                    self.wfile.write(json.dumps({
                        "status": "error",
                        "error": err,
                        "message": msg,
                        **_mode_echo(),
                    }).encode("utf-8"))
                    return
                st["active_position"] = {
                    "symbol": sig.get("symbol", settings.symbol),
                    "strategy": sig.get("strategy", "MomentumBreakout"),
                    "entry_price": sig.get("price"),
                    "current_stop": sig.get("stop_loss"),
                    "size_usd": sig.get("size_usd"),
                    "risk_usd": sig.get("risk_usd"),
                    "side": "LONG",
                    "breakeven_active": False,
                    "execution_mode": get_effective_mode(),
                    "trade_type": requested_type,
                    "operating_mode": get_operating_mode(),
                    "approval_source": "COPILOT_CO_SIGNATURE",
                }
                st["pending_signal"] = None
                save_engine_state(st)

                journal.log("POSITION_OPENED", {
                    "strategy": sig.get("strategy"),
                    "side": "LONG",
                    "entry_price": sig.get("price"),
                    "stop_price": sig.get("stop_loss"),
                    "size_usd": sig.get("size_usd"),
                    "risk_usd": sig.get("risk_usd"),
                    "source": "COPILOT_CO_SIGNATURE",
                    "trade_type": requested_type,
                    "user_selected_type": "trade_type" in approve_body,
                    "operating_mode": get_operating_mode(),
                })
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "status": "success",
                    "message": "Simulated position opened with 1% risk law (paper mode).",
                    "trade_type": requested_type,
                    "state": st,
                    **_mode_echo(),
                }).encode("utf-8"))
            else:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "message": "No pending signal to approve.",
                    **_mode_echo(),
                }).encode("utf-8"))

        elif self.path == "/api/copilot/dismiss":
            st["pending_signal"] = None
            save_engine_state(st)
            journal.log("SIGNAL_DISMISSED", {"reason": "Trader dismissed setup via Copilot Mode"})
            self._set_headers(200)
            self.wfile.write(json.dumps({"status": "success", "message": "Signal dismissed.", "state": st, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/panic-exit":
            # UI-4: close ALL open positions at market, mirroring the
            # daemon's exit math (slippage-adjusted close, round-trip
            # fee, wallet += net PnL), then engage the kill switch.
            # A position whose price cannot be fetched SURVIVES and is
            # reported in `failed` — never silently dropped. (The old
            # handler only nulled the legacy single active_position.)
            from s3ntinel.core.market_data import get_market_candles
            positions = list(st.get("active_positions") or [])
            legacy = st.get("active_position")
            if legacy and not any(p.get("symbol") == legacy.get("symbol") for p in positions):
                positions.append(legacy)
            slip = settings.slippage_pct / 100.0
            fee_rate = settings.fee_pct / 100.0
            closed, failed, surviving = [], [], []
            for pos in positions:
                sym = pos.get("symbol", settings.symbol)
                try:
                    _df = get_market_candles(symbol=sym, timeframe=settings.timeframe, limit=2)
                    close_p = float(_df.iloc[-1]["close"])
                except Exception:
                    failed.append(sym)
                    surviving.append(pos)
                    continue
                side = 1 if pos.get("side") == "LONG" else -1
                entry_price = float(pos["entry_price"])
                exit_p = close_p * (1.0 - slip) if side > 0 else close_p * (1.0 + slip)
                qty = float(pos["size_usd"])
                gross_pnl = ((exit_p - entry_price) / entry_price * qty) if side > 0 else ((entry_price - exit_p) / entry_price * qty)
                net_pnl = gross_pnl - (qty * fee_rate * 2.0)
                pnl_r = net_pnl / float(pos.get("risk_usd", 1.0))
                st["wallet_balance"] = round(st.get("wallet_balance", 100.0) + net_pnl, 2)
                journal.log("POSITION_CLOSED", {
                    "symbol": sym, "side": pos.get("side"),
                    "entry_price": entry_price, "exit_price": round(exit_p, 2),
                    "pnl_usd": round(net_pnl, 2), "pnl_r": round(pnl_r, 2),
                    "exit_reason": "panic_exit",
                })
                closed.append({"symbol": sym, "side": pos.get("side"),
                               "exit_price": round(exit_p, 2), "pnl_usd": round(net_pnl, 2)})
            st["active_positions"] = surviving
            st["active_position"] = surviving[0] if surviving else None
            st["pending_signal"] = None
            st["kill_switch"] = True
            save_engine_state(st)
            journal.log("EMERGENCY_KILL_SWITCH", {
                "action": "PANIC_EXIT", "closed_count": len(closed), "failed": failed})
            if failed:
                message = (f"Panic exit: closed {len(closed)} position(s); "
                           f"{len(failed)} could not be priced and remain open ({', '.join(failed)}).")
            else:
                message = (f"Panic exit complete: {len(closed)} position(s) closed "
                           f"at market. Capital parked in 100% USDT.")
            self._set_headers(200)
            self.wfile.write(json.dumps({
                "status": "success", "message": message,
                "closed": closed, "failed": failed, "kill_switch": True,
                "state": get_engine_state(), **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/rearm":
            st["kill_switch"] = False
            save_engine_state(st)
            journal.log("ENGINE_REARMED", {"action": "RISK_GATE_RESTORED"})
            self._set_headers(200)
            self.wfile.write(json.dumps({"status": "success", "message": "S3ntinel re-armed in active monitoring mode.", "state": st, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/execution-mode":
            # The only endpoint allowed to *request* a mode transition
            # (docs §7.2). The UI never decides mode locally: it posts a
            # request, then displays whatever the engine answers.
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "error": "invalid_mode",
                    "reason": "request body must be JSON like {\"target\": \"paper\"}",
                    **_mode_echo(),
                }).encode("utf-8"))
                return
            result = request_mode(body.get("target"))
            if result.get("ok"):
                self._set_headers(200)
                payload = {**result, "state": get_engine_state()}
            elif result.get("error") == "invalid_mode":
                self._set_headers(400)
                payload = result
            elif result.get("error") == "state_write_failed":
                self._set_headers(500)
                payload = result
            else:  # live_mode_forbidden / live_mode_unavailable
                self._set_headers(403)
                payload = result
            self.wfile.write(json.dumps(payload).encode("utf-8"))

        elif self.path == "/api/operating-mode":
            # Request an autonomy / type-enablement change (M4). The
            # engine validates + persists + audits; the UI displays
            # whatever the engine answers, never its own guess.
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                if not isinstance(body, dict):
                    raise ValueError("body must be a JSON object")
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "error": "invalid_operating_mode",
                    "reason": "request body must be JSON like {\"mode\": \"autonomous\", \"enabled_types\": {\"spot\": true}}",
                    **_mode_echo(),
                }).encode("utf-8"))
                return
            result = request_operating_mode(
                mode=body.get("mode", body.get("target")),
                enabled_types=body.get("enabled_types") if "enabled_types" in body else None,
            )
            if result.get("ok"):
                if result.get("mode_changed"):
                    journal.log("OPERATING_MODE_CHANGED", {
                        "previous": result["previous_operating_mode"],
                        "current": result["operating_mode"],
                    })
                if result.get("types_changed"):
                    journal.log("TYPE_SETTINGS_CHANGED", {
                        "previous": result["previous_enabled_types"],
                        "current": result["enabled_types"],
                    })
                self._set_headers(200)
                payload = {**result, "state": get_engine_state()}
            elif result.get("error") == "state_write_failed":
                self._set_headers(500)
                payload = result
            else:
                self._set_headers(400)
                payload = result
            self.wfile.write(json.dumps(payload).encode("utf-8"))

        elif self.path == "/api/sniper/scan":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                address = body.get("address", "").strip()
                if not address:
                    self._set_headers(400)
                    self.wfile.write(json.dumps({"error": "Missing token address"}).encode("utf-8"))
                    return
                from s3ntinel.modes.sniper.scanner import scan_onchain_token
                report = scan_onchain_token(address)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "report": report.to_dict()}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/sniper/approve":
            # Step 1 of the two-step meme approval flow (M4 owner law):
            # the user explicitly approves a specific (address, amount)
            # after the engine's audit/risk preparation passes; the
            # engine mints a single-use token. Step 2 (/api/sniper/execute
            # with approval_token) consumes it. The token goes to the
            # caller only — it is never journalled.
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                address = str(body.get("address", "")).strip()
                amount_usd = float(body.get("amount_usd", 10.0))
                if not address:
                    self._set_headers(400)
                    self.wfile.write(json.dumps({"error": "Missing token address"}).encode("utf-8"))
                    return
                if not get_enabled_types().get("meme"):
                    self._set_headers(403)
                    self.wfile.write(json.dumps({
                        "status": "error",
                        "error": "type_disabled",
                        "message": "Meme trading is disabled in engine settings.",
                        **_mode_echo(),
                    }).encode("utf-8"))
                    return
                from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor
                ex = MoonbagSniperExecutor(max_micro_risk_usd=10.0)
                prep = ex.prepare_snipe(address, amount_usd)
                if not prep.get("approved"):
                    self._set_headers(400)
                    self.wfile.write(json.dumps({"status": "error", "message": prep.get("reason"), "report": prep.get("report"), **_mode_echo()}).encode("utf-8"))
                    return
                # The executor caps fills at the $10 micro-risk ceiling;
                # the approval token/response/journal must name the
                # amount that will actually fill, never the requested
                # figure (owner bugfix: $50 promised, $10 filled).
                approved_amount = float(prep.get("amount_usd") or amount_usd)
                approval = create_meme_approval(address, approved_amount)
                journal.log("MEME_APPROVAL_GRANTED", {
                    "address": address,
                    "amount_usd": round(approved_amount, 2),
                    "expires_in_seconds": MEME_APPROVAL_TTL_SECONDS,
                    "source": "USER_APPROVAL_ENDPOINT",
                    "trade_type": "meme",
                    "operating_mode": get_operating_mode(),
                })
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "status": "success",
                    "approval_token": approval["token"],
                    "address": address,
                    "amount_usd": round(approved_amount, 2),
                    "expires_in_seconds": MEME_APPROVAL_TTL_SECONDS,
                    "requested_amount_usd": round(amount_usd, 2),
                    # Phase 2: governed lane warns (never blocks) —
                    # dashboard shows these reasons at the approval gate.
                    "eligibility": prep.get("eligibility"),
                    **_mode_echo(),
                }).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/sniper/execute":
            # Mode gate (docs §6): simulated fill only, unless a real
            # adapter backs live mode (Phase 3 — none exists today).
            if get_effective_mode() == "live" and not live_adapter_available():
                self._set_headers(403)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "error": "live_mode_unavailable",
                    "message": "no exchange adapter configured",
                    **_mode_echo(),
                }).encode("utf-8"))
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                address = body.get("address", "").strip()
                amount_usd = float(body.get("amount_usd", 10.0))
                # M4 owner law (USER_INTENT §2.11): meme execution via
                # this endpoint ALWAYS requires explicit user approval —
                # a fresh single-use token from POST /api/sniper/approve
                # — in every operating mode, Autonomous included. No
                # token, no execution. (Owner revision 2026-12-31: the
                # sniper worker additionally has a bounded, paper-only
                # Autonomous auto-entry lane inside the engine — see
                # meme_auto_entry_decision — which never uses this
                # endpoint and falls back here whenever a limit bites.)
                if not get_enabled_types().get("meme"):
                    self._set_headers(403)
                    self.wfile.write(json.dumps({
                        "status": "error",
                        "error": "type_disabled",
                        "message": "Meme trading is disabled in engine settings.",
                        **_mode_echo(),
                    }).encode("utf-8"))
                    return
                # Slot check + token consume + entry + save run under
                # the mutation lock (the meme worker takes the same
                # lock): a second snipe must never overwrite the open
                # moonbag slot, and a slot refusal must not burn the
                # approval token. The pre-flight prepare scan runs
                # inside the lock deliberately — atomicity of
                # check->entry beats a few seconds of serialization.
                with _STATE_MUTATION_LOCK:
                    _fresh0 = get_engine_state() or {}
                    _mb = _fresh0.get("active_moonbag") if isinstance(_fresh0, dict) else None
                    if isinstance(_mb, dict) and str(_mb.get("status") or "").upper() in ("ACTIVE", "FREE_MOONBAG"):
                        self._set_headers(409)
                        self.wfile.write(json.dumps({
                            "status": "error",
                            "error": "slot_occupied",
                            "message": "A moonbag position is already open — close it before sniping another. Your approval token was not used.",
                            **_mode_echo(),
                        }).encode("utf-8"))
                        return
                    token_ok, token_reason = consume_meme_approval(
                        body.get("approval_token") or body.get("approval"), address, amount_usd
                    )
                    if not token_ok:
                        token_messages = {
                            "meme_approval_required": "Meme execution requires user approval first (POST /api/sniper/approve).",
                            "meme_approval_expired": "Meme approval expired. Approve again to execute.",
                            "meme_approval_mismatch": "Approval token does not match this address/amount. Approve again.",
                        }
                        self._set_headers(403)
                        self.wfile.write(json.dumps({
                            "status": "error",
                            "error": token_reason,
                            "message": token_messages.get(token_reason, "Meme approval required."),
                            **_mode_echo(),
                        }).encode("utf-8"))
                        return
                    # The token is burned in the state file; clear it in this
                    # handler's local copy too, or the save below would
                    # resurrect it (stale-state write-back).
                    st["pending_meme_approval"] = None
                    from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor
                    ex = MoonbagSniperExecutor(max_micro_risk_usd=10.0)
                    prep = ex.prepare_snipe(address, amount_usd)
                    if not prep.get("approved"):
                        self._set_headers(400)
                        self.wfile.write(json.dumps({"status": "error", "message": prep.get("reason"), "report": prep.get("report"), **_mode_echo()}).encode("utf-8"))
                        return
                    pos = ex.execute_snipe(prep)
                    _fresh = get_engine_state() or {}
                    _fresh["active_moonbag"] = pos.to_dict()
                    save_engine_state(_fresh)
                    journal.log("MOONBAG_SNIPE_OPENED", {
                        "address": address,
                        "amount_usd": round(float(getattr(pos, "initial_amount_usd", amount_usd) or amount_usd), 2),
                        "status": getattr(pos, "status", None),
                        "source": "SNIPER_EXECUTE",
                        "approval_source": "USER_APPROVAL_TOKEN",
                        "trade_type": "meme",
                        "operating_mode": get_operating_mode(),
                    })
                    self._set_headers(200)
                    self.wfile.write(json.dumps({"status": "success", "position": pos.to_dict(), **_mode_echo()}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/season/start":
            # Begin a Training Season (B2). Owner action; engine-owned
            # state. Refuses while a season is already active. The
            # check-then-write runs under the mutation lock so two
            # concurrent starts cannot both succeed.
            _drain_body = _clamped_content_length(self.headers)
            if _drain_body > 0:
                self.rfile.read(_drain_body)
            with _STATE_MUTATION_LOCK:
                try:
                    from s3ntinel.execution.season import start_season
                    _season = start_season()
                except ValueError as ve:
                    self._set_headers(409)
                    self.wfile.write(json.dumps({"status": "error", "error": str(ve), **_mode_echo()}).encode("utf-8"))
                    return
                except Exception as e:
                    self._set_headers(500)
                    self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                    return
                journal.log("SEASON_STARTED", {"sleeve_usd": _season["sleeve_usd"],
                                               "season_length_days": _season["season_length_days"]})
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "season": _season, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/season/end":
            # End the season and freeze Day-30 verdicts from the
            # journal (season-tagged pairs only). Refuses when idle.
            # Verdict computation + end run under the mutation lock so
            # the frozen verdicts match the state at the end instant.
            _drain_body = _clamped_content_length(self.headers)
            if _drain_body > 0:
                self.rfile.read(_drain_body)
            with _STATE_MUTATION_LOCK:
                try:
                    from s3ntinel.execution.season import (build_season_verdicts,
                                                           end_season)
                    from s3ntinel.modes.sniper.gate import read_journal_entries
                    _entries, _corrupt = read_journal_entries()
                    _verdicts = build_season_verdicts(_entries)
                    _season = end_season(verdicts=_verdicts)
                except ValueError as ve:
                    self._set_headers(409)
                    self.wfile.write(json.dumps({"status": "error", "error": str(ve), **_mode_echo()}).encode("utf-8"))
                    return
                except Exception as e:
                    self._set_headers(500)
                    self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                    return
                journal.log("SEASON_VERDICT", {"verdicts": _verdicts["strategies"],
                                               "sleeve": _verdicts["sleeve"]})
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "season": _season, "verdicts": _verdicts, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/futures/paper/open":
            # Futures paper open (D1). PAPER ONLY — no live order
            # path exists. Snapshot fetched before the mutation
            # lock (network latency must not serialize handlers);
            # engine re-sanitizes + guards under the lock; journal
            # after successful state apply (state-first law).
            _length = _clamped_content_length(self.headers)
            try:
                _body = json.loads(self.rfile.read(_length).decode("utf-8")) if _length > 0 else {}
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_json", **_mode_echo()}).encode("utf-8"))
                return
            if not isinstance(_body, dict):
                _body = {}
            from s3ntinel.execution.venues import (get_snapshot as _venue_snapshot,
                                                   normalize_instrument as _norm_inst)
            _inst = _norm_inst(_body.get("instrument"))
            if _inst is None:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "unknown_instrument", **_mode_echo()}).encode("utf-8"))
                return
            _snap = _venue_snapshot(_inst)
            if _snap.get("price_usd") is None:
                self._set_headers(409)
                self.wfile.write(json.dumps({"status": "error", "error": "venue_unavailable", "venue_errors": _snap.get("errors"), **_mode_echo()}).encode("utf-8"))
                return
            with _STATE_MUTATION_LOCK:
                try:
                    from s3ntinel.execution.futures import open_position as _fut_open
                    _pos, _payload = _fut_open(
                        instrument=_inst,
                        side=_body.get("side"),
                        leverage=_body.get("leverage", 1.0),
                        margin_usd=_body.get("margin_usd"),
                        price=_snap["price_usd"],
                        venue=_snap["sources"].get("price"))
                except ValueError as ve:
                    self._set_headers(409)
                    self.wfile.write(json.dumps({"status": "error", "error": str(ve), **_mode_echo()}).encode("utf-8"))
                    return
                except Exception as e:
                    self._set_headers(500)
                    self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                    return
                journal.log("FUTURES_OPENED", _payload)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "position": _pos, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/futures/paper/close":
            # Futures paper close (D1). A mark that has crossed the
            # liquidation price settles at liquidation even on a
            # manual close request (engine-enforced).
            _length = _clamped_content_length(self.headers)
            try:
                _body = json.loads(self.rfile.read(_length).decode("utf-8")) if _length > 0 else {}
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_json", **_mode_echo()}).encode("utf-8"))
                return
            if not isinstance(_body, dict):
                _body = {}
            _pid = _body.get("position_id")
            if not isinstance(_pid, str) or not _pid:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "position_id_required", **_mode_echo()}).encode("utf-8"))
                return
            from s3ntinel.execution import futures as _futures_mod
            from s3ntinel.execution.venues import get_snapshot as _venue_snapshot
            _known = next((p for p in _futures_mod.get_futures_state()["positions"]
                           if p["id"] == _pid), None)
            if _known is None or _known["status"] != "OPEN":
                self._set_headers(409)
                self.wfile.write(json.dumps({"status": "error", "error": "position not open", **_mode_echo()}).encode("utf-8"))
                return
            _snap = _venue_snapshot(_known["instrument"])
            if _snap.get("price_usd") is None:
                self._set_headers(409)
                self.wfile.write(json.dumps({"status": "error", "error": "venue_unavailable", "venue_errors": _snap.get("errors"), **_mode_echo()}).encode("utf-8"))
                return
            with _STATE_MUTATION_LOCK:
                try:
                    _pos, _payload = _futures_mod.close_position(
                        _pid,
                        price=_snap["price_usd"],
                        funding_rate=_snap.get("funding_rate"),
                        venue=_snap["sources"].get("price"))
                except ValueError as ve:
                    self._set_headers(409)
                    self.wfile.write(json.dumps({"status": "error", "error": str(ve), **_mode_echo()}).encode("utf-8"))
                    return
                except Exception as e:
                    self._set_headers(500)
                    self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                    return
                journal.log("FUTURES_CLOSED", _payload)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "position": _pos, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/futures/paper/mark":
            # Futures paper mark (D1): accrue funding + liquidate
            # crossed positions from fresh snapshots. This is the
            # simulator's driver endpoint (tick-schedulable);
            # unattended daemon wiring lands with D2.
            _drain_body = _clamped_content_length(self.headers)
            if _drain_body > 0:
                self.rfile.read(_drain_body)
            from s3ntinel.execution import futures as _futures_mod
            from s3ntinel.execution.venues import get_snapshot as _venue_snapshot
            _open_insts = sorted({p["instrument"]
                                  for p in _futures_mod.get_futures_state()["positions"]
                                  if p["status"] == "OPEN"})
            _snaps = {inst: _venue_snapshot(inst) for inst in _open_insts}
            with _STATE_MUTATION_LOCK:
                try:
                    _events = _futures_mod.mark_positions(_snaps)
                except Exception as e:
                    self._set_headers(500)
                    self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                    return
                for _ev, _data in _events:
                    journal.log(_ev, _data)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "liquidations": len(_events), **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/research/hypothesis":
            # Research Plane ledger (C3): owner adds a hypothesis
            # (status proposed). Creation starts nothing — running a
            # shadow sleeve is the separate, gated transition below.
            _length = _clamped_content_length(self.headers)
            try:
                _body = json.loads(self.rfile.read(_length).decode("utf-8")) if _length > 0 else {}
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_json", **_mode_echo()}).encode("utf-8"))
                return
            if not isinstance(_body, dict):
                _body = {}
            with _STATE_MUTATION_LOCK:
                try:
                    from s3ntinel.execution.research import create_hypothesis
                    _hyp = create_hypothesis(str(_body.get("statement") or ""),
                                             str(_body.get("detector") or ""))
                except ValueError as ve:
                    self._set_headers(409)
                    self.wfile.write(json.dumps({"status": "error", "error": str(ve), **_mode_echo()}).encode("utf-8"))
                    return
                except Exception as e:
                    self._set_headers(500)
                    self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                    return
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "hypothesis": _hyp, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/research/hypothesis/transition":
            # M8 proposal queue (C3): owner start_shadow / pause /
            # adopt / reject / kill. Refusals (invalid transition,
            # detector_not_available, sleeve busy/killed) are 409
            # with the machine-readable reason. Adoption records the
            # owner's decision ONLY — governed lanes are never
            # mutated here (no-self-apply law, §9).
            _length = _clamped_content_length(self.headers)
            try:
                _body = json.loads(self.rfile.read(_length).decode("utf-8")) if _length > 0 else {}
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_json", **_mode_echo()}).encode("utf-8"))
                return
            if not isinstance(_body, dict):
                _body = {}
            with _STATE_MUTATION_LOCK:
                try:
                    from s3ntinel.execution.research import transition_hypothesis
                    _hyp = transition_hypothesis(str(_body.get("id") or ""),
                                                 str(_body.get("action") or ""))
                except ValueError as ve:
                    self._set_headers(409)
                    self.wfile.write(json.dumps({"status": "error", "error": str(ve), **_mode_echo()}).encode("utf-8"))
                    return
                except Exception as e:
                    self._set_headers(500)
                    self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                    return
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "hypothesis": _hyp, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/agentic/strategist/transition":
            # Strategist proposal decision (§12 #4): adopt creates
            # the ledger hypothesis (actor-stamped); reject drops
            # it. Nothing self-applies -- the owner decides here.
            _length = _clamped_content_length(self.headers)
            try:
                _body = json.loads(self.rfile.read(_length).decode("utf-8")) if _length > 0 else {}
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_json", **_mode_echo()}).encode("utf-8"))
                return
            if not isinstance(_body, dict):
                _body = {}
            with _STATE_MUTATION_LOCK:
                try:
                    from s3ntinel.brain.strategist import transition_proposal
                    _proposal = transition_proposal(
                        str(_body.get("id") or ""), str(_body.get("action") or ""))
                except ValueError as ve:
                    self._set_headers(409)
                    self.wfile.write(json.dumps({"status": "error", "error": str(ve), **_mode_echo()}).encode("utf-8"))
                    return
                except Exception as e:
                    self._set_headers(500)
                    self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                    return
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "proposal": _proposal, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/agentic/tasks":
            # Enqueue a sidecar agent job (§12 #7). The worker runs
            # it on its sync cycle; enqueue itself never executes
            # LLM work inline. Refusals are 409 machine reasons.
            _length = _clamped_content_length(self.headers)
            try:
                _body = json.loads(self.rfile.read(_length).decode("utf-8")) if _length > 0 else {}
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_json", **_mode_echo()}).encode("utf-8"))
                return
            if not isinstance(_body, dict):
                _body = {}
            try:
                from s3ntinel.brain.tasks import enqueue as _enqueue_task
                _job = _enqueue_task(
                    str(_body.get("kind") or ""),
                    payload=_body.get("payload"),
                    dedupe_key=_body.get("dedupe_key"))
            except ValueError as ve:
                self._set_headers(409)
                self.wfile.write(json.dumps({"status": "error", "error": str(ve), **_mode_echo()}).encode("utf-8"))
                return
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                return
            self._set_headers(200)
            self.wfile.write(json.dumps({"status": "success", "task": _job, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/copilot/instruct":
            # Phase B1 two-way Copilot (TRADING_AI_VISION §1): human-
            # initiated paper spot LONG on majors. Two-step by design:
            # "assess" runs the identical checks the daemon runs
            # (evidence -> contradictions -> brain review -> risk law)
            # and places nothing; "execute" re-runs every check fresh
            # server-side and places only on a real-provider APPROVE
            # with the risk law satisfied. Memes never enter here
            # (sniper approval lane); futures arrives in M7.
            # Fail-closed: missing evidence, mock brain, veto, or a
            # risk refusal all block execution with reasons shown.
            try:
                length = _clamped_content_length(self.headers)
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                if not isinstance(body, dict):
                    raise ValueError("body must be a JSON object")
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_request", "message": "Request body must be a JSON object like {symbol, side, action}."}).encode("utf-8"))
                return
            action = str(body.get("action") or "assess").strip().lower()
            symbol = str(body.get("symbol") or "").strip().upper()
            side_req = str(body.get("side") or "LONG").strip().upper()
            if action not in ("assess", "execute") or side_req != "LONG":
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_request", "message": "Instruct v1 supports LONG spot majors only; action must be assess or execute.", **_mode_echo()}).encode("utf-8"))
                return
            if symbol not in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_symbol", "message": f"Symbol {symbol!r} is not an instructable majors pair (BTCUSDT, ETHUSDT, SOLUSDT).", **_mode_echo()}).encode("utf-8"))
                return
            if get_operating_mode() not in ("copilot", "autonomous", "expert"):
                self._set_headers(403)
                self.wfile.write(json.dumps({"status": "error", "error": "mode_not_supported", "message": "Instruct is available in Autonomous, Co-Pilot, and Expert modes.", **_mode_echo()}).encode("utf-8"))
                return
            if get_effective_mode() == "live" and not live_adapter_available():
                self._set_headers(403)
                self.wfile.write(json.dumps({"status": "error", "error": "live_mode_unavailable", "message": "no exchange adapter configured", **_mode_echo()}).encode("utf-8"))
                return
            if st.get("kill_switch"):
                self._set_headers(403)
                self.wfile.write(json.dumps({"status": "error", "error": "kill_switch_active", "message": "Kill switch is active; re-arm the engine before instructing.", **_mode_echo()}).encode("utf-8"))
                return
            if not get_enabled_types().get("spot"):
                self._set_headers(403)
                self.wfile.write(json.dumps({"status": "error", "error": "type_disabled", "message": "Spot trading is disabled in engine settings.", **_mode_echo()}).encode("utf-8"))
                return
            try:
                from s3ntinel.core.market_data import MarketDataUnavailable, get_market_candles
                from s3ntinel.risk.manager import RiskManager
                df = get_market_candles(symbol=symbol, timeframe=settings.timeframe, limit=50)
            except MarketDataUnavailable as e:
                self._set_headers(503)
                self.wfile.write(json.dumps({"error": str(e), "code": "market_data_unavailable"}).encode("utf-8"))
                return
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                return
            cur = df.iloc[-1]

            def _fin(v, default):
                try:
                    f = float(v)
                except (TypeError, ValueError):
                    return default
                return f if math.isfinite(f) else default

            # Non-finite/non-positive market values must never reach
            # the risk law (NaN comparisons can wave a trade through)
            # or JSON serialization (NaN is invalid JSON for clients).
            price = _fin(cur.get("close"), float("nan"))
            price_ok = math.isfinite(price) and price > 0
            atr = _fin(cur.get("atr"), price * 0.015 if price_ok else float("nan"))
            atr_ok = math.isfinite(atr) and atr > 0
            contradictions: list = []
            evidence_ok = True
            regime_name = "unknown"
            try:
                from s3ntinel.core.collectors import collect_all_evidence
                from s3ntinel.core.radar import classify_regime, compute_signals, find_contradictions
                _evidence = collect_all_evidence()
                _sig = compute_signals(_evidence)
                regime_name = str((classify_regime(_sig) or {}).get("name") or "unknown")
                contradictions = find_contradictions(_evidence, _sig)
            except Exception:
                evidence_ok = False
                contradictions = []
            brain_dec = None
            review_available = False
            if evidence_ok:
                from s3ntinel.brain.analyst import AnalystAgent
                from s3ntinel.brain.provider import get_llm_provider
                provider = get_llm_provider(settings)
                review_available = getattr(provider, "name", "") != "mock"
                brain_dec = AnalystAgent(provider).review(
                    strategy="user_instruction",
                    signal=1,
                    regime=regime_name,
                    candle_stats={
                        "close": price if price_ok else 0.0,
                        "rsi": _fin(cur.get("rsi"), 50.0),
                        "zscore": _fin(cur.get("zscore"), 0.0),
                        "vol_spike": _fin(cur.get("vol_spike"), 1.0),
                    },
                    contradictions=contradictions,
                )
            try:
                positions = [q for q in (st.get("active_positions") or []) if isinstance(q, dict)]
                exposure = sum(float(q.get("size_usd", 0.0) or 0.0) for q in positions)
                wallet = _fin(st.get("wallet_balance", settings.initial_equity), 0.0)
                dec = None
                if price_ok and atr_ok:
                    dec = RiskManager(settings).check_entry(
                        equity=wallet,
                        open_positions=len(positions),
                        price=price,
                        atr=atr,
                        signal=1,
                        calendar_day=datetime.now(timezone.utc).date(),
                        current_exposure_usd=exposure,
                    )
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                return
            blocked: list[str] = []
            if not evidence_ok:
                blocked.append("Evidence unavailable — cross-checks could not run (fail-closed).")
            if evidence_ok and not review_available:
                blocked.append("Brain review unavailable (no LLM provider configured) — instruct execution needs a real review.")
            if brain_dec is not None and brain_dec.decision != "APPROVE":
                blocked.append(f"Brain verdict {brain_dec.decision} — entry not approved.")
            if dec is None:
                blocked.append("Market price/ATR unavailable — cannot size safely (fail-closed).")
            elif not dec.approved:
                blocked.append(f"Risk law refused: {dec.reason}")
            executable = not blocked
            assessment = {
                "symbol": symbol,
                "side": "LONG",
                "trade_type": "spot",
                "price": price if price_ok else None,
                "regime": regime_name,
                "brain": {
                    "decision": brain_dec.decision if brain_dec else "VETO",
                    "confidence": brain_dec.confidence if brain_dec else 0.0,
                    "rationale": brain_dec.rationale if brain_dec else "Evidence unavailable — cross-checks could not run.",
                    "review_available": bool(review_available and evidence_ok),
                },
                "contradiction_status": ("UNKNOWN" if not evidence_ok else ("ALL CLEAR" if not contradictions else f"{len(contradictions)} Divergences")),
                "contradictions_count": len(contradictions) if evidence_ok else None,
                "risk": {
                    "approved": bool(dec and dec.approved),
                    "reason": dec.reason if dec else "market data unavailable",
                    "size_usd": getattr(dec, "qty_usd", None) if dec and dec.approved else None,
                    "stop_price": getattr(dec, "stop_price", None) if dec and dec.approved else None,
                    "risk_usd": round(wallet * (settings.risk_per_trade_pct / 100.0), 2),
                },
                "executable": executable,
                "blocked_reasons": blocked,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
            if action == "assess":
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "assessed", "assessment": assessment, **_mode_echo()}).encode("utf-8"))
                return
            if not executable:
                try:
                    journal.log("INSTRUCT_BLOCKED", {"symbol": symbol, "reasons": blocked})
                except Exception:
                    pass  # the refusal still returns; audit best-effort
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "instruct_blocked", "message": "; ".join(blocked), "assessment": assessment, **_mode_echo()}).encode("utf-8"))
                return
            pos = {
                "symbol": symbol,
                "strategy": "UserInstructedEntry",
                "entry_price": price,
                "current_stop": dec.stop_price,
                "size_usd": dec.qty_usd,
                "risk_usd": round(wallet * (settings.risk_per_trade_pct / 100.0), 2),
                "side": "LONG",
                "breakeven_active": False,
                "execution_mode": get_effective_mode(),
                "trade_type": "spot",
                "operating_mode": get_operating_mode(),
                "approval_source": "COPILOT_INSTRUCT",
            }
            try:
                with _STATE_MUTATION_LOCK:
                    # Re-read inside the lock: the request-level `st`
                    # snapshot may be stale (ThreadingHTTPServer);
                    # append to the freshest positions so concurrent
                    # writers never lose each other's entries.
                    fresh = get_engine_state() or {}
                    fresh_positions = [q for q in (fresh.get("active_positions") or []) if isinstance(q, dict)]
                    fresh_positions.append(pos)
                    fresh["active_positions"] = fresh_positions
                    fresh["active_position"] = fresh_positions[0]
                    save_engine_state(fresh)
                    journal.log("BRAIN_REVIEW", {"symbol": symbol, **brain_dec.to_dict()})
                    journal.log("POSITION_OPENED", {
                        "symbol": symbol,
                        "strategy": "UserInstructedEntry",
                        "side": "LONG",
                        "entry_price": price,
                        "stop_price": dec.stop_price,
                        "size_usd": dec.qty_usd,
                        "risk_usd": pos["risk_usd"],
                        "source": "COPILOT_INSTRUCT",
                        "trade_type": "spot",
                        "operating_mode": get_operating_mode(),
                    })
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                return
            self._set_headers(200)
            self.wfile.write(json.dumps({"status": "success", "position": pos, "state": fresh, "assessment": assessment, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/expert/manual-entry":
            # Expert full control (M4): user-initiated paper spot entry.
            # Server-side gates, all fail-closed: Expert mode only, spot
            # enabled + implemented, kill switch respected, real candles
            # required, RiskManager decides size/stop. Memes never enter
            # here (sniper approval flow only); futures arrives in M7.
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                if not isinstance(body, dict):
                    raise ValueError("body must be a JSON object")
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_request", "message": "Request body must be JSON like {\"symbol\": \"BTCUSDT\", \"trade_type\": \"spot\"}"}).encode("utf-8"))
                return
            if get_operating_mode() != EXPERT:
                self._set_headers(403)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "error": "expert_mode_required",
                    "message": "Manual entry requires Expert operating mode.",
                    **_mode_echo(),
                }).encode("utf-8"))
                return
            if get_effective_mode() == "live" and not live_adapter_available():
                self._set_headers(403)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "error": "live_mode_unavailable",
                    "message": "no exchange adapter configured",
                    **_mode_echo(),
                }).encode("utf-8"))
                return
            if st.get("kill_switch"):
                self._set_headers(403)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "error": "kill_switch_active",
                    "message": "Kill switch is active; re-arm the engine before manual entry.",
                    **_mode_echo(),
                }).encode("utf-8"))
                return
            symbol = str(body.get("symbol") or "").strip().upper()
            trade_type = str(body.get("trade_type") or "spot").strip().lower()
            if trade_type not in VALID_TYPES:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_type", "message": f"Unknown trade_type {trade_type!r}; valid types are {list(VALID_TYPES)}."}).encode("utf-8"))
                return
            if trade_type == "meme":
                self._set_headers(403)
                self.wfile.write(json.dumps({"status": "error", "error": "type_not_supported", "message": "Memes go through the sniper approval flow (/api/sniper/approve), never manual entry."}).encode("utf-8"))
                return
            if trade_type == "futures" or not SUPPORTED_TYPES.get(trade_type):
                self._set_headers(403)
                self.wfile.write(json.dumps({"status": "error", "error": "type_not_supported", "message": "Futures paper execution is not implemented yet (M7)."}).encode("utf-8"))
                return
            if not get_enabled_types().get(trade_type):
                self._set_headers(403)
                self.wfile.write(json.dumps({"status": "error", "error": "type_disabled", "message": f"{trade_type} trading is disabled in engine settings."}).encode("utf-8"))
                return
            if not re.fullmatch(r"[A-Z0-9]{2,24}", symbol) or not symbol.endswith("USDT"):
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_symbol", "message": f"Symbol {symbol!r} must be a plain USDT pair like BTCUSDT."}).encode("utf-8"))
                return
            try:
                from s3ntinel.core.market_data import MarketDataUnavailable, get_market_candles
                from s3ntinel.risk.manager import RiskManager
                df = get_market_candles(symbol=symbol, timeframe=settings.timeframe, limit=50)
            except MarketDataUnavailable as e:
                self._set_headers(503)
                self.wfile.write(json.dumps({"error": str(e), "code": "market_data_unavailable"}).encode("utf-8"))
                return
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                return
            cur = df.iloc[-1]
            price = float(cur["close"])
            atr = float(cur.get("atr", price * 0.015))
            positions = [q for q in (st.get("active_positions") or []) if isinstance(q, dict)]
            exposure = sum(float(q.get("size_usd", 0.0) or 0.0) for q in positions)
            wallet = float(st.get("wallet_balance", settings.initial_equity))
            dec = RiskManager(settings).check_entry(
                equity=wallet,
                open_positions=len(positions),
                price=price,
                atr=atr,
                signal=1,
                calendar_day=datetime.now(timezone.utc).date(),
                current_exposure_usd=exposure,
            )
            if not dec.approved:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "risk_rejected", "message": dec.reason}).encode("utf-8"))
                return
            pos = {
                "symbol": symbol,
                "strategy": "ManualExpertEntry",
                "entry_price": price,
                "current_stop": dec.stop_price,
                "size_usd": dec.qty_usd,
                "risk_usd": round(wallet * (settings.risk_per_trade_pct / 100.0), 2),
                "side": "LONG",
                "breakeven_active": False,
                "execution_mode": get_effective_mode(),
                "trade_type": trade_type,
                "operating_mode": EXPERT,
                "approval_source": "MANUAL_EXPERT_ENTRY",
            }
            positions.append(pos)
            st["active_positions"] = positions
            st["active_position"] = positions[0]
            save_engine_state(st)
            journal.log("POSITION_OPENED", {
                "symbol": symbol,
                "strategy": "ManualExpertEntry",
                "side": "LONG",
                "entry_price": price,
                "stop_price": dec.stop_price,
                "size_usd": dec.qty_usd,
                "risk_usd": pos["risk_usd"],
                "source": "MANUAL_EXPERT_ENTRY",
                "trade_type": trade_type,
                "operating_mode": EXPERT,
            })
            self._set_headers(200)
            self.wfile.write(json.dumps({
                "status": "success",
                "position": pos,
                "state": st,
                **_mode_echo(),
            }).encode("utf-8"))

        elif self.path == "/api/brain/learning/toggle":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                enabled = bool(body.get("enabled", False))
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                res = learner.toggle_learning(enabled)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "learning_enabled": res}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning/analyze":
            try:
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                insights = learner.analyze_mistakes(min_sample=2)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "insights": [i.to_dict() for i in insights]}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning/adopt":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                iid = body.get("insight_id", "")
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                ok = learner.adopt_insight(iid)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success" if ok else "error", "adopted": ok}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning/reject":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                iid = body.get("insight_id", "")
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                ok = learner.reject_insight(iid)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success" if ok else "error", "rejected": ok}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning/reset":
            try:
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                learner.factory_reset()
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "message": "Pristine baseline restored."}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/risk/config":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                updated = settings.update_risk_profile(body)
                journal.log("RISK_PROFILE_UPDATED", updated)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "profile": updated}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/backtest/custom":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}

                symbol = body.get("symbol", settings.symbol)
                timeframe = body.get("timeframe", settings.timeframe)
                lookback = int(body.get("lookback", 20))
                volume_threshold = float(body.get("volume_threshold", 1.2))
                trailing_atr_mult = float(body.get("trailing_atr_mult", settings.trailing_atr_mult))
                breakeven_r_mult = float(body.get("breakeven_r_mult", settings.breakeven_r_mult))
                stop_atr_mult = float(body.get("stop_atr_mult", settings.initial_stop_atr_mult))
                risk_pct = float(body.get("risk_pct", settings.risk_per_trade_pct))
                limit = int(body.get("limit", 200))

                from s3ntinel.core.market_data import MarketDataUnavailable, get_market_candles
                from s3ntinel.execution.backtester import EventBacktester
                from s3ntinel.risk.manager import RiskManager
                from s3ntinel.strategies.breakout import MomentumBreakout
                from s3ntinel.config import Settings

                custom_s = Settings(
                    symbol=symbol,
                    timeframe=timeframe,
                    risk_per_trade_pct=risk_pct,
                    initial_stop_atr_mult=stop_atr_mult,
                    breakeven_r_mult=breakeven_r_mult,
                    trailing_atr_mult=trailing_atr_mult,
                    spot_only=settings.spot_only,
                    market_type=settings.market_type,
                    fee_pct=settings.fee_pct,
                    slippage_pct=settings.slippage_pct,
                )

                df = get_market_candles(symbol=symbol, timeframe=timeframe, limit=limit)
                strat = MomentumBreakout(lookback=lookback, volume_threshold=volume_threshold, spot_only=custom_s.spot_only)
                bt = EventBacktester(custom_s, RiskManager(custom_s))
                res = bt.run(df, strat)

                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "result": res.to_dict()}).encode("utf-8"))
            except MarketDataUnavailable as e:
                self._set_headers(503)
                self.wfile.write(json.dumps({"error": str(e), "code": "market_data_unavailable"}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/funding-carry/simulate":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                from s3ntinel.strategies.funding_carry import FundingRateCarryHarvester
                harvester = FundingRateCarryHarvester()
                funding_8h = float(body.get("funding_rate_8h_pct", 0.015))
                spot_price = float(body.get("spot_price", 44000.0))
                eval_res = harvester.evaluate_opportunity(funding_8h, spot_price, settings.initial_equity)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "evaluation": eval_res}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/kill-switch":
            # UI-2: dashboard Stop-all. Pauses NEW entries (daemon keeps
            # managing exits/stops). Engaging also discards any pending
            # suggestion so it cannot be approved into a stopped engine.
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                if not isinstance(body, dict):
                    raise ValueError("body must be a JSON object")
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "invalid_request",
                    "message": "Request body must be JSON like {\"enabled\": true}"}).encode("utf-8"))
                return
            enabled = body.get("enabled")
            if not isinstance(enabled, bool):
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "invalid_request",
                    "message": "\"enabled\" must be true or false."}).encode("utf-8"))
                return
            st["kill_switch"] = enabled
            if enabled:
                st["pending_signal"] = None
            save_engine_state(st)
            journal.log("KILL_SWITCH_ENGAGED" if enabled else "KILL_SWITCH_DISENGAGED",
                        {"source": "DASHBOARD"})
            self._set_headers(200)
            self.wfile.write(json.dumps({
                "status": "success", "kill_switch": enabled,
                "state": get_engine_state(), **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/alerts":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                if not isinstance(body, dict):
                    raise ValueError("body must be a JSON object")
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "invalid_request",
                    "message": "Request body must be JSON like {\"symbol\": \"ETHUSDT\", \"condition\": \"above\", \"threshold\": 3600}"}).encode("utf-8"))
                return
            try:
                from s3ntinel.execution.price_alerts import PriceAlertStore
                alert = PriceAlertStore(_ALERTS_PATH).create(
                    body.get("symbol"), body.get("condition"), body.get("threshold"))
            except ValueError as e:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "invalid_alert",
                    "message": str(e)}).encode("utf-8"))
                return
            self._set_headers(200)
            self.wfile.write(json.dumps({
                "status": "success", "alert": alert}).encode("utf-8"))

        elif self.path == "/api/watch-prefs/star":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                if not isinstance(body, dict):
                    raise ValueError("body must be a JSON object")
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "invalid_request",
                    "message": "Request body must be JSON like {\"id\": \"BTCUSDT\", \"starred\": true}"}).encode("utf-8"))
                return
            try:
                from s3ntinel.execution.watch_prefs import set_star
                payload = set_star(body.get("id"), body.get("starred"),
                                   _WATCH_PREFS_PATH)
            except ValueError as e:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "invalid_star",
                    "message": str(e)}).encode("utf-8"))
                return
            self._set_headers(200)
            self.wfile.write(json.dumps({
                "status": "success", **payload}).encode("utf-8"))

        elif self.path == "/api/smartmoney/wallets":
            # Watchlist mutation (Phase 4): add/remove a tracked
            # wallet. State-first under the mutation lock, journal
            # after success (C3 law). Adding a wallet starts no
            # copying — scoring runs on the worker cadence and the
            # copy-trade sleeve is the owner's separate start.
            _length = _clamped_content_length(self.headers)
            try:
                _body = json.loads(self.rfile.read(_length).decode("utf-8")) if _length > 0 else {}
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({"status": "error", "error": "invalid_json", **_mode_echo()}).encode("utf-8"))
                return
            if not isinstance(_body, dict):
                _body = {}
            _action = str(_body.get("action") or "").strip().lower()
            with _STATE_MUTATION_LOCK:
                try:
                    from s3ntinel.modes.sniper.smartmoney import (
                        add_wallet, list_wallets, remove_wallet)
                    if _action == "add":
                        _existed = any(
                            w["address"] == str(_body.get("address") or "").strip()
                            for w in list_wallets())
                        _row = add_wallet(_body.get("address"), _body.get("label"))
                        _changed = not _existed
                    elif _action == "remove":
                        _changed = remove_wallet(_body.get("address"))
                        _row = None
                    else:
                        raise ValueError("unknown_action")
                except ValueError as ve:
                    self._set_headers(400)
                    self.wfile.write(json.dumps({"status": "error", "error": str(ve), **_mode_echo()}).encode("utf-8"))
                    return
                except Exception as e:
                    self._set_headers(500)
                    self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                    return
                if _changed:
                    journal.log(
                        "SMARTMONEY_WALLET_ADDED" if _action == "add" else "SMARTMONEY_WALLET_REMOVED",
                        {"wallet": str(_body.get("address") or ""),
                         "label": str(_body.get("label") or "")[:40] or None})
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "status": "success", "changed": bool(_changed),
                    "wallet": _row, "wallets": list_wallets(),
                    **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/notifications/read":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                if not isinstance(body, dict):
                    raise ValueError("body must be a JSON object")
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "invalid_request",
                    "message": "Request body must be JSON like {\"ids\": [\"...\"]} or {\"all\": true}"}).encode("utf-8"))
                return
            try:
                from s3ntinel.execution.notifications import (
                    NotificationReadStore, build_notifications)
                from s3ntinel.modes.sniper.gate import read_journal_entries
                store = NotificationReadStore(_NOTIF_READS_PATH)
                entries, _corrupt = read_journal_entries()
                if body.get("all") is True:
                    ids = [n["id"] for n in build_notifications(entries, set(), limit=100000)]
                else:
                    ids = body.get("ids")
                    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                        self._set_headers(400)
                        self.wfile.write(json.dumps({
                            "status": "error", "error": "invalid_request",
                            "message": "\"ids\" must be a list of strings."}).encode("utf-8"))
                        return
                read_ids = store.mark(ids)
                items_all = build_notifications(entries, read_ids, limit=100000)
                unread = sum(1 for n in items_all if not n["read"])
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "status": "success", "unread_count": unread}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/chat":
            # UI-2: LLM chat over an allowlisted read-only snapshot.
            # The model receives ONLY _chat_context() fields + the user
            # message; it has no tools and cannot transact. Unconfigured
            # (no key / mock provider) -> honest 503, UI falls back to
            # state-based answers.
            global _CHAT_LAST_AT
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                if not isinstance(body, dict):
                    raise ValueError("body must be a JSON object")
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "invalid_request",
                    "message": "Request body must be JSON like {\"message\": \"...\", \"detail\": \"simple\"}"}).encode("utf-8"))
                return
            message = str(body.get("message") or "").strip()
            detail = str(body.get("detail") or "simple").strip().lower()
            if detail not in ("simple", "detailed"):
                detail = "simple"
            if not message or len(message) > 500:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "invalid_message",
                    "message": "Message must be 1-500 characters."}).encode("utf-8"))
                return
            now_mono = time.monotonic()
            if now_mono - _CHAT_LAST_AT < 2.0:
                self._set_headers(429)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "rate_limited",
                    "message": "One question every couple of seconds, please."}).encode("utf-8"))
                return
            _CHAT_LAST_AT = now_mono
            if not _env_presence()["llm_api_key"]:
                self._set_headers(503)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "llm_not_configured",
                    "message": "AI chat needs an LLM key configured on the engine."}).encode("utf-8"))
                return
            from s3ntinel.brain.provider import MockProvider, get_llm_provider
            provider = get_llm_provider()
            if isinstance(provider, MockProvider):
                self._set_headers(503)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "llm_not_configured",
                    "message": "AI chat needs a real LLM provider configured on the engine."}).encode("utf-8"))
                return
            system = _CHAT_SYSTEM + (
                " Keep it plain and short (2-4 sentences)."
                if detail == "simple" else
                " You may include the relevant figures and reasoning.")
            user_payload = json.dumps({
                "detail": detail,
                "engine_state": _chat_context(),
                "user_message": message,
            })
            try:
                result = provider.complete_json(system, user_payload)
            except Exception as e:
                self._set_headers(502)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "llm_unavailable",
                    "message": f"AI provider unavailable ({type(e).__name__})."}).encode("utf-8"))
                return
            reply = result.get("reply") if isinstance(result, dict) else None
            if not isinstance(reply, str) or not reply.strip():
                self._set_headers(502)
                self.wfile.write(json.dumps({
                    "status": "error", "error": "llm_bad_response",
                    "message": "AI provider returned no usable reply."}).encode("utf-8"))
                return
            self._set_headers(200)
            self.wfile.write(json.dumps({
                "reply": reply.strip(), "detail": detail}).encode("utf-8"))

        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))


def start_api_server(host: str = "0.0.0.0", port: int = 8000):
    # Threaded: a slow telemetry/scan GET must not block /api/status polls.
    # Mutations stay serialized via _POST_LOCK; state writes are atomic.
    server = ThreadingHTTPServer((host, port), S3ntinelAPIHandler)
    server.daemon_threads = True
    print(f"[api] S3ntinel REST API live on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    start_api_server()
