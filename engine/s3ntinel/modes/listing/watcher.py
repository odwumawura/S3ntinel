"""Listing-watch shadow cycle: detect -> map -> audit (M6.1).

No paper entries yet (M6.2). Every distinct official announcement is
appended to the candidate log and journalled; listing-kind candidates
are mapped to a Solana mint and put through the fail-closed RugCheck
audit gate. Anything doubtful is logged with its reason — never traded
(shadow) and, per spec §8, never entered on missing data later either.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Callable

from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.modes.sniper.scanner import scan_onchain_token

from .announcements import (
    KNOWN_VENUES,
    classify_kind,
    extract_contract,
    extract_symbol,
    fetch_venue_announcements,
)
from .mapping import fetch_symbol_pairs, select_pair

journal = ExecutionJournal()

STATE_DIR = Path(__file__).resolve().parent.parent.parent / "state"
DEFAULT_LOG_PATH = STATE_DIR / "listing_candidates.jsonl"

DEFAULT_MIN_LIQUIDITY_USD = 10_000.0
DEFAULT_POLL_INTERVAL_SECONDS = 30

# Runtime status (surfaced by /api/listing-watch/status; spec §8 honesty:
# per-venue poll health + gaps are visible, never papered over).
_STATUS: dict[str, Any] = {
    "started_at": None,
    "last_cycle_at": None,
    "cycles_completed": 0,
    "venues": {},
}


# ---------- config parsers (validated; garbage fails safe) ----------

def parse_listing_enabled(raw: str | None) -> bool:
    return str(raw or "").strip().lower() in ("1", "true", "yes", "on")


def parse_poll_interval(raw: str | None) -> int:
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = DEFAULT_POLL_INTERVAL_SECONDS
    return max(10, min(3600, value))


def parse_min_liquidity(raw: str | None) -> float:
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_MIN_LIQUIDITY_USD
    return value if value > 0 else DEFAULT_MIN_LIQUIDITY_USD


def parse_venues(raw: str | None) -> list[str]:
    """Comma list filtered to known venues; empty means none enabled."""
    if raw is None or not str(raw).strip():
        return list(KNOWN_VENUES)
    wanted = [v.strip().lower() for v in str(raw).split(",") if v.strip()]
    return [v for v in KNOWN_VENUES if v in wanted]


def listing_config() -> dict[str, Any]:
    return {
        "enabled": parse_listing_enabled(os.getenv("LISTING_WATCH_ENABLED")),
        "poll_interval_seconds": parse_poll_interval(os.getenv("LISTING_POLL_INTERVAL")),
        "min_liquidity_usd": parse_min_liquidity(os.getenv("LISTING_MIN_LIQUIDITY_USD")),
        "venues": parse_venues(os.getenv("LISTING_VENUES")),
    }


# ---------- candidate log (append-only JSONL, evidence-grade) ----------

class CandidateLog:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else DEFAULT_LOG_PATH

    def append(self, record: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **record}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def records(self) -> list[dict[str, Any]]:
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

    def seen_ids(self) -> set[str]:
        return {r["candidate_id"] for r in self.records()
                if r.get("event") == "DETECTED" and r.get("candidate_id")}

    def counts(self) -> dict[str, int]:
        """Latest-state tally per candidate + total detections."""
        latest: dict[str, str] = {}
        detected = 0
        for r in self.records():
            cid, ev = r.get("candidate_id"), r.get("event")
            if not cid or not ev:
                continue
            if ev == "DETECTED":
                detected += 1
            latest[cid] = ev
        tally: dict[str, int] = {"detected": detected}
        for ev in latest.values():
            tally[ev] = tally.get(ev, 0) + 1
        return tally


def _candidate_id(venue: str, announcement: Any) -> str:
    ident = announcement.announcement_id or ""
    if not ident or ident.startswith("http"):
        ident = hashlib.sha1(
            f"{announcement.title}|{announcement.published_at or ''}".encode()
        ).hexdigest()[:12]
    return f"{venue}:{ident}"


def _audit_gate(report: Any, min_liquidity: float) -> tuple[bool, list[str]]:
    """Executor-parity gate (spec §5): verified, not honeypot, score<80,
    liquid enough. Reasons are short codes; raw flags stay in the log."""
    reasons: list[str] = []
    if not getattr(report, "authorities_verified", False):
        reasons.append("authorities_unverified")
    if getattr(report, "is_honeypot", False):
        reasons.append("honeypot")
    score = getattr(report, "risk_score", 100)
    if not isinstance(score, (int, float)) or score >= 80:
        reasons.append(f"risk_score_{score}")
    try:
        liquidity = float(getattr(report, "liquidity_usd", 0) or 0)
    except (TypeError, ValueError):
        liquidity = 0.0
    if liquidity < min_liquidity:
        reasons.append("insufficient_liquidity")
    return (not reasons), reasons


def run_cycle(
    announce_fetch: Callable[..., Any] | None = None,
    pair_fetch: Callable[..., Any] | None = None,
    audit: Callable[[str], Any] | None = None,
    log: CandidateLog | None = None,
    journal_obj: Any | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One shadow pass over all configured venues. Fail-closed per venue
    and per candidate; returns a counts summary (never raises)."""
    cfg = config or listing_config()
    log = log or CandidateLog()
    journal_obj = journal_obj or journal
    announce_fetch = announce_fetch or fetch_venue_announcements
    pair_fetch = pair_fetch or fetch_symbol_pairs
    audit = audit or scan_onchain_token

    summary: dict[str, int] = {"venues_ok": 0, "venues_failed": 0, "detected": 0,
                               "ignored_kind": 0, "unmapped": 0, "mapped": 0,
                               "audit_pass": 0, "audit_block": 0}
    if _STATUS["started_at"] is None:
        _STATUS["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    seen = log.seen_ids()
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    for venue in cfg["venues"]:
        vstatus = _STATUS["venues"].setdefault(
            venue, {"last_poll_at": None, "last_ok_at": None,
                    "consecutive_errors": 0, "last_error_type": None})
        vstatus["last_poll_at"] = now
        try:
            announcements, _endpoint = announce_fetch(venue)
        except Exception as e:  # venue down/unverified: no detections, visible gap
            summary["venues_failed"] += 1
            vstatus["consecutive_errors"] += 1
            vstatus["last_error_type"] = type(e).__name__
            continue
        summary["venues_ok"] += 1
        vstatus["last_ok_at"] = now
        vstatus["consecutive_errors"] = 0
        vstatus["last_error_type"] = None

        for ann in announcements or []:
            cid = _candidate_id(venue, ann)
            if cid in seen:
                continue
            seen.add(cid)
            kind = classify_kind(ann.title, ann.excerpt)
            symbol = extract_symbol(ann.title, ann.excerpt)
            contract = extract_contract(ann.title, ann.excerpt)
            base = {
                "candidate_id": cid, "venue": venue, "kind": kind,
                "title": ann.title[:300], "url": ann.url,
                "published_at": ann.published_at, "symbol": symbol,
                "contract": contract,
            }
            log.append({**base, "event": "DETECTED"})
            journal_obj.log("LISTING_CANDIDATE_DETECTED", base)
            summary["detected"] += 1

            if kind != "list":
                log.append({**base, "event": "IGNORED_KIND"})
                summary["ignored_kind"] += 1
                continue

            query = contract or symbol
            if not query:
                log.append({**base, "event": "UNMAPPED", "reason": "no_symbol_or_contract"})
                journal_obj.log("LISTING_CANDIDATE_UNMAPPED", {**base, "reason": "no_symbol_or_contract"})
                summary["unmapped"] += 1
                continue
            try:
                pairs = pair_fetch(query)
                selected = select_pair(pairs, symbol=symbol, contract=contract)
            except Exception as e:
                log.append({**base, "event": "UNMAPPED", "reason": f"dex_search_failed:{type(e).__name__}"})
                journal_obj.log("LISTING_CANDIDATE_UNMAPPED",
                                {**base, "reason": f"dex_search_failed:{type(e).__name__}"})
                summary["unmapped"] += 1
                continue
            if not selected:
                log.append({**base, "event": "UNMAPPED", "reason": "no_solana_pair"})
                journal_obj.log("LISTING_CANDIDATE_UNMAPPED", {**base, "reason": "no_solana_pair"})
                summary["unmapped"] += 1
                continue

            mapped = {**base, **selected}
            log.append({**mapped, "event": "MAPPED"})
            journal_obj.log("LISTING_CANDIDATE_MAPPED", mapped)
            summary["mapped"] += 1

            try:
                report = audit(selected["mint"])
            except Exception as e:  # audit feed down ⇒ block (fail closed)
                reasons = [f"audit_failed:{type(e).__name__}"]
                passed = False
                report = None
            else:
                passed, reasons = _audit_gate(report, cfg["min_liquidity_usd"])
            audit_info = {
                "risk_score": getattr(report, "risk_score", None),
                "is_honeypot": getattr(report, "is_honeypot", None),
                "authorities_verified": getattr(report, "authorities_verified", None),
                "red_flags": list(getattr(report, "red_flags", []) or [])[:5],
            }
            if passed:
                log.append({**mapped, "event": "AUDIT_PASS", "audit": audit_info})
                journal_obj.log("LISTING_CANDIDATE_AUDIT_PASS", {**mapped, "audit": audit_info})
                summary["audit_pass"] += 1
            else:
                log.append({**mapped, "event": "AUDIT_BLOCK", "audit": audit_info, "reasons": reasons})
                journal_obj.log("LISTING_CANDIDATE_AUDIT_BLOCK",
                                {**mapped, "audit": audit_info, "reasons": reasons})
                summary["audit_block"] += 1

    _STATUS["last_cycle_at"] = now
    _STATUS["cycles_completed"] += 1
    return summary


def get_watch_status(log: CandidateLog | None = None) -> dict[str, Any]:
    cfg = listing_config()
    return {
        "enabled": cfg["enabled"],
        "poll_interval_seconds": cfg["poll_interval_seconds"],
        "venues": cfg["venues"],
        "min_liquidity_usd": cfg["min_liquidity_usd"],
        "phase": "SHADOW_M6_1",
        "runtime": {k: _STATUS[k] for k in ("started_at", "last_cycle_at", "cycles_completed")},
        "venue_runtime": _STATUS["venues"],
        "candidate_counts": (log or CandidateLog()).counts(),
    }


def run_listing_watch_loop(poll_interval_seconds: int | None = None,
                           max_cycles: int | None = None) -> None:
    """Watcher thread body (render_entry). Cycles fail soft per venue;
    the loop itself never dies on a probe error."""
    interval = poll_interval_seconds or parse_poll_interval(os.getenv("LISTING_POLL_INTERVAL"))
    cycles = 0
    while True:
        try:
            run_cycle()
        except Exception as e:  # counts/type only, mirroring setup-page logging
            print(f"[listing-watch] cycle error ({type(e).__name__}); continuing")
        cycles += 1
        if max_cycles is not None and cycles >= max_cycles:
            return
        time.sleep(interval)
