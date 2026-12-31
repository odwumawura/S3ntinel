from __future__ import annotations
import concurrent.futures
import json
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


def hunt_safe_memecoins(
    min_liquidity_usd: float = 8_000.0,
    max_risk_score: int = 35,
    max_results: int = 4,
) -> list[TokenAuditReport]:
    """
    Autonomously hunts for fresh trending tokens and runs an Anti-Rug Audit.
    Returns only tokens that pass honeypot, mint, and liquidity safety filters,
    ranked by momentum (profit hunt: safety gates, momentum orders).
    """
    candidates = fetch_latest_dex_tokens(limit=12)
    if not candidates:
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
            if report.liquidity_usd < min_liquidity_usd:
                return None
            return report
        except Exception:
            return None

    # Audit up to 8 candidates concurrently
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        futures = [executor.submit(_audit, c) for c in candidates[:8]]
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
