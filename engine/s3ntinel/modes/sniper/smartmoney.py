"""Smart-money wallet tracker (Meme Phase 4, shadow evidence).

Goal (docs/MEME_EDGE_RESEARCH_AND_PLAN.md Phase 4): learn from
wallets with *persistent realized* profit before copying anything.
This module scores owner-watchlisted Solana wallets from their
Helius transaction history and surfaces recent buys by wallets that
pass the score gate, for the copy-trade shadow sleeve. It never
places trades and never feeds the governed lanes directly —
promotion to any governed use stays behind the §12 gates.

Scoring doctrine (survivorship-aware, research-backed):
- Realized PnL is FIFO-matched per mint from actual swap fills
  (SOL legs from Helius swap events), haircut by a copy-cost
  assumption on sell proceeds — we score what *we* would have kept
  copying the exit, not the wallet's gross number.
- Dead bags count as losses: unsold inventory cost is fully
  deducted in the adjusted expectancy (Bitquery "unsold =
  worthless" convention). A wallet can look brilliant on closed
  trades while rotting bags carry the real story, so the tier
  gate runs on the adjusted figure.
- Unknown never passes: fills without a legible SOL leg, failed
  transactions, multi-mint swaps with ambiguous SOL attribution,
  and non-SWAP transfers are skipped, never guessed. Without a
  Helius key the whole tracker is inert (devwatch precedent).

Watchlist state lives in `smartmoney_wallets.json` beside the other
engine stores: module RLock, normalize-on-load, unique-tmp atomic
writes, capped size. Scores persist on the wallet row; the worker
refreshes them on a slow cadence from the research pass.
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from s3ntinel.config import settings

STATE_FILENAME = "smartmoney_wallets.json"
_LOCK = threading.RLock()

MAX_WATCH_WALLETS = 20
MIN_CLOSED_TRADES = 20          # round-trip sells before a tier verdict
COPY_COST_HAIRCUT_PCT = 3.5     # 2.5% slippage + 1% fee proxy on exits
SCORE_REFRESH_SECONDS = 900.0   # per-wallet score cadence (worker)
BUY_SIGNAL_WINDOW_SECONDS = 1800.0
SCORE_FETCH_LIMIT = 100
SIGNAL_FETCH_LIMIT = 25
# Hardening: per-pass work bounds. The research pass runs every
# ~60s inside the worker cycle — an unbounded scoring sweep (20
# wallets × fetch timeouts) or failure retries every pass would
# stall the governed loop and burn Helius credits.
MAX_REFRESH_PER_CALL = 5
SIGNAL_CACHE_SECONDS = 300.0
MAX_CANDIDATE_SCORE_AGE_SECONDS = 7 * 86400.0
LAMPORTS_PER_SOL = 1_000_000_000.0
SOL_MINT = "So11111111111111111111111111111111111111112"
# Cash-equivalent mints are never meme bags: SOL↔USDC/USDT churn
# would otherwise inflate dead-bag cost with parked cash.
SKIP_MINTS = frozenset({
    SOL_MINT,
    "EPjFWdd5AufqSSqbM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNY",  # USDT
})

_WALLET_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_LABEL_MAX_LEN = 40

TIER_INSUFFICIENT = "insufficient_evidence"
TIER_CANDIDATE = "candidate"
TIER_UNPROVEN = "unproven_dead_bags"
TIER_NEGATIVE = "negative"


def _f(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _valid_wallet(address: Any) -> str | None:
    if not isinstance(address, str):
        return None
    addr = address.strip()
    return addr if _WALLET_RE.match(addr) else None


# ------------------------------------------------------------------ #
# Pure extraction: Helius transactions -> wallet buy/sell events
# ------------------------------------------------------------------ #

def _swap_native_sol(tx: dict, wallet: str, *, spent: bool) -> float | None:
    """SOL leg of this tx's swap attributed to `wallet`, in SOL.

    Buys: the wallet pays SOL (swap nativeInput from the wallet).
    Sells: the wallet receives SOL (nativeOutput to the wallet).
    Returns None when no legible leg exists — unknown never passes.
    """
    events = tx.get("events") if isinstance(tx, dict) else None
    swap = events.get("swap") if isinstance(events, dict) else None
    if not isinstance(swap, dict):
        return None
    leg = swap.get("nativeInput") if spent else swap.get("nativeOutput")
    if not isinstance(leg, dict):
        return None
    if str(leg.get("account") or "") != wallet:
        return None
    lamports = _f(leg.get("amount"))
    if lamports is None or lamports <= 0:
        return None
    return lamports / LAMPORTS_PER_SOL


def extract_wallet_events(transactions: Any, wallet: str) -> list[dict[str, Any]]:
    """Pure: Helius txs -> [{mint, side, qty, sol, ts, signature}].

    A buy = SWAP tokenTransfer of a non-SOL mint INTO the wallet;
    a sell = SWAP transfer of that mint OUT of the wallet. Failed
    transactions never happened. A tx buying several distinct mints
    has ambiguous SOL attribution and is skipped whole (never guess
    the split). Events carry sol=None when the SOL leg is illegible
    — scoring skips those; extraction stays lossless for evidence.
    """
    wallet = str(wallet or "").strip()
    out: list[dict[str, Any]] = []
    if not wallet:
        return out
    for tx in transactions or []:
        if not isinstance(tx, dict):
            continue
        if (tx.get("type") or "") != "SWAP":
            continue
        if tx.get("transactionError"):
            continue
        ts = _f(tx.get("timestamp"))
        if ts is None:
            continue
        buys: dict[str, float] = {}
        sells: dict[str, float] = {}
        for tt in tx.get("tokenTransfers") or []:
            if not isinstance(tt, dict):
                continue
            mint = str(tt.get("mint") or "")
            if not mint or mint in SKIP_MINTS:
                continue
            qty = _f(tt.get("tokenAmount"))
            if qty is None or qty <= 0:
                continue
            if str(tt.get("toUserAccount") or "") == wallet:
                buys[mint] = buys.get(mint, 0.0) + qty
            elif str(tt.get("fromUserAccount") or "") == wallet:
                sells[mint] = sells.get(mint, 0.0) + qty
        if len(buys) > 1:
            continue  # ambiguous SOL split across mints
        sig = str(tx.get("signature") or "")
        if buys:
            sol = _swap_native_sol(tx, wallet, spent=True)
            for mint, qty in buys.items():
                out.append({"mint": mint, "side": "buy", "qty": qty,
                            "sol": sol, "ts": ts, "signature": sig})
        if sells:
            sol = _swap_native_sol(tx, wallet, spent=False)
            for mint, qty in sells.items():
                out.append({"mint": mint, "side": "sell", "qty": qty,
                            "sol": sol, "ts": ts, "signature": sig})
    out.sort(key=lambda e: e["ts"])
    return out


# ------------------------------------------------------------------ #
# Pure scoring: FIFO realized expectancy, dead bags as losses
# ------------------------------------------------------------------ #

def score_wallet_events(
    events: list[dict[str, Any]],
    *,
    haircut_pct: float = COPY_COST_HAIRCUT_PCT,
    min_closed: int = MIN_CLOSED_TRADES,
) -> dict[str, Any]:
    """Pure FIFO scoring over extracted events (SOL-denominated).

    Buys with unknown SOL cost and sells with unknown SOL proceeds
    are skipped (unknown never passes); sell quantity beyond known
    inventory has unknown basis and is ignored for realized PnL.
    Remaining inventory cost is the dead-bag exposure: the adjusted
    expectancy deducts it in full.
    """
    haircut = 1.0 - max(0.0, float(haircut_pct)) / 100.0
    lots: dict[str, list[list[float]]] = {}  # mint -> [[qty, cost_sol], ...]
    realized = 0.0
    closed = 0
    wins = 0
    buys_seen = 0
    sells_seen = 0
    skipped_unknown = 0
    for e in events or []:
        mint = str(e.get("mint") or "")
        qty = _f(e.get("qty"))
        sol = _f(e.get("sol"))
        if not mint or qty is None or qty <= 0:
            continue
        if e.get("side") == "buy":
            buys_seen += 1
            if sol is None or sol <= 0:
                skipped_unknown += 1
                continue
            lots.setdefault(mint, []).append([qty, sol])
        elif e.get("side") == "sell":
            sells_seen += 1
            if sol is None or sol <= 0:
                skipped_unknown += 1
                continue
            remaining = qty
            cost_basis = 0.0
            matched = 0.0
            queue = lots.get(mint) or []
            while remaining > 1e-12 and queue:
                lot_qty, lot_cost = queue[0]
                take = min(remaining, lot_qty)
                cost_basis += lot_cost * (take / lot_qty) if lot_qty > 0 else 0.0
                matched += take
                remaining -= take
                if lot_qty - take <= 1e-12:
                    queue.pop(0)
                else:
                    queue[0] = [lot_qty - take, lot_cost * (1.0 - take / lot_qty)]
            if matched <= 0:
                skipped_unknown += 1
                continue
            proceeds = sol * (matched / qty) * haircut if qty > 0 else 0.0
            pnl = proceeds - cost_basis
            realized += pnl
            closed += 1
            if pnl > 0:
                wins += 1
    dead_bag_cost = 0.0
    open_mints = 0
    for queue in lots.values():
        mint_cost = sum(c for _q, c in queue)
        if mint_cost > 0:
            dead_bag_cost += mint_cost
            open_mints += 1
    expectancy = (realized / closed) if closed else None
    adjusted_total = realized - dead_bag_cost
    adjusted_expectancy = (adjusted_total / closed) if closed else None
    if closed < int(min_closed):
        tier = TIER_INSUFFICIENT
    elif adjusted_expectancy is not None and adjusted_expectancy > 0:
        tier = TIER_CANDIDATE
    elif realized > 0:
        tier = TIER_UNPROVEN
    else:
        tier = TIER_NEGATIVE
    rnd = lambda v: round(float(v), 6) if v is not None else None  # noqa: E731
    return {
        "tier": tier,
        "closed_trades": closed,
        "buys_seen": buys_seen,
        "sells_seen": sells_seen,
        "skipped_unknown": skipped_unknown,
        "winning_sells": wins,
        "win_rate_pct": round(100.0 * wins / closed, 1) if closed else None,
        "realized_sol": rnd(realized),
        "expectancy_sol": rnd(expectancy),
        "dead_bag_cost_sol": rnd(dead_bag_cost),
        "open_mints": open_mints,
        "adjusted_expectancy_sol": rnd(adjusted_expectancy),
        "haircut_pct": float(haircut_pct),
        "min_closed_trades": int(min_closed),
    }


# ------------------------------------------------------------------ #
# Watchlist store (watch_prefs discipline)
# ------------------------------------------------------------------ #

def _state_path(state_path: str | Path | None = None) -> Path:
    return (Path(state_path) if state_path is not None
            else settings.state_dir / STATE_FILENAME)


_SCORE_TIERS = frozenset({TIER_CANDIDATE, TIER_INSUFFICIENT, TIER_UNPROVEN, TIER_NEGATIVE})
_SCORE_NUM_KEYS = (
    "closed_trades", "buys_seen", "sells_seen", "skipped_unknown",
    "winning_sells", "win_rate_pct", "realized_sol", "expectancy_sol",
    "dead_bag_cost_sol", "open_mints", "adjusted_expectancy_sol",
    "haircut_pct", "min_closed_trades",
)


def _sanitize_score(raw: Any) -> dict[str, Any] | None:
    """Lenient shape, strict values: a corrupt/poisoned stored score
    (non-numeric expectancy, unknown tier) reads as no score, never
    as a candidate."""
    if not isinstance(raw, dict):
        return None
    tier = raw.get("tier")
    if tier not in _SCORE_TIERS:
        return None
    out: dict[str, Any] = {"tier": tier}
    for key in _SCORE_NUM_KEYS:
        val = _f(raw.get(key))
        if val is not None:
            out[key] = val
    return out


def _normalize(raw: Any) -> list[dict[str, Any]]:
    rows = raw.get("wallets") if isinstance(raw, dict) else None
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    if isinstance(rows, list):
        for r in rows:
            if not isinstance(r, dict):
                continue
            addr = _valid_wallet(r.get("address"))
            if addr is None or addr in seen:
                continue
            seen.add(addr)
            label = str(r.get("label") or "")[:_LABEL_MAX_LEN]
            out.append({
                "address": addr,
                "label": label,
                "added_at": _f(r.get("added_at")),
                "last_score": _sanitize_score(r.get("last_score")),
                "last_scored_at": _f(r.get("last_scored_at")),
                "last_attempt_at": _f(r.get("last_attempt_at")),
                "last_error": str(r.get("last_error") or "")[:120] or None,
            })
    return out[:MAX_WATCH_WALLETS]


def _read_wallets(state_path: str | Path | None = None) -> list[dict[str, Any]]:
    try:
        loaded = json.loads(_state_path(state_path).read_text(encoding="utf-8"))
    except Exception:
        loaded = None
    return _normalize(loaded)


def _write_wallets(wallets: list[dict[str, Any]],
                   state_path: str | Path | None = None) -> None:
    path = _state_path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps({"wallets": wallets}, indent=2), encoding="utf-8")
    tmp.replace(path)


def list_wallets(state_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Current watchlist rows (with last scores). Never raises."""
    with _LOCK:
        return _read_wallets(state_path)


def add_wallet(address: Any, label: Any = "", *,
               state_path: str | Path | None = None,
               now: float | None = None) -> dict[str, Any]:
    """Add a wallet (idempotent). Raises ValueError on bad input."""
    addr = _valid_wallet(address)
    if addr is None:
        raise ValueError("invalid_solana_address")
    clean_label = str(label or "").strip()[:_LABEL_MAX_LEN]
    with _LOCK:
        wallets = _read_wallets(state_path)
        for row in wallets:
            if row["address"] == addr:
                if clean_label and clean_label != row.get("label"):
                    row["label"] = clean_label
                    _write_wallets(wallets, state_path)
                return row
        if len(wallets) >= MAX_WATCH_WALLETS:
            raise ValueError("watchlist_full")
        row = {"address": addr, "label": clean_label,
               "added_at": float(now if now is not None else time.time()),
               "last_score": None, "last_scored_at": None,
               "last_attempt_at": None, "last_error": None}
        wallets.append(row)
        _write_wallets(wallets, state_path)
        return row


def remove_wallet(address: Any, *,
                  state_path: str | Path | None = None) -> bool:
    addr = _valid_wallet(address)
    if addr is None:
        return False
    with _LOCK:
        wallets = _read_wallets(state_path)
        kept = [w for w in wallets if w["address"] != addr]
        if len(kept) == len(wallets):
            return False
        _write_wallets(kept, state_path)
        return True


def _save_score_locked(wallets, address, score, error, now, state_path):
    """Mutate + persist one wallet's score; return (prev_tier, new_tier).

    Hardening: a wallet removed while its fetch was in flight is not
    resurrected and reports (None, None) so no tier-change journal
    fires for a wallet the owner just dropped. Every attempt stamps
    last_attempt_at so the 900s cadence throttles failures too —
    a Helius outage must not turn the research pass into a retry
    loop writing the store every minute.
    """
    for row in wallets:
        if row["address"] == address:
            prev = row.get("last_score") or {}
            prev_tier = prev.get("tier") if isinstance(prev, dict) else None
            row["last_attempt_at"] = float(now)
            if score is not None:
                row["last_score"] = score
                row["last_scored_at"] = float(now)
                row["last_error"] = None
            else:
                row["last_error"] = str(error or "fetch_failed")[:120]
            break
    else:
        return None, None
    _write_wallets(wallets, state_path)
    new_tier = (score or {}).get("tier") if score else prev_tier
    return prev_tier, new_tier


# ------------------------------------------------------------------ #
# Fetch/score/signals (Helius, fail-soft; injectable for tests)
# ------------------------------------------------------------------ #

def _default_fetch(wallet: str, limit: int):
    from s3ntinel.modes.sniper.devwatch import fetch_wallet_transactions
    # Shorter than devwatch's 8s default: scoring/signals run inside
    # the worker cycle and must degrade fast, never stall it.
    return fetch_wallet_transactions(wallet, limit=limit, timeout=6)


def refresh_wallet_scores(
    now: float | None = None,
    *,
    fetch_fn: Callable[[str, int], tuple[list, str]] | None = None,
    journal_obj: Any = None,
    state_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Score every due watchlist wallet (900s cadence). Journals a
    SMARTMONEY_WALLET_SCORED row only on tier change/first score.
    Inert without wallets or without a Helius key (fetch errors keep
    the previous score and record last_error). Returns score rows."""
    now_ts = float(now if now is not None else time.time())
    fetch = fetch_fn or _default_fetch
    results: list[dict[str, Any]] = []
    with _LOCK:
        wallets = _read_wallets(state_path)

    def _attempted_at(row):
        att = row.get("last_attempt_at")
        if att is None:
            att = row.get("last_scored_at")
        return float(att) if att is not None else None

    # Bounded work per call (hardening): due wallets oldest-first,
    # at most MAX_REFRESH_PER_CALL fetches — the rest next pass.
    due = [r for r in wallets
           if _attempted_at(r) is None
           or now_ts - _attempted_at(r) >= SCORE_REFRESH_SECONDS]
    due.sort(key=lambda r: (_attempted_at(r) is not None, _attempted_at(r) or 0.0))
    for row in due[:MAX_REFRESH_PER_CALL]:
        addr = row["address"]
        try:
            txs, error = fetch(addr, SCORE_FETCH_LIMIT)
        except Exception as e:  # fetcher contract is never-raise; belt+braces
            txs, error = [], type(e).__name__
        if error:
            with _LOCK:
                wallets_now = _read_wallets(state_path)
                _save_score_locked(wallets_now, addr, None, error, now_ts, state_path)
            results.append({"address": addr, "error": error})
            continue
        events = extract_wallet_events(txs, addr)
        score = score_wallet_events(events)
        with _LOCK:
            wallets_now = _read_wallets(state_path)
            prev_tier, new_tier = _save_score_locked(
                wallets_now, addr, score, None, now_ts, state_path)
        results.append({"address": addr, "score": score})
        if journal_obj is not None and prev_tier != new_tier:
            try:
                journal_obj.log("SMARTMONEY_WALLET_SCORED", {
                    "wallet": addr, "label": row.get("label") or None,
                    "from_tier": prev_tier, "to_tier": new_tier,
                    "closed_trades": score["closed_trades"],
                    "expectancy_sol": score["expectancy_sol"],
                    "adjusted_expectancy_sol": score["adjusted_expectancy_sol"],
                    "dead_bag_cost_sol": score["dead_bag_cost_sol"],
                })
            except Exception:
                pass  # journaling is evidence, never the score path
    return results


def candidate_wallets(state_path: str | Path | None = None,
                      now: float | None = None) -> list[dict[str, Any]]:
    """Watchlist rows whose last score tier is `candidate`.

    With `now` given, scores older than MAX_CANDIDATE_SCORE_AGE stop
    signaling (hardening): a wallet scored candidate weeks ago whose
    refreshes have been failing must not keep mirroring buys on
    stale evidence.
    """
    out = []
    for w in list_wallets(state_path):
        score = w.get("last_score")
        if not isinstance(score, dict) or score.get("tier") != TIER_CANDIDATE:
            continue
        if now is not None:
            scored_at = _f(w.get("last_scored_at"))
            if scored_at is None or float(now) - scored_at > MAX_CANDIDATE_SCORE_AGE_SECONDS:
                continue
        out.append(w)
    return out


_SIGNAL_CACHE: dict[str, Any] = {"at": None, "key": None, "signals": {}}
_SIGNAL_CACHE_LOCK = threading.Lock()


def recent_buy_signals(
    now: float | None = None,
    *,
    fetch_fn: Callable[[str, int], tuple[list, str]] | None = None,
    state_path: str | Path | None = None,
    window_seconds: float = BUY_SIGNAL_WINDOW_SECONDS,
) -> dict[str, dict[str, Any]]:
    """Recent buys by candidate-tier wallets: mint -> signal dict.

    Mints only surface when the wallet's last score is `candidate`
    (adjusted expectancy > 0 over >= MIN_CLOSED_TRADES round trips,
    dead bags counted as losses). Fail-soft per wallet: a fetch
    error simply yields no signal from that wallet this pass.
    """
    now_ts = float(now if now is not None else time.time())
    fetch = fetch_fn or _default_fetch
    candidates = candidate_wallets(state_path, now=now_ts)
    # Hardening: signal fetches are cached for SIGNAL_CACHE_SECONDS
    # per (store, candidate set, window). The research pass runs
    # every ~60s; without this it would refetch every candidate's
    # history every minute, burning Helius credits for buys that
    # cannot be younger than one pass interval anyway.
    cache_key = (str(_state_path(state_path)),
                 tuple(sorted(w["address"] for w in candidates)),
                 float(window_seconds))
    with _SIGNAL_CACHE_LOCK:
        if (_SIGNAL_CACHE["key"] == cache_key
                and _SIGNAL_CACHE["at"] is not None
                and now_ts - float(_SIGNAL_CACHE["at"]) < SIGNAL_CACHE_SECONDS):
            return dict(_SIGNAL_CACHE["signals"])
    signals: dict[str, dict[str, Any]] = {}
    for row in candidates:
        addr = row["address"]
        try:
            txs, error = fetch(addr, SIGNAL_FETCH_LIMIT)
        except Exception:
            continue
        if error:
            continue
        score = row.get("last_score") or {}
        for e in extract_wallet_events(txs, addr):
            if e["side"] != "buy" or e.get("sol") is None:
                continue
            if now_ts - float(e["ts"]) > float(window_seconds):
                continue
            prev = signals.get(e["mint"])
            if prev is None or float(e["ts"]) > prev["ts"]:
                signals[e["mint"]] = {
                    "wallet": addr,
                    "ts": float(e["ts"]),
                    "sol_spent": float(e["sol"]),
                    "expectancy_sol": score.get("expectancy_sol"),
                    "adjusted_expectancy_sol": score.get("adjusted_expectancy_sol"),
                }
    with _SIGNAL_CACHE_LOCK:
        _SIGNAL_CACHE.update({"at": now_ts, "key": cache_key,
                              "signals": dict(signals)})
    return signals
