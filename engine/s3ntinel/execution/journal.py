from __future__ import annotations
import json
import math
from pathlib import Path
from typing import Any
from s3ntinel.config import settings
from s3ntinel.core.evidence import now_iso
from s3ntinel.execution.mode import get_effective_mode
from s3ntinel.execution.operating_mode import get_operating_mode
from s3ntinel.execution.season import season_stamp


def summarize_journal(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Expectancy-first summary over POSITION_CLOSED journal entries (M3).

    Pure function over parsed journal rows. Win rate is reported but never
    headlined: expectancy (mean pnl/trade) and asymmetric avg win/loss are
    the decision metrics (USER_INTENT §2.18). Season-stamped rows
    (Training Season evidence, B2), shadow-stamped rows
    (Research Plane evidence, C3) and futures-paper rows (D1) are
    excluded — see season.py / research.py / futures.py.
    Drawdown is reported in USD
    peak-to-trough on the cumulative-pnl curve — no invented % base.
    """
    pnls: list[float] = []
    pnl_rs: list[float] = []
    for e in entries:
        if e.get("season") or e.get("shadow_sleeve") or e.get("futures_paper"):
            continue  # season/shadow/futures evidence never pollutes trading stats
        if e.get("event") != "POSITION_CLOSED":
            continue
        data = e.get("data") or {}
        pnl = data.get("pnl_usd")
        if isinstance(pnl, (int, float)):
            pnls.append(float(pnl))
        pnl_r = data.get("pnl_r")
        if isinstance(pnl_r, (int, float)):
            pnl_rs.append(float(pnl_r))

    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    total = len(pnls)

    streak = longest = 0
    for p in pnls:
        if p <= 0:
            streak += 1
            longest = max(longest, streak)
        else:
            streak = 0

    cum = peak = max_dd_usd = 0.0
    for p in pnls:
        cum += p
        peak = max(peak, cum)
        max_dd_usd = max(max_dd_usd, peak - cum)

    def _mean(xs: list[float]) -> float:
        return sum(xs) / len(xs) if xs else 0.0

    return {
        "closed_trades": total,
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate_pct": round((len(wins) / total * 100.0) if total else 0.0, 1),
        "avg_win_usd": round(_mean(wins), 2),
        "avg_loss_usd": round(_mean(losses), 2),
        "expectancy_usd": round(_mean(pnls), 2),
        "expectancy_r": round(_mean(pnl_rs), 3),
        "total_pnl_usd": round(sum(pnls), 2),
        "max_drawdown_usd": round(max_dd_usd, 2),
        "longest_losing_streak": longest,
    }


def merge_journal_summary(base: dict[str, Any], entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge the UI-1 ``{logs, summary, equity_curve}`` parts into base.

    POSITION_CLOSED rows drive the stats. MOONBAG_EXITED rows (meme gate
    exits) are NOT POSITION_CLOSED, so their net_profit_usd is credited
    into expectancy/total separately as ``meme_closed_trades`` /
    ``meme_pnl_usd`` — never silently dropped, never double-counted with
    the majors expectancy. The equity curve is cumulative closed-trade
    PnL in journal order (majors + meme), so the chart matches the stats.
    """
    meme_pnls = []
    curve = []
    cum = 0.0
    for e in entries:
        if not isinstance(e, dict):
            continue
        if e.get("season") or e.get("shadow_sleeve") or e.get("futures_paper"):
            continue  # season/shadow/futures evidence excluded from wallet/gate stats
        ev = e.get("event")
        data = e.get("data") or {}
        if ev == "POSITION_CLOSED" and isinstance(data.get("pnl_usd"), (int, float)):
            cum += float(data["pnl_usd"])
            curve.append({"t": e.get("timestamp"), "cum_pnl_usd": round(cum, 2)})
        elif ev == "MOONBAG_EXITED" and isinstance(data.get("net_profit_usd"), (int, float)):
            pnl = float(data["net_profit_usd"])
            meme_pnls.append(pnl)
            cum += pnl
            curve.append({"t": e.get("timestamp"), "cum_pnl_usd": round(cum, 2)})
    base = dict(base)
    base["meme_closed_trades"] = len(meme_pnls)
    base["meme_pnl_usd"] = round(sum(meme_pnls), 2)
    if meme_pnls:
        base["meme_expectancy_usd"] = round(sum(meme_pnls) / len(meme_pnls), 2)
    base["equity_curve"] = curve
    return base


def _finite_num(v: Any) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


# Close-event -> history kind. Every lane that closes a paper trade
# journals exactly one of these; the dashboard Journal previously
# showed them only as raw stream rows (and its headline totals
# silently counted majors+meme only).
_HISTORY_KINDS = {
    "POSITION_CLOSED": "majors",
    "MOONBAG_EXITED": "meme",
    "LISTING_EXITED": "listing",
    "FUTURES_CLOSED": "futures",
    "SHADOW_EXITED": "shadow",
}


def build_trade_history(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Unified closed-trade history across every lane (owner UX ask:
    'history of all trades taken by the bot in all modes').

    Pure normalization over journal rows, chronological in/out.
    Rows whose PnL is missing/non-finite are skipped, never zeroed.
    Legacy rows missing newer fields (e.g. pre-fix MOONBAG_EXITED
    without symbol) degrade to a labelled fallback, never dropped
    when the PnL itself is real. Season/shadow stamps ride along
    as flags — evidence rows are included here (this is a history
    record, not a performance gate) and marked as such.
    """
    trades: list[dict[str, Any]] = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        kind = _HISTORY_KINDS.get(e.get("event") or "")
        if kind is None:
            continue
        d = e.get("data") or {}
        if not isinstance(d, dict):
            continue
        if kind == "majors":
            pnl = _finite_num(d.get("pnl_usd"))
            symbol = d.get("symbol") or "?"
            side = d.get("side")
            entry_p, exit_p = d.get("entry_price"), d.get("exit_price")
            reason = d.get("exit_reason")
        elif kind == "meme":
            pnl = _finite_num(d.get("net_profit_usd"))
            symbol = d.get("symbol") or d.get("token") or "Meme trade"
            side = None
            entry_p = d.get("entry_price_usd") or d.get("entry_price")
            exit_p = d.get("exit_price_usd")
            reason = d.get("exit_reason") or "trailing stop"
        elif kind == "listing":
            pnl = _finite_num(d.get("pnl_usd"))
            symbol = d.get("symbol") or d.get("candidate_id") or "Listing"
            side = None
            entry_p = None
            exit_p = d.get("exit_price_raw")
            reason = d.get("exit_reason")
        elif kind == "futures":
            pnl = _finite_num(d.get("net_pnl_usd"))
            symbol = d.get("instrument") or "?"
            side = d.get("side")
            entry_p, exit_p = d.get("entry_price"), d.get("close_price")
            reason = d.get("reason")
        else:  # shadow
            pnl = _finite_num(d.get("net_profit_usd"))
            symbol = d.get("token") or d.get("symbol") or "Shadow trade"
            side = None
            entry_p = d.get("entry_price_usd")
            exit_p = d.get("exit_price_usd")
            reason = d.get("exit_reason")
        if pnl is None:
            continue
        row = {
            "kind": kind,
            "symbol": symbol,
            "side": side,
            "pnl_usd": round(pnl, 2),
            "entry_price": _finite_num(entry_p),
            "exit_price": _finite_num(exit_p),
            "size_usd": _finite_num(d.get("size_usd")),
            "reason": reason,
            "closed_at": e.get("timestamp"),
            "season": bool(e.get("season")),
            "venue": d.get("venue"),
        }
        if row["size_usd"] is None:
            row["size_usd"] = (_finite_num(d.get("amount_usd"))
                               or _finite_num(d.get("stake_usd")))
        if kind == "futures":
            row["fees_usd"] = _finite_num(d.get("fees_usd"))
            row["funding_usd"] = _finite_num(d.get("funding_usd"))
            row["liquidation"] = bool(d.get("liquidation"))
            row["leverage"] = _finite_num(d.get("leverage"))
            row["margin_usd"] = _finite_num(d.get("margin_usd"))
            row["notional_usd"] = _finite_num(d.get("notional_usd"))
        if kind == "shadow":
            row["sleeve"] = d.get("shadow_sleeve") or d.get("detector")
        trades.append(row)
    aggregates: dict[str, Any] = {}
    for t in trades:
        agg = aggregates.setdefault(
            t["kind"], {"count": 0, "net_pnl_usd": 0.0})
        agg["count"] += 1
        agg["net_pnl_usd"] = round(agg["net_pnl_usd"] + t["pnl_usd"], 2)
    for agg in aggregates.values():
        agg["avg_pnl_usd"] = (round(agg["net_pnl_usd"] / agg["count"], 2)
                              if agg["count"] else 0.0)
    return {
        "trades": trades,
        "aggregates": aggregates,
        "total_trades": len(trades),
        "total_net_pnl_usd": round(sum(t["pnl_usd"] for t in trades), 2),
    }


class ExecutionJournal:
    def __init__(self, log_path: Path | None = None):
        self.path = log_path or (settings.output_dir / "journal.jsonl")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, event_type: str, data: dict[str, Any]) -> None:
        # Mode is stamped by the journal from the effective mode (docs §9.1):
        # strictly "paper" | "live", never caller-supplied. Rows written
        # before this field existed are implicitly paper (no backfill).
        try:
            mode = get_effective_mode()
        except Exception:
            mode = "paper"
        # M4: stamp the autonomy level in force too, so every audited
        # event records who was allowed to transact (engine vs human).
        try:
            operating_mode = get_operating_mode()
        except Exception:
            operating_mode = "copilot"
        try:
            _stamp = season_stamp()
        except Exception:
            _stamp = {"season": False, "season_day": None}
        entry = {
            "timestamp": now_iso(),
            "event": event_type,
            "mode": mode,
            "operating_mode": operating_mode,
            "season": bool(_stamp.get("season")),
            "season_day": _stamp.get("season_day"),
            # Research Plane stamp (C3): hoisted top-level like
            # `season` so wallet/gate/Reflection exclusions stay
            # one-key checks. Shadow evidence never counts as
            # governed-lane performance.
            "shadow_sleeve": (data.get("shadow_sleeve")
                              if isinstance(data, dict) else None),
            # Futures paper stamp (D1): hoisted top-level like
            # `season`/`shadow_sleeve` so wallet/gate/Reflection
            # exclusions stay one-key checks. Futures paper
            # performance never counts as spot-lane performance.
            "futures_paper": bool(data.get("futures_paper"))
            if isinstance(data, dict) else False,
            "data": data,
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def summary(self, max_entries: int = 5000) -> dict[str, Any]:
        """Expectancy-first summary over the most recent journal entries."""
        if not self.path.exists():
            return summarize_journal([])
        entries: list[dict[str, Any]] = []
        lines = self.path.read_text(encoding="utf-8", errors="ignore").splitlines()[-max_entries:]
        for line in lines:
            try:
                entries.append(json.loads(line))
            except Exception:
                continue  # tolerate corrupt/partial trailing lines
        return summarize_journal(entries)
