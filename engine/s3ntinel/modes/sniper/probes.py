"""Meme safety probes (Phase C1, vision §13.1) — mechanisms absorbed
from Mem3rade (shadow donor; its code is untouched, these are fresh
S3ntinel implementations of the proven checks):

- **Jupiter sell-sim**: simulate SOL -> token -> SOL round trip via
  Jupiter's quote API. A token whose sell quote fails, or whose
  round trip returns <= 50% of input, cannot be exited — honeypot
  class. No buy quote at all means Jupiter cannot route the token:
  exit is *unknown*, and unknown blocks (scanner law).
- **Token-2022 danger**: RugCheck named risks for dangerous mint
  extensions (transfer fee / hook, permanent delegate, pausable,
  non-transferable, default-frozen) — each can tax, block, or seize
  sells after entry.
- **Holder/creator evidence**: top-10 concentration and creator
  holdings from RugCheck's topHolders, for the approval screens.

Everything here is fail-closed and never raises: transport or
shape problems degrade to "unknown", which the scanner scores as
blocked. Parsers are pure functions over already-fetched JSON so
they unit-test offline.
"""
from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

SOL_MINT = "So11111111111111111111111111111111111111112"
BUY_LAMPORTS = 10_000_000  # 0.01 SOL simulated buy
ROUNDTRIP_MIN_PCT = 50.0   # sell must return >50% of input to be exitable
IMPACT_FLAG_PCT = 5.0      # sell-side price impact warning line

# Host history (Mem3rade donor note): quote-api.jup.ag/v6 was sunset
# in favor of lite-api.jup.ag/swap/v1 — try lite first, v6 fallback.
JUP_HOSTS = [
    "https://lite-api.jup.ag/swap/v1",
    "https://quote-api.jup.ag/v6",
]

# Token-2022 dangerous extension keywords in RugCheck risk names
# (permanent delegate can move/burn ANY holder's tokens; transfer
# hook/pausable can block sells; transfer fee is a mutable hidden
# tax; non-transferable / default-frozen are permanent honeypots).
_TOKEN2022_DANGER_KEYWORDS = (
    "transfer fee", "transfer hook", "permanent delegate",
    "non-transferable", "nontransferable", "pausable",
    "default account state",
)


def _float_or(value: Any) -> float | None:
    if isinstance(value, bool):
        return None  # JSON true/false is never a valid amount/percent
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def jupiter_quote(input_mint: str, output_mint: str, amount_raw: int,
                  slippage_bps: int = 150, timeout: float = 6) -> dict | None:
    """Raw Jupiter quote dict (outAmount, priceImpactPct, ...) or
    None when no host can quote the pair. Never raises."""
    params = urllib.parse.urlencode({
        "inputMint": input_mint, "outputMint": output_mint,
        "amount": int(amount_raw), "slippageBps": int(slippage_bps),
    })
    for base in JUP_HOSTS:
        try:
            req = urllib.request.Request(
                f"{base}/quote?{params}",
                headers={"Accept": "application/json",
                         "User-Agent": "s3ntinel-sniper/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and data.get("outAmount"):
                return data
        except urllib.error.HTTPError as e:
            # No-route (400/404/422) is a property of the pair, not
            # the host — don't burn a second timed-out call on the
            # fallback for the common unknown case. 429/5xx may be
            # host-specific: fall through to the next host.
            if e.code in (400, 404, 422):
                return None
            continue
        except Exception:
            continue  # next host might know the pair
    return None


def quote_price_impact_pct(quote: dict | None) -> float | None:
    """priceImpactPct from a quote dict -> PERCENT (None-safe).
    Jupiter versions differ: fraction (0.01 = 1%) vs percent (2.5)."""
    if not isinstance(quote, dict):
        return None
    f = _float_or(quote.get("priceImpactPct"))
    if f is None:
        return None
    return f * 100.0 if f <= 1.0 else f


def run_sell_sim(token_mint: str, *, timeout: float = 6) -> dict[str, Any]:
    """Simulated SOL -> token -> SOL round trip. Never raises.

    Returns {"status": pass|fail|unknown, "roundtrip_pct": float|None,
    "impact_pct": float|None, "reason": str}. "fail" = buy quoted but
    the sell is blocked or returns <= ROUNDTRIP_MIN_PCT of input
    (honeypot class). "unknown" = Jupiter cannot quote the token at
    all, so exitability is unverified — scored as blocked upstream.
    """
    try:
        buy = jupiter_quote(SOL_MINT, token_mint, BUY_LAMPORTS,
                            slippage_bps=50, timeout=timeout)
        if not buy:
            return {"status": "unknown", "roundtrip_pct": None,
                    "impact_pct": None, "reason": "no buy quote from Jupiter"}
        bout = _float_or(buy.get("outAmount"))
        if not bout or int(bout) <= 0:
            return {"status": "unknown", "roundtrip_pct": None,
                    "impact_pct": None, "reason": "no buy output quoted"}
        sell = jupiter_quote(token_mint, SOL_MINT, int(bout),
                             slippage_bps=900, timeout=timeout)
        if not sell:
            return {"status": "fail", "roundtrip_pct": None,
                    "impact_pct": None, "reason": "sell quote failed"}
        sout = _float_or(sell.get("outAmount"))
        if sout is None:
            return {"status": "fail", "roundtrip_pct": None,
                    "impact_pct": quote_price_impact_pct(sell),
                    "reason": "sell quote malformed"}
        pct = sout / float(BUY_LAMPORTS) * 100.0
        impact = quote_price_impact_pct(sell)
        if pct <= ROUNDTRIP_MIN_PCT:
            return {"status": "fail", "roundtrip_pct": round(pct, 1),
                    "impact_pct": impact,
                    "reason": f"round trip returns {pct:.0f}% of input"}
        return {"status": "pass", "roundtrip_pct": round(pct, 1),
                "impact_pct": impact, "reason": "round trip quoted"}
    except Exception as e:  # fail-closed: probe errors become unknown
        return {"status": "unknown", "roundtrip_pct": None,
                "impact_pct": None, "reason": f"probe error: {type(e).__name__}"}


def parse_rugcheck_probes(rug_data: dict | None) -> dict[str, Any]:
    """Pure parser: Token-2022 danger + holder/creator evidence from
    a RugCheck full report dict. Unknown stays None (never guessed).
    """
    out: dict[str, Any] = {
        "token_2022_danger": None,
        "danger_extensions": [],
        "top10_holder_pct": None,
        "top1_holder_pct": None,
        "creator_address": None,
        "creator_holdings_pct": None,
        "holders_verified": False,
        # C4 dev-watch assignment inputs (donor priority: creator >
        # insider > largest holder). Owner addresses only; None when
        # the payload carries no such holder.
        "top_holder_address": None,
        "insider_address": None,
    }
    if not isinstance(rug_data, dict) or not rug_data:
        return out

    risks = rug_data.get("risks")
    if isinstance(risks, list):
        names = [str(r.get("name") or "").lower() for r in risks
                 if isinstance(r, dict)]
        hits = sorted({kw for kw in _TOKEN2022_DANGER_KEYWORDS
                       if any(kw in n for n in names)})
        out["danger_extensions"] = hits
        out["token_2022_danger"] = bool(hits)

    holders = rug_data.get("topHolders")
    if isinstance(holders, list) and holders:
        pairs: list[tuple[str, float]] = []
        creator = rug_data.get("creator")
        for h in holders:
            if not isinstance(h, dict):
                continue
            pct = None
            for key in ("pct", "percent", "percentage"):
                if h.get(key) is not None:
                    pct = _float_or(h.get(key))
                    break
            if pct is None:
                continue
            owner = str(h.get("owner") or h.get("address") or h.get("wallet") or "").strip()
            pairs.append((owner, max(0.0, min(100.0, pct))))
            # C4: first flagged insider holder (donor watch tier 2).
            if out["insider_address"] is None and owner and h.get("insider"):
                out["insider_address"] = owner
        pcts = [pct for _, pct in pairs]
        if pcts and max(pcts) <= 1.0 and sum(pcts) <= 1.0:
            # Fraction-shaped values (0.05 = 5%): RugCheck surfaces
            # vary by endpoint version. Percent-shaped pass through.
            # (A genuinely hyper-dispersed token with top-10 < 1% in
            # percent units would be mis-scaled — far rarer than the
            # fraction shape, and the error errs toward caution.)
            pairs = [(o, pct * 100.0) for o, pct in pairs]
            pcts = [pct for _, pct in pairs]
        creator_pct: float | None = None
        if creator:
            for owner, pct in pairs:
                if owner == str(creator):
                    creator_pct = (creator_pct or 0.0) + pct
        if pcts:
            pcts_sorted = sorted(pcts, reverse=True)
            out["holders_verified"] = True
            out["top10_holder_pct"] = round(sum(pcts_sorted[:10]), 1)
            out["top1_holder_pct"] = round(pcts_sorted[0], 1)
            top_owner = max(pairs, key=lambda p: p[1])[0] if pairs else ""
            if top_owner:
                out["top_holder_address"] = top_owner
            if isinstance(creator, str) and creator:
                out["creator_address"] = creator
                out["creator_holdings_pct"] = (
                    round(creator_pct, 1) if creator_pct is not None else None)
    else:
        creator = rug_data.get("creator")
        if isinstance(creator, str) and creator:
            out["creator_address"] = creator
    return out


# ---------------------------------------------------------------------------
# C2 slippage realism (vision §13.2) — mechanisms absorbed from
# Mem3rade's execution.paper (donor untouched): a liquidity-aware
# CPMM slippage estimate, plus real Jupiter route impact for the
# exact trade amount when a route exists. S3ntinel's flat 2.5% + 1%
# haircut survives only as the explicit fallback when neither a
# quote nor pool liquidity is available.
# ---------------------------------------------------------------------------

def estimate_slippage_pct(size_usd: float, liquidity_usd: float,
                          overhead_pct: float = 0.3,
                          impact_multiplier: float = 1.5,
                          fallback_pct: float = 2.5) -> float:
    """Liquidity-aware slippage estimate, PERCENT, one-way.

    Constant-product price impact for spending `size_usd` into a pool
    with total liquidity `liquidity_usd` (both sides) is
    size / (liquidity/2). We add a routing overhead constant and
    multiply the raw impact to cover adverse selection between
    signal and fill (the price moves while we act). Clamped to
    [0.1, 50]; falls back to the fixed estimate when liquidity is
    unknown, zero, negative, or non-finite (NaN never propagates).
    """
    try:
        fb = float(fallback_pct)
    except (TypeError, ValueError):
        fb = 2.5
    if not math.isfinite(fb) or fb < 0:
        fb = 2.5
    fb = max(0.1, min(50.0, fb))
    try:
        size = float(size_usd)
        liq = float(liquidity_usd)
        overhead = float(overhead_pct)
        mult = float(impact_multiplier)
    except (TypeError, ValueError):
        return fb
    if not (math.isfinite(size) and math.isfinite(liq)
            and math.isfinite(overhead) and math.isfinite(mult)):
        return fb
    if liq > 0:
        impact_pct = (size / (liq / 2.0) * 100.0) if size > 0 else 0.0
        est = overhead + mult * impact_pct
    else:
        est = fb
    if not math.isfinite(est):
        return fb
    return max(0.1, min(50.0, est))


_SOL_PRICE_CACHE: dict[str, Any] = {"ts": 0.0, "px": None}


def sol_price_usd(*, timeout: float = 6) -> float | None:
    """Live SOL/USD from DexScreener's SOL-mint pairs, 60s cache
    (mirrors the donor). Only pairs whose BASE token is SOL itself
    qualify — DexScreener's priceUsd prices the base token, so a
    meme/SOL pair would otherwise report the memecoin's price as
    "SOL/USD" and corrupt lamport conversions downstream. Returns
    the last cached value when a refresh fails, else None. Never
    raises."""
    now = time.time()
    cached = _SOL_PRICE_CACHE.get("px")
    if isinstance(cached, float) and cached > 0 \
            and now - float(_SOL_PRICE_CACHE.get("ts") or 0.0) < 60:
        return cached
    try:
        req = urllib.request.Request(
            f"https://api.dexscreener.com/latest/dex/tokens/{SOL_MINT}",
            headers={"Accept": "application/json",
                     "User-Agent": "s3ntinel-sniper/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for pair in (data.get("pairs") or []):
            if not isinstance(pair, dict):
                continue
            base = pair.get("baseToken") or {}
            if str(base.get("address") or "") != SOL_MINT:
                continue  # priceUsd would price some other token
            px = _float_or(pair.get("priceUsd"))
            if px and px > 0:
                _SOL_PRICE_CACHE["px"] = px
                _SOL_PRICE_CACHE["ts"] = now
                return px
    except Exception:
        pass  # stale cache below is better than no price at all
    return cached if (isinstance(cached, float) and cached > 0) else None


def quote_buy_impact_pct(token_mint: str, amount_usd: float, *,
                         sol_price: float | None = None,
                         timeout: float = 6) -> float | None:
    """Real Jupiter buy-route price impact (PERCENT) for spending
    exactly `amount_usd` on this Solana token, or None when there is
    no route / no SOL price. Pool fees sit inside Jupiter's
    outAmount, so a fill priced with this impact must NOT add a dex
    fee again (donor broker semantics). Never raises."""
    try:
        amt = float(amount_usd)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(amt) or amt <= 0:
        return None
    px = sol_price_usd(timeout=timeout) if sol_price is None else sol_price
    try:
        px_f = float(px) if px is not None else None
    except (TypeError, ValueError):
        return None
    if px_f is None or not math.isfinite(px_f) or px_f <= 0:
        return None
    lamports = int(amt / px_f * 1_000_000_000)
    if lamports <= 0:
        return None
    quote = jupiter_quote(SOL_MINT, token_mint, lamports,
                          slippage_bps=150, timeout=timeout)
    return quote_price_impact_pct(quote)
