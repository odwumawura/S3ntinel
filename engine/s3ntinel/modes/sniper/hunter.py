from __future__ import annotations
import concurrent.futures
import json
import math
import urllib.request
from typing import Any
from s3ntinel.modes.sniper.scanner import TokenAuditReport, scan_onchain_token


def fetch_latest_dex_tokens(limit: int = 15) -> list[dict[str, Any]]:
    """Fetches trending and newly boosted token addresses from DexScreener."""
    ua = {"User-Agent": "s3ntinel-hunter/1.0"}
    candidates: list[dict[str, Any]] = []

    # Source 1: Top boosted trending tokens
    try:
        url = "https://api.dexscreener.com/token-boosts/top/v1"
        req = urllib.request.Request(url, headers=ua)
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for item in data[:limit]:
                addr = item.get("tokenAddress")
                chain = item.get("chainId")
                if addr and chain == "solana":
                    candidates.append({"address": addr, "source": "dex_boosted"})
    except Exception:
        pass

    # Source 2: Latest token profiles
    try:
        url = "https://api.dexscreener.com/token-profiles/latest/v1"
        req = urllib.request.Request(url, headers=ua)
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for item in data[:limit]:
                addr = item.get("tokenAddress")
                chain = item.get("chainId")
                if addr and chain == "solana" and not any(c["address"] == addr for c in candidates):
                    candidates.append({"address": addr, "source": "dex_latest"})
    except Exception:
        pass

    return candidates


def fetch_creation_candidates(limit: int = 8) -> list[dict[str, Any]]:
    """Newest pump.fun creations (Phase 3 early feed).

    The boosted/latest sources are already-promoted tokens; this
    feed surfaces coins at creation (still on the bonding curve,
    `complete` false) so the audit + detectors can evaluate them
    in the first minutes of life. Defensive parse of the public
    frontend API shape — anything unexpected degrades to fewer
    candidates, never an exception into the hunt. Fail-soft [].

    Latency honesty: this is polling, not slot-0 infrastructure.
    "Early" here means minutes-plus-indexing-lag, and the audit
    (DexScreener pair + RugCheck + sell-sim) still decides —
    most brand-new coins will fail it, as they should.
    """
    ua = {"User-Agent": "s3ntinel-hunter/1.0"}
    url = ("https://frontend-api.pump.fun/coins?offset=0&limit=50"
           "&sort=created_timestamp&order=DESC&includeNsfw=false")
    try:
        req = urllib.request.Request(url, headers=ua)
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        mint = item.get("mint")
        if not mint or mint in seen:
            continue
        if item.get("complete") or item.get("nsfw"):
            continue  # graduated (Raydium-covered) or NSFW: not this feed
        seen.add(mint)
        out.append({"address": mint, "source": "pumpfun_creation",
                    "name": item.get("name"), "symbol": item.get("symbol")})
        if len(out) >= limit:
            break
    return out


def hunt_safe_memecoins(
    min_liquidity_usd: float = 8_000.0,
    max_risk_score: int = 35,
    max_results: int = 4,
    creation_min_liquidity_usd: float = 2_500.0,
) -> list[TokenAuditReport]:
    """
    Autonomously hunts for fresh trending tokens and runs an Anti-Rug Audit.
    Returns only tokens that pass honeypot, mint, and liquidity safety filters,
    ranked by momentum (profit hunt: safety gates, momentum orders).
    Pool (Phase 3): top boosted DexScreener candidates + newest
    pump.fun creations, deduped; creation coins use the lower
    creation liquidity floor (bonding curves start near zero).
    """
    candidates = fetch_latest_dex_tokens(limit=12)
    seen = {c["address"] for c in candidates[:6]}
    pool = candidates[:6] + [c for c in fetch_creation_candidates(limit=6)
                             if c["address"] not in seen]
    if not pool:
        return []

    verified_safe: list[TokenAuditReport] = []

    def _audit(c: dict) -> TokenAuditReport | None:
        try:
            report = scan_onchain_token(c["address"])
            # Safety gate filters:
            if report.is_honeypot:
                return None
            if report.risk_score > max_risk_score:
                return None
            floor = (creation_min_liquidity_usd
                     if c.get("source") == "pumpfun_creation"
                     else min_liquidity_usd)
            if report.liquidity_usd < floor:
                return None
            return report
        except Exception:
            return None

    # Audit the pool (<=12) concurrently
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        futures = [executor.submit(_audit, c) for c in pool]
        for f in concurrent.futures.as_completed(futures):
            res = f.result()
            if res is not None:
                verified_safe.append(res)

    # Profit hunt (owner): the safety gates above are absolute — a
    # surging honeypot still never appears. Among survivors, rank by
    # momentum so tokens actually moving surface first and dumping
    # ones sink. Unknown momentum (None) ranks below every measured
    # token. Ties: safer first, then deeper liquidity.
    verified_safe.sort(key=lambda x: (
        getattr(x, "momentum_score", None) is None,
        -(getattr(x, "momentum_score", None) or 0.0),
        x.risk_score,
        -x.liquidity_usd,
    ))
    return verified_safe[:max_results]


def hunt_trending_tokens(max_results: int = 8) -> list[TokenAuditReport]:
    """Trending view (owner: 'can we have two?'): DexScreener's hot
    list in SOURCE order — boosted rank first, then newest profiles —
    with each token still audited so its risk chip is honest. No
    momentum sort and no risk/liquidity gates: this tab shows what
    is trending, labelled, for the user to judge. The one hard line
    shared with the profit hunt: confirmed honeypots (sell-sim
    failed) are excluded — a known trap is never presented as a
    candidate in either view. Audit failures are skipped.
    """
    candidates = fetch_latest_dex_tokens(limit=12)
    if not candidates:
        return []

    def _audit(c: dict) -> TokenAuditReport | None:
        try:
            report = scan_onchain_token(c["address"])
        except Exception:
            return None
        if report.is_honeypot:
            return None
        return report

    # executor.map preserves source order (unlike as_completed).
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        audited = list(executor.map(_audit, candidates[:max_results]))
    return [r for r in audited if r is not None][:max_results]


def hunt_early_candidates(max_audits: int = 6,
                          min_liquidity_usd: float = 2_500.0,
                          exclude_addresses=None) -> list[TokenAuditReport]:
    """Audited early creations for the RESEARCH PLANE (Phase 3).

    The worker's research pass feeds these (minus governed gems
    already audited this cycle) into the bonding-curve/migration
    shadow detectors — evidence gathering on creation-window
    coins the governed path (liq >= $8-10k) structurally cannot
    see yet. No risk ceiling here: detectors gate in shadow.
    Hard lines shared with every view: confirmed honeypots are
    excluded, price must be finite-positive, liquidity must clear
    the micro-exit floor. The governed lane never consumes this
    list directly.
    """
    exclude = {a for a in (exclude_addresses or ()) if a}
    candidates = [c for c in fetch_creation_candidates(limit=max_audits + 4)
                  if c["address"] not in exclude][:max_audits]
    if not candidates:
        return []

    def _audit(c: dict) -> TokenAuditReport | None:
        try:
            report = scan_onchain_token(c["address"])
            if report.is_honeypot:
                return None
            price = float(getattr(report, "price_usd", 0) or 0)
            if not (math.isfinite(price) and price > 0):
                return None
            if float(getattr(report, "liquidity_usd", 0) or 0) < min_liquidity_usd:
                return None
            return report
        except Exception:
            return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        audited = list(executor.map(_audit, candidates))
    return [r for r in audited if r is not None]
