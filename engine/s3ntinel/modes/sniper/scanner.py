from __future__ import annotations
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any


@dataclass
class TokenAuditReport:
    address: str
    name: str
    symbol: str
    chain: str
    price_usd: float
    liquidity_usd: float
    fdv_usd: float
    volume_24h_usd: float
    pair_address: str
    dex_id: str
    risk_score: int  # 0 to 100
    risk_level: str  # SAFE | CAUTION | RISKY | CRITICAL_RUG
    mint_authority: str | None
    freeze_authority: str | None
    is_honeypot: bool
    red_flags: list[str]
    green_flags: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def scan_onchain_token(token_address: str) -> TokenAuditReport:
    """
    Scans a token contract address across DexScreener and RugCheck.
    Computes liquidity, pair health, honeypot safety, and Rug Risk Score (0-100).
    """
    clean_addr = token_address.strip()
    ua = {"User-Agent": "s3ntinel-sniper/1.0"}

    # 1. Query DexScreener for Pricing, Pairs & Liquidity
    dex_data: dict = {}
    try:
        url = f"https://api.dexscreener.com/latest/dex/tokens/{clean_addr}"
        req = urllib.request.Request(url, headers=ua)
        with urllib.request.urlopen(req, timeout=8) as resp:
            dex_data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        pass

    pairs = dex_data.get("pairs", [])
    best_pair = pairs[0] if pairs else {}

    name = best_pair.get("baseToken", {}).get("name", "Unknown Token")
    symbol = best_pair.get("baseToken", {}).get("symbol", "MEME")
    chain = best_pair.get("chainId", "solana" if not clean_addr.startswith("0x") else "evm")
    price_usd = float(best_pair.get("priceUsd", 0.0))
    liquidity_usd = float(best_pair.get("liquidity", {}).get("usd", 0.0))
    fdv_usd = float(best_pair.get("fdv", 0.0))
    volume_24h = float(best_pair.get("volume", {}).get("h24", 0.0))
    pair_address = best_pair.get("pairAddress", "")
    dex_id = best_pair.get("dexId", "raydium" if chain == "solana" else "uniswap")

    # 2. Query RugCheck for Mint, Freeze, and Authority Checks (Solana / EVM)
    rug_data: dict = {}
    try:
        url = f"https://api.rugcheck.xyz/v1/tokens/{clean_addr}/report"
        req = urllib.request.Request(url, headers=ua)
        with urllib.request.urlopen(req, timeout=8) as resp:
            rug_data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        pass

    token_info = rug_data.get("token", {})
    mint_auth = token_info.get("mintAuthority")
    freeze_auth = token_info.get("freezeAuthority")

    # Fallback to tokenMeta if name wasn't in DexScreener
    if name == "Unknown Token":
        name = rug_data.get("tokenMeta", {}).get("name", "Unknown Token")
        symbol = rug_data.get("tokenMeta", {}).get("symbol", "MEME")

    # 3. Calculate Rug Risk Score (0 = Clean/Safe, 100 = Fatal Trap)
    score = 10
    red_flags = []
    green_flags = []

    # Check Mint Authority (Can developer print infinite supply?)
    if mint_auth is not None:
        score += 35
        red_flags.append("Mint Authority is ACTIVE — creator can inflate supply infinitely.")
    else:
        green_flags.append("Mint Authority Renounced — no new tokens can be printed.")

    # Check Freeze Authority (Honeypot risk — can developer freeze buyer wallets?)
    is_honeypot = False
    if freeze_auth is not None:
        score += 40
        is_honeypot = True
        red_flags.append("Freeze Authority is ACTIVE — creator can blacklist or freeze holder wallets.")
    else:
        green_flags.append("No Freeze Authority — wallets cannot be frozen.")

    # Check Liquidity Pool Depth
    if liquidity_usd < 5_000 and liquidity_usd > 0:
        score += 25
        red_flags.append(f"Dangerously low liquidity (${liquidity_usd:,.0f}) — severe slippage risk.")
    elif liquidity_usd >= 50_000:
        green_flags.append(f"Solid liquidity pool (${liquidity_usd:,.0f}) available for trading.")

    # Check Age / Top Holders
    markets = rug_data.get("markets", [])
    if markets:
        lp = markets[0].get("lp", {})
        lp_locked_pct = float(lp.get("lpLockedPct", 0.0))
        if lp_locked_pct > 80.0:
            green_flags.append(f"Liquidity pool is {lp_locked_pct:.0f}% burned or locked.")
        elif lp_locked_pct < 20.0 and liquidity_usd > 0:
            score += 20
            red_flags.append("Liquidity pool is NOT locked — developer can remove liquidity (rug pull).")

    score = max(0, min(100, score))

    if score <= 25:
        risk_level = "SAFE"
    elif score <= 50:
        risk_level = "CAUTION"
    elif score <= 75:
        risk_level = "RISKY"
    else:
        risk_level = "CRITICAL_RUG"

    return TokenAuditReport(
        address=clean_addr,
        name=name,
        symbol=symbol,
        chain=chain,
        price_usd=price_usd,
        liquidity_usd=liquidity_usd,
        fdv_usd=fdv_usd,
        volume_24h_usd=volume_24h,
        pair_address=pair_address,
        dex_id=dex_id,
        risk_score=score,
        risk_level=risk_level,
        mint_authority=mint_auth,
        freeze_authority=freeze_auth,
        is_honeypot=is_honeypot,
        red_flags=red_flags,
        green_flags=green_flags,
    )
