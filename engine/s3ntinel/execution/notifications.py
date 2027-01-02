"""Derived notifications (UI-2): journal events -> inbox items.

No separate producer pipeline: the execution journal is already the
audit record of everything that mattered, so the inbox maps noteworthy
events to {title, body, page} and tracks read-state by id in a small
local file. Ids hash (timestamp, event, journal index) — appending to
the journal never renumbers earlier entries, so read-state stays valid.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from s3ntinel.config import settings

READ_CAP = 1000


def _money(v: Any) -> str:
    try:
        return f"${float(v):,.2f}"
    except (TypeError, ValueError):
        return "—"


def _signed(v: Any) -> str:
    try:
        n = float(v)
    except (TypeError, ValueError):
        return "—"
    return f"{'+' if n > 0 else '−' if n < 0 else ''}${abs(n):,.2f}"


def _signal_prepared(d: dict):
    sym = d.get("symbol", "?")
    return (f"Suggestion ready — {sym} {d.get('side', '')}".strip(),
            f"Entry {_money(d.get('price'))} · stop {_money(d.get('stop_loss'))} · risk {_money(d.get('risk_usd'))}. Open Co-Pilot to decide.",
            "home")


def _position_opened(d: dict):
    return (f"Paper trade opened — {d.get('symbol', '?')}",
            f"{d.get('side', '')} { _money(d.get('size_usd')) } @ {_money(d.get('entry_price'))} (paper)".strip(),
            "journal")


def _position_closed(d: dict):
    return (f"Paper trade closed — {d.get('symbol', '?')}",
            f"PnL {_signed(d.get('pnl_usd'))} after costs.",
            "journal")


def _snipe_opened(d: dict):
    return ("Meme paper trade opened (your approval)",
            f"{_money(d.get('amount_usd'))} paper snipe executed under the approval-token flow.",
            "memes")


def _moonbag_recovered(d: dict):
    return ("Moonbag: stake recovered at 2×",
            "Half the position was sold to return your stake; the rest keeps riding with its trailing stop.",
            "memes")


def _moonbag_tranche(d: dict):
    rung = d.get("rung_multiple") or "?"
    sym = d.get("symbol") or d.get("token") or "Token"
    return (f"Took profits at {rung}x — {sym}",
            "Another slice banked; the rest keeps riding its trailing stop.",
            "memes")


def _moonbag_exited(d: dict):
    # C2: costs are per-position (liquidity-aware model); older
    # journal rows predate the stamps and keep the legacy wording.
    slip, fee = d.get("paper_slippage_pct"), d.get("paper_fee_pct")
    try:
        costs = f"after {float(slip):.2f}% slippage + {float(fee):.2f}% fees"
    except (TypeError, ValueError):
        costs = "after paper slippage + fees"
    return ("Meme trade closed",
            f"Net PnL {_signed(d.get('net_profit_usd'))} ({costs}).",
            "journal")


def _approval_granted(d: dict):
    return ("Meme approval recorded",
            f"{_money(d.get('amount_usd'))} approved — nothing is bought until you execute.",
            "memes")


def _listing_detected(d: dict):
    # Kind-aware (hardening 2027-01-02): rows journaled before the
    # watcher gated journaling to list/delist kinds include "other"
    # announcements (help articles) that must not render as listings.
    kind = str(d.get("kind") or "list").lower()
    if kind == "other":
        return None
    sym = d.get("symbol") or "candidate"
    verb = "Delisting detected" if kind == "delist" else "New listing detected"
    return (f"{verb} — {sym}",
            f"{str(d.get('venue', '?')).capitalize()}: {str(d.get('title', ''))[:90]}",
            "listing")


def _auto_refused(d: dict):
    return ("Auto entry refused by mode rules",
            f"{d.get('symbol', '?')} was kept as a suggestion for your approval instead of auto-buying.",
            "home")


def _price_fired(d: dict):
    return (f"Price alert fired — {d.get('symbol', '?')}",
            f"{str(d.get('condition', '')).capitalize()} {_money(d.get('threshold'))} — now {_money(d.get('fired_price'))}.",
            "watchlist")


def _kill_on(d: dict):
    return ("Trading stopped (kill switch ON)",
            "New entries are paused. Open positions keep their stops.",
            "settings")


def _kill_off(d: dict):
    return ("Trading resumed",
            "Kill switch off — engine monitoring restored.",
            "settings")


def _meme_auto_entry(d: dict):
    # Deep-audit 2026-12-31: Autonomous/season auto meme entries were
    # journal-only — invisible in the inbox while manual snipes showed.
    # (MEME_SNIPE_ENTERED is deliberately NOT mapped: the executor logs
    # it on every lane, and each lane already logs its own richer event
    # — MOONBAG_SNIPE_OPENED manual / MEME_AUTO_ENTRY auto — so mapping
    # it too would double-notify every meme trade.)
    sym = d.get("symbol") or "Token"
    if d.get("approval_source") == "SEASON_AUTO":
        return (f"Season meme trade opened — {sym}",
                f"{_money(d.get('size_usd'))} paper @ {_money(d.get('entry_price'))} (season evidence, auto).",
                "memes")
    return (f"Meme paper trade opened automatically — {sym}",
            f"{_money(d.get('size_usd'))} @ {_money(d.get('entry_price'))} inside your Autonomous hard limits.",
            "memes")


def _futures_opened(d: dict):
    return (f"Futures paper opened — {d.get('instrument', '?')} {d.get('side', '')}".strip(),
            f"{_money(d.get('margin_usd'))} margin @ {_money(d.get('entry_price'))} ({d.get('leverage', '?')}×, paper).",
            "journal")


def _futures_closed(d: dict):
    extra = " (liquidated)" if d.get("liquidation") else ""
    return (f"Futures paper closed — {d.get('instrument', '?')}{extra}",
            f"Net PnL {_signed(d.get('net_pnl_usd'))} after fees + funding.",
            "journal")


def _carry_opened(d: dict):
    return (f"Funding carry opened — {d.get('symbol', '?')}",
            f"{_money(d.get('capital_deployed'))} deployed · annualized {d.get('annualized_rate', '?')}%.",
            "journal")


def _carry_payment(d: dict):
    return (f"Funding payment collected — {d.get('symbol', '?')}",
            f"+{_money(d.get('payout_usd'))} (payment #{d.get('payout_number', '?')}, total {_money(d.get('total_collected_usd'))} collected).",
            "journal")


def _mode_changed(d: dict):
    return (f"Mode changed to {d.get('current', '?')}",
            "Your home screen follows the engine's operating mode.",
            "settings")


BUILDERS = {
    "SIGNAL_PREPARED": _signal_prepared,
    "POSITION_OPENED": _position_opened,
    "POSITION_CLOSED": _position_closed,
    "MOONBAG_SNIPE_OPENED": _snipe_opened,
    "MOONBAG_CAPITAL_RECOVERED": _moonbag_recovered,
    "MOONBAG_TRANCHE_SOLD": _moonbag_tranche,
    "MOONBAG_EXITED": _moonbag_exited,
    "MEME_APPROVAL_GRANTED": _approval_granted,
    "LISTING_CANDIDATE_DETECTED": _listing_detected,
    "AUTO_EXEC_REFUSED_MODE": _auto_refused,
    "PRICE_ALERT_FIRED": _price_fired,
    "KILL_SWITCH_ENGAGED": _kill_on,
    "EMERGENCY_KILL_SWITCH": _kill_on,
    "KILL_SWITCH_DISENGAGED": _kill_off,
    "ENGINE_REARMED": _kill_off,
    "OPERATING_MODE_CHANGED": _mode_changed,
    "MEME_AUTO_ENTRY": _meme_auto_entry,
    "FUTURES_OPENED": _futures_opened,
    "FUTURES_CLOSED": _futures_closed,
    "FUNDING_CARRY_OPENED": _carry_opened,
    "FUNDING_PAYMENT_COLLECTED": _carry_payment,
}


def notification_id(entry: dict, index: int) -> str:
    raw = f"{entry.get('timestamp')}|{entry.get('event')}|{index}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def build_notifications(entries: list, read_ids: set, limit: int = 30) -> list[dict]:
    """Map journal entries (chronological) to inbox items, newest first."""
    out: list[dict] = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue
        builder = BUILDERS.get(entry.get("event") or "")
        if builder is None:
            continue
        built = builder(entry.get("data") or {})
        if built is None:
            continue  # builder opted out (e.g. non-listing "other" rows)
        title, body, page = built
        nid = notification_id(entry, idx)
        out.append({
            "id": nid,
            "kind": entry["event"],
            "title": title,
            "body": body,
            "page": page,
            "created_at": entry.get("timestamp"),
            "read": nid in read_ids,
        })
    out.reverse()
    return out[:max(0, limit)]


class NotificationReadStore:
    """Persisted read-state (ids only). Local JSON; capped at READ_CAP."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else settings.state_dir / "notification_reads.json"

    def load(self) -> set:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return set(data) if isinstance(data, list) else set()
        except Exception:
            return set()

    def _save(self, ids: set) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        trimmed = sorted(ids)[-READ_CAP:]
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(trimmed), encoding="utf-8")
        tmp.replace(self.path)

    def mark(self, ids) -> set:
        current = self.load()
        current.update(str(i) for i in ids if i)
        self._save(current)
        return current
