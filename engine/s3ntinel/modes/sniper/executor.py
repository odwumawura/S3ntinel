from __future__ import annotations
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
import math
import os
import time
from s3ntinel.config import settings
from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.modes.sniper.probes import estimate_slippage_pct, quote_buy_impact_pct
from s3ntinel.modes.sniper.scanner import TokenAuditReport, scan_onchain_token
from s3ntinel.modes.sniper.eligibility import assess_eligibility

journal = ExecutionJournal()

# C2 slippage realism (vision §13.2): paper meme fills are priced by
# the liquidity-aware model below instead of the flat 2.5% + 1%
# haircut. The tag is stamped on every entry/exit journal row: gate
# evidence recorded before it (flat costs) is not like-for-like with
# evidence after it, and analyses must slice on this boundary.
SLIPPAGE_MODEL = "c2-liquidity-aware"

# Phase 5 time-stop (shadow-evaluated first, per research practice):
# a moonbag that is underwater after 4h and never progressed past
# 1.5x is stagnant capital. Until shadow evidence accumulates
# (MOONBAG_TIME_STOP_SHADOW rows with hypothetical proceeds vs the
# eventual real exit), the trigger only journals — governed exits
# stay price-driven (ladder + stops). Thresholds mirror the
# research sleeve's 4h max-hold convention.
TIME_STOP_SHADOW_AFTER_SECONDS = 4 * 3600
TIME_STOP_SHADOW_MAX_HIGHEST_MULTIPLE = 1.5


def _env_float(name: str, default: float) -> float:
    """Env var as float; malformed values degrade to the default
    instead of crashing executor construction (api/worker paths)."""
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _clean_pct(value, fallback: float, *, hi: float | None = None) -> float:
    """A finite, non-negative percent, or the fallback when the value
    is missing/unparseable/non-finite/out of range. `hi` is an
    exclusive upper bound (fee must stay < 100 or token estimates go
    negative). NaN never propagates into fill math or JSON."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return fallback
    if not math.isfinite(f) or f < 0 or (hi is not None and f >= hi):
        return fallback
    return f


def _finite_or_none(value) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        f = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return f if math.isfinite(f) else None


def _parse_entry_time(value) -> datetime | None:
    """Stored entry_time ('%Y-%m-%d %H:%M:%S UTC' or ISO) -> aware dt."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d %H:%M:%S UTC")
        return parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    # A bare date has no time-of-day: treating it as midnight could
    # age a position by up to 24h. Unknown age must never trigger.
    if "T" not in text and " " not in text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _time_stop_shadow_trigger(pos, current_price_usd: float) -> dict | None:
    """Phase 5 stagnation test (pure): aged >= threshold, currently
    underwater, and never progressed past the highest-multiple cap.
    Unknown or internally inconsistent age/entry/price/highest/
    accounting state never triggers. The returned snapshot carries
    sanitized numerics so the caller never re-reads raw stored
    fields (which may be NaN/inf/oversized/corrupt) into the
    hypothetical-PnL math or the journal row."""
    entry = _finite_or_none(getattr(pos, "entry_price_usd", None))
    current = _finite_or_none(current_price_usd)
    highest = _finite_or_none(getattr(pos, "highest_price_usd", None))
    tokens_remaining = _finite_or_none(getattr(pos, "tokens_remaining", None))
    tokens_total = _finite_or_none(getattr(pos, "tokens_total", None))
    initial_amount = _finite_or_none(getattr(pos, "initial_amount_usd", None))
    recovered = _finite_or_none(getattr(pos, "recovered_usd", 0.0))
    if (entry is None or entry <= 0 or current is None or current <= 0
            or highest is None or tokens_remaining is None
            or tokens_total is None or initial_amount is None
            or recovered is None):
        return None
    if (tokens_total <= 0 or tokens_remaining <= 0
            or tokens_remaining > tokens_total or initial_amount <= 0
            or recovered < 0):
        return None
    status = str(getattr(pos, "status", "") or "").upper()
    if status not in ("ACTIVE", "FREE_MOONBAG"):
        return None
    if getattr(pos, "capital_recovered", False):
        return None
    # A fired rung or any banked proceeds means the position already
    # progressed/sold — never stagnation, even if the stored highest
    # price is corrupt-low. (update_moonbag self-migrates legacy
    # partial sales into rungs_fired before this test runs.)
    if getattr(pos, "rungs_fired", None) or recovered > 0:
        return None
    # Highest is seeded at entry on open and only ratchets up, so a
    # value below entry (or a missing/non-finite stand-in) is corrupt
    # state, not evidence the coin never progressed.
    if highest < entry or highest >= entry * TIME_STOP_SHADOW_MAX_HIGHEST_MULTIPLE:
        return None
    if current >= entry:
        return None
    opened = _parse_entry_time(getattr(pos, "entry_time", ""))
    if opened is None:
        return None
    now = datetime.now(timezone.utc)
    age_seconds = (now - opened).total_seconds()
    if age_seconds < TIME_STOP_SHADOW_AFTER_SECONDS:
        return None
    return {
        "at": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "age_seconds": round(age_seconds, 1),
        "multiple": round(current / entry, 4),
        "highest_multiple": round(highest / entry, 4),
        "entry_price_usd": entry,
        "current_price_usd": current,
        "tokens_remaining": tokens_remaining,
        "tokens_total": tokens_total,
        "initial_amount_usd": initial_amount,
        "recovered_usd": recovered,
    }


@dataclass
class MoonbagPosition:
    token_address: str
    name: str
    symbol: str
    entry_price_usd: float
    current_price_usd: float
    initial_amount_usd: float
    tokens_total: float
    tokens_remaining: float
    capital_recovered: bool
    highest_price_usd: float
    trailing_stop_usd: float
    entry_time: str
    status: str  # ACTIVE | FREE_MOONBAG | CLOSED
    recovered_usd: float = 0.0  # actual haircut proceeds banked at the 2x sale (M3)
    # Ladder v2 (research slice): price multiples whose tranche has
    # fired (2.0 / 5.0 / 10.0). recovered_usd is CUMULATIVE banked
    # cash across rungs. Empty on legacy persisted positions —
    # update_moonbag self-migrates a partial sale to [2.0].
    rungs_fired: list[float] = field(default_factory=list)
    # C2 slippage realism: the fill costs this position was actually
    # opened under (percent, one-way). Exits reuse them (donor
    # symmetry approximation — the worker also constructs fresh
    # executors, so costs must travel with the position, not the
    # executor). Defaults preserve the legacy flat model for
    # positions stored before C2.
    entry_slippage_pct: float = 2.5
    entry_fee_pct: float = 1.0
    slippage_source: str = "fallback"  # jupiter-quote | cpmm-model | fallback
    # C4 emergency-exit watch (vision §13.4): wallet whose sell of
    # this token fires an ADVISORY (never an auto-exit — enforcement
    # is decided after a shadow observation period). Assigned at
    # prepare from the scan (creator > insider > largest holder,
    # Solana only); None = nothing to watch. dev_sell_seen holds
    # alerted tx signatures (dedupe across worker cycles).
    watch_wallet: str | None = None
    watch_reason: str = ""
    watch_since_ts: float | None = None
    dev_sell_seen: list[str] = field(default_factory=list)
    # Phase 5 time-stop shadow evidence (one-shot per position;
    # legacy stored positions default to not-fired on migration).
    time_stop_shadow_fired: bool = False
    time_stop_shadow_at: str = ""

    def to_dict(self):
        return asdict(self)


class MoonbagSniperExecutor:
    """
    Quarantined on-chain DEX sniper executor.
    Enforces the Moonbag Exit Law (ladder v2, research-backed):
    1. At 2x: sells 50% to extract initial capital (banked-proceeds
       aware); the trailing stop arms here.
    2. At 5x / 10x: scales out 10% of original tokens each.
    3. Final 30% trails a 20% band; -25% hard rug-dump stop until
       the trail arms.
    """

    def __init__(self, max_micro_risk_usd: float = 10.0, default_slippage_pct: float | None = None, default_fee_pct: float | None = None, overhead_pct: float | None = None, impact_multiplier: float | None = None, real_quotes: bool | None = None, quote_fn=None):
        self.max_micro_risk_usd = max_micro_risk_usd
        # C2 fill-cost model (vision §13.2, donor: Mem3rade paper broker).
        # Per fill, _resolve_fill_costs picks: (1) Jupiter's real route
        # impact for the exact amount (Solana; fee inside the route, so
        # fee_pct is NOT charged again), else (2) the liquidity-aware
        # CPMM estimate from the scan's pool liquidity (+ fee), else
        # (3) the legacy flat fallback below. Env knobs:
        # MEME_PAPER_SLIPPAGE_PCT (fallback %, default 2.5),
        # MEME_PAPER_FEE_PCT (default 1.0),
        # MEME_PAPER_SLIPPAGE_OVERHEAD_PCT (default 0.3),
        # MEME_PAPER_IMPACT_MULTIPLIER (default 1.5),
        # MEME_PAPER_REAL_QUOTES (default on).
        # All knobs sanitized: malformed env/params (non-numeric, NaN,
        # negative, fee >= 100%) degrade to the documented defaults
        # rather than poisoning fill math downstream.
        self.default_slippage_pct = _clean_pct(
            default_slippage_pct if default_slippage_pct is not None
            else _env_float("MEME_PAPER_SLIPPAGE_PCT", 2.5), 2.5)
        self.default_fee_pct = _clean_pct(
            default_fee_pct if default_fee_pct is not None
            else _env_float("MEME_PAPER_FEE_PCT", 1.0), 1.0, hi=100.0)
        self.slippage_overhead_pct = _clean_pct(
            overhead_pct if overhead_pct is not None
            else _env_float("MEME_PAPER_SLIPPAGE_OVERHEAD_PCT", 0.3), 0.3)
        self.slippage_impact_multiplier = _clean_pct(
            impact_multiplier if impact_multiplier is not None
            else _env_float("MEME_PAPER_IMPACT_MULTIPLIER", 1.5), 1.5)
        self.use_real_quotes = (os.getenv("MEME_PAPER_REAL_QUOTES", "1").strip().lower() not in ("0", "false", "no", "off", "disabled")) if real_quotes is None else bool(real_quotes)
        # Injectable for tests; None means probes.quote_buy_impact_pct.
        self._quote_fn = quote_fn
        # Phase 5 hardening: when update_moonbag is called with
        # defer_shadow_journal=True (the worker), the shadow event is
        # parked here instead of being journalled inside the update,
        # so the worker can persist state FIRST and journal after —
        # a failed save then retries cleanly instead of duplicating
        # the evidence row on the next cycle.
        self._pending_shadow_event: dict | None = None

    def _resolve_fill_costs(self, report, allocated_usd: float) -> tuple[float, float, str]:
        """(slippage_pct, fee_pct, source) for one paper fill.

        Solana with real quotes on: Jupiter's actual buy-route impact
        for this exact amount (fee = 0 — pool fees are inside the
        route). Otherwise the liquidity-aware CPMM estimate against
        the scan's pool liquidity, with the configured fee; unknown
        liquidity degrades to the flat fallback inside the estimator.
        Never raises.
        """
        chain = str(getattr(report, "chain", "") or "").lower()
        if self.use_real_quotes and chain == "solana":
            impact = None
            try:
                fn = self._quote_fn or quote_buy_impact_pct
                impact = fn(report.address, allocated_usd)
            except Exception:
                impact = None  # degrade to the CPMM model below
            if impact is not None:
                try:
                    impact_f = float(impact)
                except (TypeError, ValueError):
                    impact_f = None
                if impact_f is not None and math.isfinite(impact_f) and impact_f >= 0:
                    return max(impact_f, 0.05), 0.0, "jupiter-quote"
        liquidity = getattr(report, "liquidity_usd", 0.0)
        slip = estimate_slippage_pct(
            allocated_usd, liquidity,
            self.slippage_overhead_pct, self.slippage_impact_multiplier,
            self.default_slippage_pct)
        try:
            liq_f = float(liquidity)
        except (TypeError, ValueError):
            liq_f = 0.0
        source = "cpmm-model" if (math.isfinite(liq_f) and liq_f > 0) else "fallback"
        return slip, self.default_fee_pct, source

    def _exit_costs(self, pos: MoonbagPosition) -> tuple[float, float]:
        """(slippage_pct, fee_pct) charged on this position's exits —
        the costs it was opened under, so a position always exits
        under the same model it entered (legacy positions default to
        the old flat 2.5% / 1%). Stored values are clamped to
        [0, 100]: a poisoned/hand-edited cost can zero the proceeds
        (conservative) but never make the haircut negative."""
        def _clamp(value, fallback):
            try:
                f = float(value)
            except (TypeError, ValueError):
                return fallback
            if not math.isfinite(f) or f < 0:
                return fallback
            return min(f, 100.0)
        slip = _clamp(getattr(pos, "entry_slippage_pct", None), self.default_slippage_pct)
        fee = _clamp(getattr(pos, "entry_fee_pct", None), self.default_fee_pct)
        return slip, fee

    def prepare_snipe(self, token_address: str, amount_usd: float) -> dict:
        """Runs security pre-flight check and prepares execution payload."""
        # 1. Quarantined budget check
        allocated_usd = min(amount_usd, self.max_micro_risk_usd)

        # 2. Run Anti-Rug pre-flight audit
        report = scan_onchain_token(token_address)

        # Block if critical honeypot
        if report.is_honeypot or report.risk_score >= 80:
            return {
                "approved": False,
                "reason": f"DEX Snipe BLOCKED: High Rug Risk Score ({report.risk_score}/100). Honeypot or active freeze authority detected.",
                "report": report.to_dict(),
            }

        # Estimated tokens at the effective (haircut) entry price:
        # paper fills must approximate real DEX execution, not screen
        # quotes. C2: the haircut is liquidity-aware per fill (real
        # Jupiter route impact when quotable, else CPMM estimate,
        # else the flat fallback) — see _resolve_fill_costs.
        price = max(report.price_usd, 1e-12)
        slip_pct, fee_pct, slip_source = self._resolve_fill_costs(report, allocated_usd)
        effective_price = price * (1.0 + slip_pct / 100.0)
        est_tokens = (allocated_usd * (1.0 - fee_pct / 100.0)) / effective_price
        if not (math.isfinite(est_tokens) and est_tokens > 0):
            # Zero/negative/non-finite sizing (e.g. a $0 prepare) must
            # never open a degenerate position.
            return {
                "approved": False,
                "reason": "DEX Snipe BLOCKED: invalid fill sizing (zero or non-finite token estimate).",
                "report": report.to_dict(),
            }
        # Liquidity rides along for transparency/journal evidence —
        # finite-filtered so a NaN from upstream JSON can never leak
        # an invalid NaN token into API responses.
        try:
            liq_f = float(getattr(report, "liquidity_usd", None))
        except (TypeError, ValueError):
            liq_f = None
        liquidity_out = liq_f if (liq_f is not None and math.isfinite(liq_f)
                                  and liq_f >= 0) else None
        # C4 watch-wallet assignment (donor priority, from data the
        # scan already carries — no extra fetch): creator while it
        # still holds supply > flagged insider > largest holder.
        # Assignment is unconditional; POLLING is key-gated inert.
        watch_wallet: str | None = None
        watch_reason = ""
        if str(getattr(report, "chain", "") or "").lower() == "solana":
            creator_pct = getattr(report, "creator_holdings_pct", None)
            if (getattr(report, "creator_address", None)
                    and isinstance(creator_pct, (int, float))
                    and not isinstance(creator_pct, bool)
                    and math.isfinite(float(creator_pct)) and creator_pct > 0):
                watch_wallet, watch_reason = str(report.creator_address), "creator"
            elif getattr(report, "insider_address", None):
                watch_wallet, watch_reason = str(report.insider_address), "insider"
            elif getattr(report, "top_holder_address", None):
                watch_wallet, watch_reason = str(report.top_holder_address), "largest holder"

        return {
            "approved": True,
            "token_address": report.address,
            "name": report.name,
            "symbol": report.symbol,
            "price_usd": price,
            "amount_usd": allocated_usd,
            "estimated_tokens": est_tokens,
            "dex_id": report.dex_id,
            "slippage_pct": slip_pct,
            "fee_pct": fee_pct,
            "slippage_source": slip_source,
            "slippage_model": SLIPPAGE_MODEL,
            "watch_wallet": watch_wallet,
            "watch_reason": watch_reason,
            "liquidity_usd": liquidity_out,
            "effective_entry_price_usd": effective_price,
            # Phase 2 eligibility (owner decisions 2026-12-31):
            # governed lane warns with these reasons, never blocks;
            # the autonomous lane blocks on the same assessment.
            "eligibility": assess_eligibility(report),
            "report": report.to_dict(),
        }

    def execute_snipe(self, prep_result: dict) -> MoonbagPosition:
        """Enters quarantined meme play and establishes moonbag rules."""
        if not prep_result.get("approved"):
            raise ValueError(f"Cannot execute unapproved snipe: {prep_result.get('reason')}")

        p = prep_result
        price = p.get("effective_entry_price_usd", p["price_usd"])
        initial_stop = price * 0.75  # -25% hard rug-dump exit

        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        pos = MoonbagPosition(
            token_address=p["token_address"],
            name=p["name"],
            symbol=p["symbol"],
            entry_price_usd=price,
            current_price_usd=price,
            initial_amount_usd=p["amount_usd"],
            tokens_total=p["estimated_tokens"],
            tokens_remaining=p["estimated_tokens"],
            capital_recovered=False,
            highest_price_usd=price,
            trailing_stop_usd=initial_stop,
            entry_time=now_str,
            status="ACTIVE",
            # Sanitized coercion: a prep carrying None/garbage costs
            # degrades to this executor's defaults, never raises.
            entry_slippage_pct=_clean_pct(p.get("slippage_pct"), self.default_slippage_pct),
            entry_fee_pct=_clean_pct(p.get("fee_pct"), self.default_fee_pct, hi=100.0),
            slippage_source=str(p.get("slippage_source") or "fallback"),
            # C4: watch window opens at entry (donor semantics).
            watch_wallet=(str(p["watch_wallet"]) if p.get("watch_wallet") else None),
            watch_reason=str(p.get("watch_reason") or ""),
            watch_since_ts=(time.time() if p.get("watch_wallet") else None),
        )

        journal.log("MEME_SNIPE_ENTERED", {
            "token": pos.symbol,
            "address": pos.token_address,
            "size_usd": pos.initial_amount_usd,
            "entry_price": pos.entry_price_usd,
            "hard_stop": pos.trailing_stop_usd,
            "law": "Ladder v2: sell 50% at 2x (recover stake), 10% at 5x, 10% at 10x, trail final 30% (20% band)",
            "exit_law": "moonbag-ladder-v2",
            # Effective per-fill costs actually charged (C2) — the
            # model tag marks the evidence epoch boundary (§13.2).
            "paper_slippage_pct": pos.entry_slippage_pct,
            "paper_fee_pct": pos.entry_fee_pct,
            "slippage_source": pos.slippage_source,
            "slippage_model": SLIPPAGE_MODEL,
            "watch_wallet": pos.watch_wallet,
            "watch_reason": pos.watch_reason or None,
            "liquidity_usd": p.get("liquidity_usd"),
            "eligibility_eligible": (p.get("eligibility") or {}).get("eligible"),
            "time": now_str,
        })
        return pos

    def update_moonbag(self, pos: MoonbagPosition, current_price_usd: float,
                       *, momentum_score=None, volume_5m_usd=None,
                       defer_shadow_journal: bool = False) -> tuple[MoonbagPosition, dict | None]:
        """
        Evaluates current price against the Moonbag Exit Law (ladder v2):
        - Rungs at 2x/5x/10x sell their tranche (50%/10%/10% of original).
        - Trailing stop arms once the 2x rung fired; breach closes all.
        Phase 5: a stagnant position (aged, underwater, never
        progressed) journals a one-shot MOONBAG_TIME_STOP_SHADOW
        evidence row with hypothetical exit proceeds. Shadow only —
        governed exits are unchanged until evidence says otherwise.
        `momentum_score`/`volume_5m_usd` ride along as evidence when
        the worker's fresh scan supplies them; they never gate.
        `defer_shadow_journal=True` parks the shadow event on
        `self._pending_shadow_event` instead of logging it here, so
        the production worker can save state before journalling.
        A missing/non-finite/non-positive price is a no-op (never
        guess a price, never let NaN comparisons fire the ladder).
        """
        self._pending_shadow_event = None
        clean_current = _finite_or_none(current_price_usd)
        if clean_current is None or clean_current <= 0:
            return pos, None
        current_price_usd = clean_current
        pos.current_price_usd = current_price_usd
        pos.highest_price_usd = max(pos.highest_price_usd, current_price_usd)
        event = None
        # Exits charge the costs this position entered under (C2) —
        # never the constructing executor's current defaults, which
        # the worker recreates fresh each cycle.
        slip_pct, fee_pct = self._exit_costs(pos)
        haircut = (1.0 - slip_pct / 100.0) * (1.0 - fee_pct / 100.0)

        # Ladder v2 rungs (fractions of ORIGINAL tokens): 2x sells
        # 50% (principal extraction, unchanged doctrine), 5x/10x
        # scale out 10% each; the final 30% trails. Rung membership
        # replaces the old tokens>=99.9% once-only guard; legacy
        # positions (no rungs_fired, partial sale) self-migrate by
        # seeding the 2x rung. Proceeds are haircut by the costs
        # this position entered under; recovered_usd is CUMULATIVE
        # banked cash, and capital_recovered flips the first rung
        # cycle where cumulative banked >= initial stake.
        if not pos.rungs_fired and pos.tokens_remaining < pos.tokens_total * 0.999:
            pos.rungs_fired = [2.0]
        for multiple, frac in ((2.0, 0.50), (5.0, 0.10), (10.0, 0.10)):
            if multiple in pos.rungs_fired:
                continue
            if current_price_usd < pos.entry_price_usd * multiple:
                break
            sold_tokens = min(pos.tokens_total * frac, pos.tokens_remaining)
            if sold_tokens <= 0:
                pos.rungs_fired.append(multiple)
                continue
            pos.tokens_remaining -= sold_tokens
            proceeds = sold_tokens * current_price_usd * haircut
            pos.recovered_usd += proceeds
            pos.rungs_fired.append(multiple)
            if pos.recovered_usd >= pos.initial_amount_usd and not pos.capital_recovered:
                pos.capital_recovered = True
                pos.status = "FREE_MOONBAG"
            if multiple == 2.0:
                event = {
                    "action": "CAPITAL_RECOVERED_AT_2X",
                    "message": f"2x Hit! Sold 50% of {pos.symbol}. Recovered ${proceeds:.2f} after {slip_pct:.2f}% slippage + {fee_pct:.2f}% fees (initial ${pos.initial_amount_usd:.2f}). Remaining {pos.tokens_remaining:,.0f} tokens now trail the Moonbag stop.",
                    "recovered_usd": round(proceeds, 2),
                    "banked_total_usd": round(pos.recovered_usd, 2),
                    "rung_multiple": multiple,
                    "capital_fully_recovered": pos.capital_recovered,
                    "paper_slippage_pct": slip_pct,
                    "paper_fee_pct": fee_pct,
                    "slippage_source": getattr(pos, "slippage_source", "fallback"),
                    "slippage_model": SLIPPAGE_MODEL,
                }
                journal.log("MOONBAG_CAPITAL_RECOVERED", event)
            else:
                event = {
                    "action": f"TRANCHE_SOLD_AT_{int(multiple)}X",
                    "symbol": pos.symbol, "token": pos.symbol,
                    "address": pos.token_address,
                    "rung_multiple": multiple,
                    "entry_price_usd": pos.entry_price_usd,
                    "exit_price_usd": current_price_usd,
                    "sold_tokens": round(sold_tokens, 8),
                    "proceeds_usd": round(proceeds, 2),
                    "banked_total_usd": round(pos.recovered_usd, 2),
                    "tokens_remaining": pos.tokens_remaining,
                    "message": f"{multiple:.0f}x hit! Sold another slice of {pos.symbol} for ${proceeds:.2f} (after {slip_pct:.2f}% slippage + {fee_pct:.2f}% fees). Banked ${pos.recovered_usd:.2f} total; {pos.tokens_remaining:,.0f} tokens keep riding the trailing stop.",
                    "paper_slippage_pct": slip_pct,
                    "paper_fee_pct": fee_pct,
                    "slippage_source": getattr(pos, "slippage_source", "fallback"),
                    "slippage_model": SLIPPAGE_MODEL,
                }
                journal.log("MOONBAG_TRANCHE_SOLD", event)

        # Trailing ratchet (20% below highest reached). Armed once
        # the 2x rung has fired — NOT only once haircut proceeds
        # cover the stake: at exactly 2x the banked cash can land
        # cents under initial, and gating on that left a doubled
        # winner unprotected back to the hard stop. Once armed,
        # highest >= 2x entry so the floor already locks profit;
        # fully-recovered positions also floor at entry.
        if pos.capital_recovered or pos.rungs_fired:
            trailing_level = pos.highest_price_usd * 0.80
            if pos.capital_recovered:
                trailing_level = max(trailing_level, pos.entry_price_usd)
            pos.trailing_stop_usd = max(pos.trailing_stop_usd, trailing_level)

        # Level 3: Stop Breach Check
        if current_price_usd <= pos.trailing_stop_usd:
            pos.status = "CLOSED"
            remaining_val = pos.tokens_remaining * current_price_usd * haircut
            total_realized_usd = pos.recovered_usd + remaining_val
            net_profit_usd = total_realized_usd - pos.initial_amount_usd

            event = {
                "action": "MOONBAG_EXITED",
                # Identity fields (deep-audit): exit rows previously
                # carried no symbol/address, so trade history could
                # not say WHICH token closed.
                "symbol": pos.symbol, "token": pos.symbol,
                "address": pos.token_address,
                "entry_price_usd": pos.entry_price_usd,
                "exit_price_usd": current_price_usd,
                "initial_amount_usd": pos.initial_amount_usd,
                "exit_reason": "trailing_stop",
                "message": f"Trailing stop triggered for {pos.symbol} @ ${current_price_usd:.8f}. Net profit: ${net_profit_usd:+.2f} (after {slip_pct:.2f}% slippage + {fee_pct:.2f}% fees)",
                "net_profit_usd": net_profit_usd,
                "paper_slippage_pct": slip_pct,
                "paper_fee_pct": fee_pct,
                "slippage_source": getattr(pos, "slippage_source", "fallback"),
                "slippage_model": SLIPPAGE_MODEL,
            }
            journal.log("MOONBAG_EXITED", event)

        # Phase 5 shadow evaluation (after real exits, only while
        # still open): journal hypothetical time-stop proceeds once
        # per position so enforcement can later be decided on
        # evidence — hypothetical vs eventual real PnL per token.
        # All money math uses the trigger's sanitized snapshot, never
        # raw stored fields; a non-finite hypothetical (overflow from
        # corrupt magnitudes) suppresses the row instead of writing
        # invalid JSON numbers into the journal.
        if pos.status != "CLOSED" and not pos.time_stop_shadow_fired:
            trigger = _time_stop_shadow_trigger(pos, current_price_usd)
            if trigger is not None:
                remaining_val = (trigger["tokens_remaining"]
                                 * trigger["current_price_usd"] * haircut)
                hypothetical_total = trigger["recovered_usd"] + remaining_val
                hypothetical_net = hypothetical_total - trigger["initial_amount_usd"]
                if (math.isfinite(hypothetical_total)
                        and math.isfinite(hypothetical_net)):
                    volume_evidence = _finite_or_none(volume_5m_usd)
                    if volume_evidence is not None and volume_evidence < 0:
                        volume_evidence = None
                    shadow_event = {
                        "action": "TIME_STOP_SHADOW",
                        "symbol": pos.symbol, "token": pos.symbol,
                        "address": pos.token_address,
                        "entry_price_usd": trigger["entry_price_usd"],
                        "exit_price_usd": trigger["current_price_usd"],
                        "age_seconds": trigger["age_seconds"],
                        "multiple": trigger["multiple"],
                        "highest_multiple": trigger["highest_multiple"],
                        "momentum_score": _finite_or_none(momentum_score),
                        "volume_5m_usd": volume_evidence,
                        "hypothetical_proceeds_usd": round(hypothetical_total, 4),
                        "hypothetical_net_profit_usd": round(hypothetical_net, 4),
                        "initial_amount_usd": trigger["initial_amount_usd"],
                        "paper_slippage_pct": slip_pct,
                        "paper_fee_pct": fee_pct,
                        "slippage_source": getattr(pos, "slippage_source", "fallback"),
                        "slippage_model": SLIPPAGE_MODEL,
                        "message": (
                            f"Time-stop shadow for {pos.symbol}: aged "
                            f"{trigger['age_seconds'] / 3600:.1f}h at "
                            f"{trigger['multiple']:.2f}x (highest "
                            f"{trigger['highest_multiple']:.2f}x) — hypothetical "
                            f"net ${hypothetical_net:+.2f}. "
                            f"Shadow evidence only; ladder/stop still govern."),
                    }
                    if defer_shadow_journal:
                        # Worker journals after it persists state; if
                        # that save fails, the stored position still
                        # reads not-fired and the next cycle retries
                        # instead of duplicating the row.
                        self._pending_shadow_event = shadow_event
                        pos.time_stop_shadow_fired = True
                        pos.time_stop_shadow_at = trigger["at"]
                    else:
                        # Flags flip only AFTER the row is durably
                        # journalled: a failed log must not strand a
                        # fired flag with no evidence behind it.
                        journal.log("MOONBAG_TIME_STOP_SHADOW", shadow_event)
                        pos.time_stop_shadow_fired = True
                        pos.time_stop_shadow_at = trigger["at"]
                    if event is None:
                        event = shadow_event

        return pos, event
