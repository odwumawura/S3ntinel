"""M6.2 listing-watch paper entries/exits (pre-registered spec §6 rules).

Haircut math mirrors the meme executor exactly (M3):
- effective entry price = raw * (1 + slippage%)
- tokens = stake * (1 - fee%) / effective entry price
- exit proceeds = tokens * raw_exit * (1 - slippage%) * (1 - fee%)

Exits, first trigger at an evaluation tick: TP (+50% on proceeds vs
stake) → SL (−30%) → listing-window (listing_detected + 24h, when the
outcome checker has seen the listing) → TIME (max hold, default 7d).
One position per candidate; fixed stake (no compounding) so expectancy
per trade stays a clean judge metric. Paper only — no order path exists.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from .announcements import UA

STATE_DIR = Path(__file__).resolve().parent.parent.parent / "state"
DEFAULT_PAPER_PATH = STATE_DIR / "listing_paper.json"

RULESET_VERSION = "m6.2-v1"
DEFAULT_STAKE_USD = 10.0
DEFAULT_SLIPPAGE_PCT = 2.5
DEFAULT_FEE_PCT = 1.0
DEFAULT_TP_PCT = 50.0
DEFAULT_SL_PCT = 30.0  # magnitude
DEFAULT_MAX_HOLD_DAYS = 7
LISTING_WINDOW_HOURS = 24
SECONDS_PER_DAY = 86_400


def _float_or(raw: Any, default: float) -> float:
    try:
        return float(str(raw).strip())
    except (TypeError, ValueError):
        return default


def parse_stake(raw: str | None) -> float:
    v = _float_or(raw, DEFAULT_STAKE_USD)
    return v if v > 0 else DEFAULT_STAKE_USD


def parse_nonneg_pct(raw: str | None, default: float) -> float:
    v = _float_or(raw, default)
    return v if v >= 0 else default


def parse_positive_pct(raw: str | None, default: float) -> float:
    v = abs(_float_or(raw, default))
    return v if v > 0 else default


def parse_max_hold_days(raw: str | None) -> int:
    try:
        v = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_MAX_HOLD_DAYS
    return v if v > 0 else DEFAULT_MAX_HOLD_DAYS


def paper_rules() -> dict[str, Any]:
    """Current ruleset from env (validated; garbage falls back to spec §6)."""
    return {
        "ruleset_version": RULESET_VERSION,
        "stake_usd": parse_stake(os.getenv("LISTING_PAPER_STAKE_USD")),
        "slippage_pct": parse_nonneg_pct(os.getenv("LISTING_PAPER_SLIPPAGE_PCT"), DEFAULT_SLIPPAGE_PCT),
        "fee_pct": parse_nonneg_pct(os.getenv("LISTING_PAPER_FEE_PCT"), DEFAULT_FEE_PCT),
        "tp_pct": parse_positive_pct(os.getenv("LISTING_PAPER_TP_PCT"), DEFAULT_TP_PCT),
        "sl_pct": parse_positive_pct(os.getenv("LISTING_PAPER_SL_PCT"), DEFAULT_SL_PCT),
        "max_hold_days": parse_max_hold_days(os.getenv("LISTING_MAX_HOLD_DAYS")),
        "listing_window_hours": LISTING_WINDOW_HOURS,
    }


def effective_entry_price(raw_price: float, slippage_pct: float) -> float:
    return raw_price * (1.0 + slippage_pct / 100.0)


def tokens_for_stake(stake_usd: float, raw_price: float, slippage_pct: float, fee_pct: float) -> float:
    return (stake_usd * (1.0 - fee_pct / 100.0)) / effective_entry_price(raw_price, slippage_pct)


def exit_proceeds(tokens: float, raw_price: float, slippage_pct: float, fee_pct: float) -> float:
    haircut = (1.0 - slippage_pct / 100.0) * (1.0 - fee_pct / 100.0)
    return tokens * raw_price * haircut


@dataclass
class PaperPosition:
    candidate_id: str
    venue: str
    mint: str
    pair_address: str | None
    symbol: str | None
    entry_ts: float
    entry_price_raw: float
    effective_entry_price: float
    tokens: float
    stake_usd: float
    slippage_pct: float
    fee_pct: float
    state: str = "open"  # open | closed
    exit_ts: float | None = None
    exit_price_raw: float | None = None
    exit_reason: str | None = None  # TP | SL | LISTING_WINDOW | TIME
    proceeds_usd: float | None = None
    pnl_usd: float | None = None
    pnl_pct: float | None = None
    listing_detected_at: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PaperPosition":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


def fetch_pair_price(mint: str, pair_address: str | None = None,
                     timeout: float = 10.0) -> float | None:
    """DexScreener pair price for a mint (pair-matched when known).

    Returns None on any failure — callers fail closed (no entry, no exit
    fabricated from missing data).
    """
    try:
        url = f"https://api.dexscreener.com/latest/dex/tokens/{mint}"
        req = urllib.request.Request(url, headers=dict(UA))
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        pairs = [p for p in (payload.get("pairs") or []) if isinstance(p, dict)]
        chosen = None
        if pair_address:
            chosen = next((p for p in pairs if p.get("pairAddress") == pair_address), None)
        if chosen is None and pairs:
            def _liq(p):
                liq = p.get("liquidity")
                try:
                    return float(liq.get("usd") or 0) if isinstance(liq, dict) else 0.0
                except (TypeError, ValueError):
                    return 0.0
            chosen = max(pairs, key=_liq)
        if chosen is None:
            return None
        price = float(chosen.get("priceUsd"))
        return price if price > 0 else None
    except Exception:
        return None


class PaperTracker:
    """Fixed-stake paper positions, persisted to a JSON state file."""

    def __init__(self, path: Path | None = None, journal_obj: Any = None,
                 rules: dict[str, Any] | None = None):
        self.path = Path(path) if path else DEFAULT_PAPER_PATH
        self.journal = journal_obj
        self.rules = rules or paper_rules()
        self.positions: dict[str, PaperPosition] = self._load()

    def _load(self) -> dict[str, PaperPosition]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            raw = data.get("positions") or {}
            return {cid: PaperPosition.from_dict(p) for cid, p in raw.items()
                    if isinstance(p, dict)}
        except (OSError, ValueError, TypeError):
            return {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1,
                   "positions": {cid: p.to_dict() for cid, p in self.positions.items()}}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(self.path)

    def _journal(self, event: str, data: dict[str, Any]) -> None:
        if self.journal is not None:
            self.journal.log(event, data)

    def has_position(self, candidate_id: str) -> bool:
        return candidate_id in self.positions

    def open_positions(self) -> list[PaperPosition]:
        return [p for p in self.positions.values() if p.state == "open"]

    def closed_positions(self) -> list[PaperPosition]:
        return [p for p in self.positions.values() if p.state == "closed"]

    def open_position(self, candidate: dict[str, Any], raw_price: float,
                      now: float | None = None) -> PaperPosition | None:
        cid = candidate.get("candidate_id")
        if not cid or cid in self.positions or not raw_price or raw_price <= 0:
            return None
        now = time.time() if now is None else now
        rules = self.rules
        pos = PaperPosition(
            candidate_id=cid,
            venue=str(candidate.get("venue") or ""),
            mint=str(candidate.get("mint") or ""),
            pair_address=candidate.get("pair_address"),
            symbol=candidate.get("symbol"),
            entry_ts=now,
            entry_price_raw=float(raw_price),
            effective_entry_price=effective_entry_price(float(raw_price), rules["slippage_pct"]),
            tokens=tokens_for_stake(rules["stake_usd"], float(raw_price),
                                    rules["slippage_pct"], rules["fee_pct"]),
            stake_usd=float(rules["stake_usd"]),
            slippage_pct=float(rules["slippage_pct"]),
            fee_pct=float(rules["fee_pct"]),
        )
        self.positions[cid] = pos
        self._save()
        self._journal("LISTING_PAPER_ENTERED", {
            "candidate_id": cid, "venue": pos.venue, "mint": pos.mint,
            "symbol": pos.symbol, "stake_usd": pos.stake_usd,
            "entry_price_raw": pos.entry_price_raw,
            "effective_entry_price": pos.effective_entry_price,
            "tokens": pos.tokens, "ruleset_version": rules.get("ruleset_version"),
        })
        return pos

    def mark_listing_detected(self, candidate_id: str, detected_at: float) -> bool:
        pos = self.positions.get(candidate_id)
        if pos is None or pos.state != "open" or pos.listing_detected_at is not None:
            return False
        pos.listing_detected_at = float(detected_at)
        self._save()
        return True

    def evaluate_exits(self, price_fetch: Callable[[PaperPosition], float | None],
                       now: float | None = None) -> list[PaperPosition]:
        """Close positions hitting TP/SL/listing-window/time at this tick."""
        now = time.time() if now is None else now
        rules = self.rules
        closed: list[PaperPosition] = []
        for pos in self.open_positions():
            try:
                raw = price_fetch(pos)
            except Exception:
                raw = None
            if raw is None or raw <= 0:
                continue  # no price ⇒ no fabricated exit; stays open
            proceeds = exit_proceeds(pos.tokens, float(raw), pos.slippage_pct, pos.fee_pct)
            pnl_pct = (proceeds / pos.stake_usd - 1.0) * 100.0 if pos.stake_usd > 0 else 0.0
            reason = None
            if pnl_pct >= float(rules["tp_pct"]):
                reason = "TP"
            elif pnl_pct <= -float(rules["sl_pct"]):
                reason = "SL"
            elif (pos.listing_detected_at is not None
                  and now >= pos.listing_detected_at + LISTING_WINDOW_HOURS * 3600):
                reason = "LISTING_WINDOW"
            elif now - pos.entry_ts >= int(rules["max_hold_days"]) * SECONDS_PER_DAY:
                reason = "TIME"
            if reason is None:
                continue
            pos.state = "closed"
            pos.exit_ts = now
            pos.exit_price_raw = float(raw)
            pos.exit_reason = reason
            pos.proceeds_usd = proceeds
            pos.pnl_usd = proceeds - pos.stake_usd
            pos.pnl_pct = pnl_pct
            self._save()
            self._journal("LISTING_EXITED", {
                "candidate_id": pos.candidate_id, "venue": pos.venue,
                # Identity fields (deep-audit): exit rows previously
                # omitted symbol/stake, so history showed only a hash.
                "symbol": pos.symbol, "stake_usd": pos.stake_usd,
                "mint": pos.mint, "exit_reason": reason,
                "exit_price_raw": pos.exit_price_raw,
                "proceeds_usd": proceeds, "pnl_usd": pos.pnl_usd,
                "pnl_pct": pnl_pct, "hold_seconds": now - pos.entry_ts,
            })
            closed.append(pos)
        return closed
