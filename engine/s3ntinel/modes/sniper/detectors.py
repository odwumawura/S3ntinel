"""Explorer-sleeve detectors (Phase C3, vision §13.3/§9) —
mechanisms absorbed from Mem3rade's strategies.py (shadow donor;
its code is untouched, these are fresh S3ntinel implementations of
the proven gates):

- **bonding_curve**: very young Solana tokens on bonding-curve /
  graduated venues with rising 5m buy pressure (donor runs it in
  "degraded" DexScreener mode — no keyed PumpPortal feed needed).
- **migration**: tokens that just graduated to a real DEX pool
  (pair-age window as the graduation-age proxy, as in the donor).

**Assessed, not ported** (recorded in the hypothesis ledger):
- *momentum*: S3ntinel's worker discovery already hunts
  trending/boosted DexScreener tokens through the same scanner
  gates. A momentum sleeve would re-enter the same candidates
  with no independently measurable edge — double-counting, not
  discovery. Revisit if sleeve data ever shows a distinct
  momentum-shaped residue.
- *copy_trade* (Phase 4, ported after C3 assessment): a
  candidate-tier smart-money wallet (smartmoney.py scoring —
  realized expectancy after copy costs, dead bags as losses,
  minimum round trips) bought this mint recently. The signal is
  carried on the candidate (`smart_wallet_buy`); only the worker's
  research pass sets it, from the key-gated Helius polling the
  devwatch already uses. Inert without HELIUS_API_KEY.

Detectors are pure functions over a DetectorCandidate. Unknown
inputs (None / non-finite) make a candidate INELIGIBLE — the
donor's "unknown passes" defaults are deliberately not ported:
in shadow as in the governed lane, unknown is never safe.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable


@dataclass
class DetectorCandidate:
    """The micro-data slice a detector needs, adapted from a scan
    report (market cap preferred; fdv is the fallback proxy)."""
    chain: str = ""
    dex_id: str = ""
    market_cap_usd: float | None = None
    liquidity_usd: float | None = None
    age_seconds: float | None = None
    buys_5m: int | None = None
    sells_5m: int | None = None
    volume_5m_usd: float | None = None
    price_change_1h_pct: float | None = None
    # Phase 4 copy-trade signal (set only by the worker research
    # pass from smartmoney.recent_buy_signals — never from a scan
    # report): a candidate-tier scored wallet bought this mint.
    smart_wallet_buy: bool = False
    smart_wallet_expectancy_sol: float | None = None

    @classmethod
    def from_report(cls, report) -> "DetectorCandidate":
        def _f(v):
            try:
                f = float(v)
            except (TypeError, ValueError):
                return None
            return f if math.isfinite(f) else None

        def _i(v):
            f = _f(v)
            return int(f) if f is not None else None

        # True circulating market cap when the scan carried it;
        # fdv is the fallback proxy (donor gates on market cap).
        mcap = _f(getattr(report, "market_cap_usd", None))
        if mcap is None:
            mcap = _f(getattr(report, "fdv_usd", None))

        return cls(
            chain=str(getattr(report, "chain", "") or ""),
            dex_id=str(getattr(report, "dex_id", "") or ""),
            market_cap_usd=mcap,
            liquidity_usd=_f(getattr(report, "liquidity_usd", None)),
            age_seconds=_f(getattr(report, "pair_age_seconds", None)),
            buys_5m=_i(getattr(report, "buys_5m", None)),
            sells_5m=_i(getattr(report, "sells_5m", None)),
            volume_5m_usd=_f(getattr(report, "volume_5m_usd", None)),
            price_change_1h_pct=_f(getattr(report, "price_change_1h_pct", None)),
        )


# Donor gate defaults (Mem3rade strategies.py), named once here.
BONDING_VENUES = ("pumpfun", "pump.fun", "pumpswap", "raydium", "meteora")
BONDING_MIN_MARKET_CAP_USD = 50_000.0
BONDING_MIN_BUYERS_5M = 15
BONDING_MIN_VOLUME_5M_USD = 1_000.0
MAX_1H_DRAWDOWN_PCT = -15.0  # falling-knife guard, both detectors

MIGRATION_VENUES = ("raydium", "meteora", "pumpswap", "orca")
MIGRATION_MIN_AGE_SECONDS = 180.0     # settle window after graduation
MIGRATION_MAX_AGE_SECONDS = 1_800.0   # older than this is "too late"
MIGRATION_MIN_LIQUIDITY_USD = 20_000.0
MIGRATION_MIN_VOLUME_5M_USD = 5_000.0
MIGRATION_MIN_BUY_SELL_RATIO_5M = 1.2


def _missing(reasons: list[str], fields: dict[str, object]) -> bool:
    """Append one reason per unknown input; True when any is missing
    (candidate ineligible — unknown never passes a gate)."""
    missing = [name for name, v in fields.items() if v is None]
    for name in missing:
        reasons.append(f"{name} unknown")
    return bool(missing)


def evaluate_bonding_curve(c: DetectorCandidate) -> tuple[bool, list[str], float]:
    """(eligible, reasons, fit 0..1) — donor gates, fail-closed."""
    if c.chain.lower() != "solana":
        return False, ["not a Solana token"], 0.0
    r: list[str] = []
    if c.dex_id.lower() not in BONDING_VENUES:
        r.append(f"dex {c.dex_id} not a bonding-curve/graduated venue")
    if _missing(r, {"market_cap": c.market_cap_usd, "buys_5m": c.buys_5m,
                    "volume_5m": c.volume_5m_usd,
                    "price_change_1h": c.price_change_1h_pct}):
        return False, r, 0.0
    if c.market_cap_usd < BONDING_MIN_MARKET_CAP_USD:
        r.append(f"mcap ${c.market_cap_usd:,.0f} < min (dust)")
    if c.price_change_1h_pct < MAX_1H_DRAWDOWN_PCT:
        r.append(f"1h {c.price_change_1h_pct:+.1f}% below {MAX_1H_DRAWDOWN_PCT:.0f}% "
                 f"(falling knife)")
    if c.buys_5m < BONDING_MIN_BUYERS_5M:
        r.append(f"only {c.buys_5m} buyers/5m < min")
    if c.volume_5m_usd < BONDING_MIN_VOLUME_5M_USD:
        r.append(f"5m vol ${c.volume_5m_usd:,.0f} < min")
    fit = min(1.0, (c.buys_5m / 40.0) * 0.5
              + min(c.volume_5m_usd / 5_000.0, 1.0) * 0.5)
    return (len(r) == 0, r, fit)


def evaluate_migration(c: DetectorCandidate) -> tuple[bool, list[str], float]:
    """(eligible, reasons, fit 0..1) — donor gates, fail-closed.
    Pair age stands in for time-since-graduation (donor degraded
    mode): too fresh has not settled, too old is already priced."""
    if c.chain.lower() != "solana":
        return False, ["not a Solana token"], 0.0
    if c.dex_id.lower() not in MIGRATION_VENUES:
        return False, [f"dex {c.dex_id} is not a graduated pool"], 0.0
    r: list[str] = []
    if _missing(r, {"age": c.age_seconds, "liquidity": c.liquidity_usd,
                    "price_change_1h": c.price_change_1h_pct,
                    "volume_5m": c.volume_5m_usd,
                    "buys_5m": c.buys_5m, "sells_5m": c.sells_5m}):
        return False, r, 0.0
    age = c.age_seconds
    if age < MIGRATION_MIN_AGE_SECONDS:
        r.append(f"graduated {age:.0f}s ago (< {MIGRATION_MIN_AGE_SECONDS:.0f}s settle window)")
    if age > MIGRATION_MAX_AGE_SECONDS:
        r.append(f"graduated {age / 60:.0f}m ago (> {MIGRATION_MAX_AGE_SECONDS / 60:.0f}m, too late)")
    if c.liquidity_usd < MIGRATION_MIN_LIQUIDITY_USD:
        r.append(f"liq ${c.liquidity_usd:,.0f} < min")
    if c.price_change_1h_pct < MAX_1H_DRAWDOWN_PCT:
        r.append(f"1h {c.price_change_1h_pct:+.1f}% below {MAX_1H_DRAWDOWN_PCT:.0f}% "
                 f"(falling knife)")
    if c.volume_5m_usd < MIGRATION_MIN_VOLUME_5M_USD:
        r.append(f"5m vol ${c.volume_5m_usd:,.0f} < min")
    buys, sells = c.buys_5m, c.sells_5m
    if buys / max(sells, 1) < MIGRATION_MIN_BUY_SELL_RATIO_5M:
        r.append(f"buy/sell {buys}:{sells} < ratio min")
    fit = min(1.0, max(0.0,
                       min(c.volume_5m_usd / 10_000.0, 1.0) * 0.5
                       + (buys / max(buys + sells, 1)) * 0.5))
    return (len(r) == 0, r, fit)


# Copy-trade (Phase 4): the wallet signal itself is the thesis —
# a scored candidate wallet's recent buy — so the candidate gates
# are the safety floor only (known size, micro-exitable pool, not
# a falling knife). The learning question the sleeve answers is
# whether *following scored wallets* beats costs, so the detector
# deliberately does not re-impose bonding/migration shape gates.
COPY_MIN_LIQUIDITY_USD = 2_500.0  # micro-exit floor (Phase 3 creations)


def evaluate_copy_trade(c: DetectorCandidate) -> tuple[bool, list[str], float]:
    """(eligible, reasons, fit 0..1) — Phase 4 smart-money mirror.

    Eligible only with the worker-attached candidate-wallet buy
    signal plus a known, micro-exitable market. Unknown inputs
    make it ineligible (detector ethos): no signal, no entry.
    """
    if c.chain.lower() != "solana":
        return False, ["not a Solana token"], 0.0
    r: list[str] = []
    if not c.smart_wallet_buy:
        r.append("no candidate smart-wallet buy signal")
    if _missing(r, {"market cap": c.market_cap_usd,
                    "liquidity": c.liquidity_usd,
                    "price_change_1h": c.price_change_1h_pct}):
        return False, r, 0.0
    if c.liquidity_usd < COPY_MIN_LIQUIDITY_USD:
        r.append(f"liq ${c.liquidity_usd:,.0f} < min (micro-exit floor)")
    if c.price_change_1h_pct < MAX_1H_DRAWDOWN_PCT:
        r.append(f"1h {c.price_change_1h_pct:+.1f}% below {MAX_1H_DRAWDOWN_PCT:.0f}% "
                 f"(falling knife)")
    exp_sol = c.smart_wallet_expectancy_sol
    if exp_sol is None or isinstance(exp_sol, bool) \
            or not math.isfinite(float(exp_sol)):
        fit = 0.5
    else:
        fit = min(1.0, max(0.0, 0.5 + float(exp_sol) * 2.0))
    return (len(r) == 0, r, fit)


# Detector-backed sleeves the research plane can actually run.
# Everything else (momentum — see module docstring) is
# ledger-recorded assessment only; start_shadow rejects it.
DETECTORS: dict[str, Callable[[DetectorCandidate], tuple[bool, list[str], float]]] = {
    "bonding_curve": evaluate_bonding_curve,
    "migration": evaluate_migration,
    "copy_trade": evaluate_copy_trade,
}


def detector_available(detector_name: str) -> bool:
    return str(detector_name or "") in DETECTORS
