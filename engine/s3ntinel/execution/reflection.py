"""Reflection Report v1 — deterministic per-trade postmortems (Phase A2).

TRADING_AI_VISION §4 Layer 1 / §14 A2: every closed trade gets a
structured postmortem derived ONLY from journal events
(POSITION_OPENED pairs with its POSITION_CLOSED; SIGNAL_PREPARED rows
counted inside the hold window). Every number traces to a recorded
row; missing fields stay None and render as unknown — never invented
(real-data law). No LLM lives in this layer: any future narration
must be labelled commentary over these facts (§11 authorship law).

Pure functions over parsed journal entries — fully offline-testable.
"""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

from s3ntinel.execution.case_memory import attach_similar_cases
from s3ntinel.execution.journal import merge_journal_summary, summarize_journal


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def _pick(*vals: Any) -> float | None:
    for v in vals:
        n = _num(v)
        if n is not None:
            return n
    return None


def _ts(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def build_postmortems(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pair each POSITION_CLOSED with the oldest unmatched
    POSITION_OPENED for the same symbol (FIFO). Orphan closes (journal
    rotated) still produce a postmortem from the close row alone."""
    opens: dict[str, deque] = defaultdict(deque)
    prepared: list[tuple[datetime | None, str]] = []
    posts: list[dict[str, Any]] = []

    for e in entries:
        if not isinstance(e, dict):
            continue
        if e.get("season") or e.get("shadow_sleeve") or e.get("futures_paper"):
            continue  # Season (B2) + shadow (C3) + futures paper (D1) — own evidence, not Reflection
        ev = e.get("event")
        data = e.get("data") or {}
        if not isinstance(data, dict):
            data = {}
        sym = str(data.get("symbol") or "")
        if ev == "POSITION_OPENED" and sym:
            opens[sym].append(e)
        elif ev == "SIGNAL_PREPARED" and sym:
            prepared.append((_ts(e.get("timestamp")), sym))
        elif ev == "POSITION_CLOSED":
            opened = opens[sym].popleft() if sym and opens[sym] else None
            odata = (opened or {}).get("data") or {}
            if not isinstance(odata, dict):
                odata = {}
            opened_ts = _ts((opened or {}).get("timestamp"))
            closed_ts = _ts(e.get("timestamp"))
            pnl = _num(data.get("pnl_usd"))
            risk = _pick(odata.get("risk_usd"), data.get("risk_usd"))
            pnl_r = _num(data.get("pnl_r"))
            if pnl_r is None and pnl is not None and risk:
                pnl_r = round(pnl / risk, 2)
            signals = None
            if opened_ts and closed_ts:
                signals = sum(
                    1 for ts, s in prepared
                    if s == sym and ts is not None and opened_ts <= ts <= closed_ts
                )
            posts.append({
                "symbol": sym or "—",
                "side": data.get("side") or odata.get("side"),
                "entry_price": _pick(data.get("entry_price"), odata.get("entry_price")),
                "exit_price": _num(data.get("exit_price")),
                "stop_at_entry": _num(odata.get("current_stop")),
                "size_usd": _pick(odata.get("size_usd"), data.get("size_usd")),
                "risk_usd": risk,
                "pnl_usd": pnl,
                "pnl_r": pnl_r,
                "exit_reason": data.get("exit_reason"),
                "opened_at": (opened or {}).get("timestamp"),
                "closed_at": e.get("timestamp"),
                "hold_seconds": (
                    int((closed_ts - opened_ts).total_seconds())
                    if opened_ts and closed_ts else None
                ),
                "operating_mode": odata.get("operating_mode"),
                "execution_mode": odata.get("execution_mode"),
                "signals_prepared_during_hold": signals,
            })
    return posts


def _fmt_usd(v: Any) -> str:
    n = _num(v)
    if n is None:
        return "—"
    return ("+$" if n >= 0 else "-$") + f"{abs(n):,.2f}"


def _fmt_r(v: Any) -> str:
    n = _num(v)
    return f"{n:+.2f}R" if n is not None else "—"


def build_report(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Full Reflection Report v1 payload: expectancy-first summary
    (reusing the M3 journal math), postmortem breakdowns, and a
    deterministic weekly digest computed from the same facts."""
    posts = build_postmortems(entries)
    # Cited case memory (§12 #2): newest similar setups per postmortem.
    attach_similar_cases(posts)
    base = merge_journal_summary(summarize_journal(entries), entries)

    exit_counts: Counter = Counter(p["exit_reason"] or "unknown" for p in posts)
    exit_pnl: dict[str, float] = defaultdict(float)
    sym_trades: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in posts:
        if p["pnl_usd"] is not None:
            exit_pnl[p["exit_reason"] or "unknown"] += p["pnl_usd"]
        sym_trades[p["symbol"]].append(p)
    by_exit = [
        {"reason": r, "trades": c, "total_pnl_usd": round(exit_pnl.get(r, 0.0), 2)}
        for r, c in exit_counts.most_common()
    ]

    def _exp_r(rows: list[dict[str, Any]]) -> float | None:
        rs = [p["pnl_r"] for p in rows if p["pnl_r"] is not None]
        return round(sum(rs) / len(rs), 3) if rs else None

    by_symbol = sorted(
        (
            {
                "symbol": s,
                "trades": len(rows),
                "expectancy_usd": round(
                    sum(p["pnl_usd"] for p in rows if p["pnl_usd"] is not None)
                    / max(1, sum(1 for p in rows if p["pnl_usd"] is not None)), 2),
                "expectancy_r": _exp_r(rows),
            }
            for s, rows in sym_trades.items()
        ),
        key=lambda r: (-r["trades"], r["symbol"]),
    )

    with_r = [p for p in posts if p["pnl_r"] is not None]
    def _trade_ref(p: dict[str, Any] | None) -> dict[str, Any] | None:
        if p is None:
            return None
        return {"symbol": p["symbol"], "side": p["side"],
                "pnl_r": p["pnl_r"], "pnl_usd": p["pnl_usd"],
                "exit_reason": p["exit_reason"]}
    best = _trade_ref(max(with_r, key=lambda p: p["pnl_r"]) if with_r else None)
    worst = _trade_ref(min(with_r, key=lambda p: p["pnl_r"]) if with_r else None)

    # Weekly digest: last 7 days of journal activity (anchored to the
    # newest close, so it stays deterministic over a fixed journal).
    closed_ts = [t for t in (_ts(p["closed_at"]) for p in posts) if t is not None]
    if closed_ts:
        end = max(closed_ts)
        start = end - timedelta(days=7)
        week = [p for p in posts
                if (t := _ts(p["closed_at"])) is not None and start <= t <= end]
    else:
        end = start = None
        week = []
    week_pnls = [p["pnl_usd"] for p in week if p["pnl_usd"] is not None]
    week_exit = Counter(p["exit_reason"] or "unknown" for p in week)
    weekly = {
        "window_start": start.isoformat() if start else None,
        "window_end": end.isoformat() if end else None,
        "trades": len(week),
        "expectancy_usd": round(sum(week_pnls) / len(week_pnls), 2) if week_pnls else None,
        "expectancy_r": _exp_r(week),
        "total_pnl_usd": round(sum(week_pnls), 2),
        "dominant_exit_reason": week_exit.most_common(1)[0][0] if week_exit else None,
    }

    if not posts:
        digest = [
            "No closed trades in the journal yet — reflection builds itself "
            "from real closes, never seeded.",
        ]
    else:
        digest = [
            f"{base['closed_trades']} closed paper trades · expectancy "
            f"{_fmt_usd(base['expectancy_usd'])}/trade "
            f"({_fmt_r(base.get('expectancy_r'))} avg) · total "
            f"{_fmt_usd(base['total_pnl_usd'])}",
        ]
        if best and worst:
            digest.append(
                f"Best: {best['symbol']} {_fmt_r(best['pnl_r'])} "
                f"({_fmt_usd(best['pnl_usd'])}) · Worst: {worst['symbol']} "
                f"{_fmt_r(worst['pnl_r'])} ({_fmt_usd(worst['pnl_usd'])})"
            )
        if by_exit:
            digest.append("Exits: " + ", ".join(
                f"{r['reason'].replace('_', ' ')} ×{r['trades']}" for r in by_exit))
        if base.get("longest_losing_streak"):
            digest.append(
                f"Longest losing streak: {base['longest_losing_streak']} — "
                "expectancy, not win rate, is the metric that counts."
            )
        if weekly["trades"]:
            digest.append(
                f"Last 7 days of activity: {weekly['trades']} closed · "
                f"expectancy {_fmt_usd(weekly['expectancy_usd'])}/trade"
            )
        else:
            digest.append("No closes in the last 7 days of journal activity.")
        if base.get("meme_closed_trades"):
            digest.append(
                f"Meme lane (separate ledger): {base['meme_closed_trades']} closed · "
                f"{_fmt_usd(base['meme_pnl_usd'])} total."
            )
        digest.append(
            "Every number is computed deterministically from journal events — "
            "nothing here is estimated."
        )

    summary = {
        k: base.get(k)
        for k in (
            "closed_trades", "winning_trades", "losing_trades", "win_rate_pct",
            "avg_win_usd", "avg_loss_usd", "expectancy_usd", "expectancy_r",
            "total_pnl_usd", "max_drawdown_usd", "longest_losing_streak",
            "meme_closed_trades", "meme_pnl_usd", "meme_expectancy_usd",
        )
    }
    return {
        "available": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "engine journal (POSITION_OPENED / CLOSED + SIGNAL_PREPARED rows)",
        "summary": summary,
        "weekly_digest": weekly,
        "digest_lines": digest,
        "by_exit_reason": by_exit,
        "by_symbol": by_symbol,
        "best_trade": best,
        "worst_trade": worst,
        "postmortems": list(reversed(posts))[:50],
    }
