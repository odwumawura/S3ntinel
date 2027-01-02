"""Meme gate tracker (M5): shakedown + paper-evidence gate, from the journal.

Owner law (USER_INTENT §2.24): memes are paper-first. Before any
micro-live pilot can even be *proposed* the bot needs, in order:

1. a **7-day mechanics shakedown** (approval flow, moonbag 2x sale and
   trailing exit all exercised end-to-end), then
2. a **14–30 day clean-paper window** with **50–100 closed paper trades**
   at **positive expectancy after costs** (paper slippage/fees modelled),
   and
3. a **separate written owner approval** (§2.5) — the pilot stays
   blocked regardless of numbers until the owner says otherwise.

This module is instrumentation only: it reads the journal and reports.
It enables nothing. There is no live path to switch on (no adapter
exists), and this report says so on every run.

**Epoch rule (why old trades don't count):** the clock starts at the
first approval-token-era snipe (`MOONBAG_SNIPE_OPENED` with
`approval_source=USER_APPROVAL_TOKEN`, i.e. the M4 two-step flow with
M3 haircut accounting). Earlier journal history (e.g. the Dec-2026
manual test entries with pre-haircut accounting) never starts or feeds
the gate — counting it would flatter expectancy with stale accounting.
The epoch derivation is printed in every report (`epoch_source`).
Excluded-lane rows (season/shadow/futures stamps — the journal
auto-stamps season on every row during a Training Season) neither
start the epoch nor count in the window: one exclusion rule for
both, so excluded time can never credit gate days.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from s3ntinel.config import settings

SHAKEDOWN_DAYS = 7
GATE_MIN_DAYS = 14
GATE_MIN_CLOSED_TRADES = 50
GATE_TRADE_RANGE = (50, 100)

PILOT_BLOCKED_REASON = (
    "Micro-live meme pilot is BLOCKED until gate criteria are met "
    "(7d shakedown + 14-30d clean paper + 50-100 closed trades + positive "
    "expectancy after costs) AND separate written owner approval is "
    "granted (USER_INTENT §2.5/§2.24). M5 is instrumentation only."
)

SECONDS_PER_DAY = 86400.0


def _parse_ts(value: Any) -> float | None:
    """Journal timestamps are ISO-8601 UTC strings; tolerate epoch floats."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        f = float(value)
        return f if math.isfinite(f) else None
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except Exception:
            return None
    return None


def _is_number(value: Any) -> bool:
    # Finite only (strict journal discipline): an inf/nan PnL from a
    # corrupt row must never enter expectancy or flatter the gate.
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(float(value)))


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def build_meme_gate_report(entries: list[dict[str, Any]], *, now: float | None = None) -> dict[str, Any]:
    """Pure gate report over parsed journal entries (testable, no I/O)."""
    now_ts = float(now if now is not None else time.time())

    stamped: list[tuple[float, dict[str, Any]]] = []
    unparseable = 0
    for entry in entries:
        if not isinstance(entry, dict):
            unparseable += 1
            continue
        ts = _parse_ts(entry.get("timestamp"))
        if ts is None:
            unparseable += 1
            continue
        stamped.append((ts, entry))
    stamped.sort(key=lambda item: item[0])

    # Epoch rows obey the SAME exclusions as the counting window
    # below: the journal auto-stamps season=true on every row during
    # a Training Season (including dashboard opens), and excluded-lane
    # evidence must neither start the clock nor credit gate days.
    epoch_ts: float | None = None
    for ts, entry in stamped:
        if entry.get("season") or entry.get("shadow_sleeve") \
                or entry.get("futures_paper"):
            continue
        if entry.get("event") == "MOONBAG_SNIPE_OPENED":
            if (entry.get("data") or {}).get("approval_source") == "USER_APPROVAL_TOKEN":
                epoch_ts = ts
                break

    base: dict[str, Any] = {
        "generated_at": datetime.fromtimestamp(now_ts, tz=timezone.utc).isoformat(),
        "gate": "meme_paper",
        "intent": "USER_INTENT §2.24 (7d shakedown, then 14-30d + 50-100 trades + positive expectancy after costs)",
        "epoch": None,
        "epoch_source": "none: no approval-token-era snipe in journal yet",
        "days_since_epoch": 0.0,
        "shakedown_days_required": SHAKEDOWN_DAYS,
        "shakedown_complete": False,
        "gate_days_elapsed": 0.0,
        "gate_days_required": GATE_MIN_DAYS,
        "counters": {
            "approvals_granted": 0,
            "paper_trades_opened": 0,
            "moonbag_half_sales": 0,
            "closed_trades": 0,
            "closes_with_pnl": 0,
            "closes_without_pnl": 0,
        },
        "expectancy": {
            "closed_trades_with_pnl": 0,
            "expectancy_usd": 0.0,
            "total_pnl_usd": 0.0,
            "avg_win_usd": 0.0,
            "avg_loss_usd": 0.0,
            "winning_trades": 0,
            "losing_trades": 0,
        },
        "checklist": {
            "approval_flow_exercised": False,
            "moonbag_2x_sale_fired": False,
            "exit_management_exercised": False,
            "exit_pnl_recorded": False,
        },
        "shakedown_checklist_complete": False,
        "criteria": {
            "gate_days_ok": False,
            "closed_trades_ok": False,
            "expectancy_ok": False,
            "all_met": False,
        },
        "blockers": [],
        "pilot": {"blocked": True, "reason": PILOT_BLOCKED_REASON},
        "journal": {"entries_scanned": len(entries), "excluded_unparseable_timestamp": unparseable},
    }

    if epoch_ts is None:
        base["phase"] = "NOT_STARTED"
        base["blockers"] = [
            "Gate clock not started: execute the first dashboard-approved paper snipe "
            "(POST /api/sniper/approve -> /api/sniper/execute) to start the 7-day shakedown."
        ]
        return base

    # Season evidence (B2, tagged season=true), Research Plane
    # shadow evidence (C3, tagged shadow_sleeve) and futures paper
    # evidence (D1, tagged futures_paper) never count toward
    # the human-approved meme gate — approvals/opens/exits alike.
    window = [(ts, e) for ts, e in stamped
              if ts >= epoch_ts and not e.get("season")
              and not e.get("shadow_sleeve") and not e.get("futures_paper")]
    approvals = sum(1 for _, e in window if e.get("event") == "MEME_APPROVAL_GRANTED")
    opens = sum(1 for _, e in window if e.get("event") == "MOONBAG_SNIPE_OPENED")
    half_sales = sum(1 for _, e in window if e.get("event") == "MOONBAG_CAPITAL_RECOVERED")
    exits = [e for _, e in window if e.get("event") == "MOONBAG_EXITED"]
    pnls = [float((e.get("data") or {}).get("net_profit_usd"))
            for e in exits if _is_number((e.get("data") or {}).get("net_profit_usd"))]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]

    days_since_epoch = max(0.0, (now_ts - epoch_ts) / SECONDS_PER_DAY)
    shakedown_complete = days_since_epoch >= SHAKEDOWN_DAYS
    gate_days = max(0.0, days_since_epoch - SHAKEDOWN_DAYS) if shakedown_complete else 0.0

    checklist = {
        # A counted open is itself proof of the full flow: execute
        # burns a single-use token minted by MEME_APPROVAL_GRANTED,
        # which is journaled BEFORE the open (pre-epoch) and so is
        # outside the counting window by construction.
        "approval_flow_exercised": opens >= 1,
        "moonbag_2x_sale_fired": half_sales >= 1,
        "exit_management_exercised": len(exits) >= 1,
        # Every recorded exit carries a numeric PnL (fails if any close
        # was journalled without one — that trade must not count).
        "exit_pnl_recorded": len(exits) >= 1 and len(pnls) == len(exits),
    }

    expectancy_usd = _mean(pnls)
    criteria = {
        "gate_days_ok": gate_days >= GATE_MIN_DAYS,
        "closed_trades_ok": len(pnls) >= GATE_MIN_CLOSED_TRADES,
        "expectancy_ok": len(pnls) > 0 and expectancy_usd > 0,
    }
    criteria["all_met"] = all(criteria.values())

    if not shakedown_complete:
        phase = "SHAKEDOWN"
    elif criteria["all_met"]:
        phase = "CRITERIA_MET"
    else:
        phase = "GATE_IN_PROGRESS"

    blockers: list[str] = []
    if not checklist["approval_flow_exercised"]:
        blockers.append("Approval flow not yet exercised end-to-end (need MEME_APPROVAL_GRANTED + approved open).")
    if not checklist["moonbag_2x_sale_fired"]:
        blockers.append("Moonbag 2x half-sale not yet fired in the counting window.")
    if not checklist["exit_management_exercised"]:
        blockers.append("No moonbag exit managed yet (trailing-stop close) in the counting window.")
    if phase == "SHAKEDOWN":
        blockers.append(
            f"Shakedown in progress: day {days_since_epoch:.1f} of {SHAKEDOWN_DAYS} required."
        )
    if shakedown_complete and not criteria["gate_days_ok"]:
        blockers.append(
            f"Clean-paper gate time: {gate_days:.1f} of {GATE_MIN_DAYS} required days elapsed."
        )
    if not criteria["closed_trades_ok"]:
        blockers.append(
            f"Closed paper trades with PnL: {len(pnls)} of {GATE_MIN_CLOSED_TRADES} required (target range 50-100)."
        )
    if len(pnls) == 0:
        blockers.append("Expectancy unknown: no closed trades with recorded PnL yet.")
    elif not criteria["expectancy_ok"]:
        blockers.append(
            f"Expectancy after costs is {expectancy_usd:+.4f} USD/trade; must be positive."
        )
    if len(exits) > len(pnls):
        blockers.append(
            f"{len(exits) - len(pnls)} exit(s) journalled without numeric PnL — excluded from expectancy."
        )

    base.update({
        "phase": phase,
        "epoch": datetime.fromtimestamp(epoch_ts, tz=timezone.utc).isoformat(),
        "epoch_source": "first MOONBAG_SNIPE_OPENED with approval_source=USER_APPROVAL_TOKEN",
        "days_since_epoch": round(days_since_epoch, 2),
        "shakedown_complete": shakedown_complete,
        "gate_days_elapsed": round(gate_days, 2),
        "counters": {
            "approvals_granted": approvals,
            "paper_trades_opened": opens,
            "moonbag_half_sales": half_sales,
            "closed_trades": len(exits),
            "closes_with_pnl": len(pnls),
            "closes_without_pnl": len(exits) - len(pnls),
        },
        "expectancy": {
            "closed_trades_with_pnl": len(pnls),
            "expectancy_usd": round(expectancy_usd, 4),
            "total_pnl_usd": round(sum(pnls), 2),
            "avg_win_usd": round(_mean(wins), 4),
            "avg_loss_usd": round(_mean(losses), 4),
            "winning_trades": len(wins),
            "losing_trades": len(losses),
        },
        "checklist": checklist,
        "shakedown_checklist_complete": all(checklist.values()),
        "criteria": criteria,
        "blockers": blockers,
    })
    return base


def read_journal_entries(path: Path | None = None, max_lines: int = 20000) -> tuple[list[dict[str, Any]], int]:
    """Reads parsed journal entries (last ``max_lines``), tolerating
    corrupt/torn lines. Returns ``(entries, corrupt_line_count)``.

    Tail-reads from EOF in blocks: the journal is append-only and
    grows without bound, and this runs on hot endpoints — reading
    the whole file per call just to keep the last N lines wastes
    memory/time proportional to total history. Semantics match the
    whole-file read exactly (last ``max_lines`` lines, corrupt
    lines counted within that slice); ``max_lines <= 0`` yields no
    entries (the old ``[-0:]`` slice trap returned everything).
    """
    journal_path = path or (settings.output_dir / "journal.jsonl")
    try:
        limit = int(max_lines)
    except (TypeError, ValueError):
        return [], 0
    if limit <= 0:
        return [], 0
    try:
        size = journal_path.stat().st_size
        block = 65536
        chunks: list[bytes] = []
        newlines = 0
        pos = size
        with open(journal_path, "rb") as fh:
            while pos > 0 and newlines <= limit:
                step = min(block, pos)
                pos -= step
                fh.seek(pos)
                chunk = fh.read(step)
                chunks.append(chunk)
                newlines += chunk.count(b"\n")
        text = b"".join(reversed(chunks)).decode("utf-8", errors="ignore")
    except OSError:
        return [], 0
    lines = text.splitlines()[-limit:]
    entries: list[dict[str, Any]] = []
    corrupt = 0
    for line in lines:
        if not line.strip():
            continue
        try:
            entries.append(json.loads(line))
        except Exception:
            corrupt += 1  # torn appends happen; count them, never crash
    return entries, corrupt


def get_meme_gate_report(path: Path | None = None) -> dict[str, Any]:
    """Live gate report from the serving process's journal file."""
    entries, corrupt = read_journal_entries(path)
    report = build_meme_gate_report(entries)
    report["journal"]["corrupt_lines"] = corrupt
    return report
