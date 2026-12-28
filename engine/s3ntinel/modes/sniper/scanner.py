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
    # True only when RugCheck's report actually contained both authority
    # fields (present-null = renounced is verified; absent = unknown).
    # Consumers (feed probe) must check this, not the raw None fields.
    authorities_verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _float_or(value: Any, default: float = 0.0) -> float:
    """Float coercion that survives DexScreener's nulls/strings (audit B9)."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _str_or(value: Any, default: str) -> str:
    if value is None:
        return default
    text = str(value)
    return text if text else default


def scan_onchain_token(token_address: str) -> TokenAuditReport:
    """
    Scans a token contract address across DexScreener and RugCheck.
    Computes liquidity, pair health, honeypot safety, and Rug Risk Score (0-100).

    Fail-closed (audit B1): unavailable upstream data is *unknown*, never
    treated as renounced/safe. If RugCheck cannot be reached, authorities
    are unverified and heavily penalised; if DexScreener cannot be
    reached, price/liquidity are unverified. A token can only score SAFE
    when the checks behind it actually ran.
    """
    clean_addr = token_address.strip()
    ua = {"User-Agent": "s3ntinel-sniper/1.0"}

    # 1. Query DexScreener for Pricing, Pairs & Liquidity
    dex_data: dict = {}
    dex_ok = False
    try:
        url = f"https://api.dexscreener.com/latest/dex/tokens/{clean_addr}"
        req = urllib.request.Request(url, headers=ua)
        with urllib.request.urlopen(req, timeout=8) as resp:
            dex_data = json.loads(resp.read().decode("utf-8"))
        dex_ok = isinstance(dex_data, dict)
    except Exception:
        dex_data = {}
        dex_ok = False

    raw_pairs = dex_data.get("pairs", []) if isinstance(dex_data, dict) else []
    pairs = [p for p in raw_pairs if isinstance(p, dict)] if isinstance(raw_pairs, list) else []
    # Highest-liquidity pair *for this token as baseToken*, not pairs[0]
    # (audit B7): DexScreener also returns pairs where the token is the
    # quote side (e.g. SOL/TOKEN) whose baseToken is a different asset —
    # picking by liquidity alone could report SOL's name/price for the
    # token being audited. Prefer baseToken matches; fall back to all
    # pairs only when none match (shape variations across chains).
    def _base_address(pair: dict) -> str:
        return str((pair.get("baseToken") or {}).get("address") or "").lower()

    own_pairs = [p for p in pairs if _base_address(p) == clean_addr.lower()]
    pool = own_pairs or pairs
    best_pair = (
        max(pool, key=lambda p: _float_or((p.get("liquidity") or {}).get("usd")))
        if pool else {}
    )
    if not pairs:
        dex_ok = False

    name = _str_or((best_pair.get("baseToken") or {}).get("name"), "Unknown Token")
    symbol = _str_or((best_pair.get("baseToken") or {}).get("symbol"), "MEME")
    chain = _str_or(best_pair.get("chainId"), "solana" if not clean_addr.startswith("0x") else "evm")
    price_usd = _float_or(best_pair.get("priceUsd"))
    liquidity_usd = _float_or((best_pair.get("liquidity") or {}).get("usd"))
    fdv_usd = _float_or(best_pair.get("fdv"))
    volume_24h = _float_or((best_pair.get("volume") or {}).get("h24"))
    pair_address = _str_or(best_pair.get("pairAddress"), "")
    dex_id = _str_or(best_pair.get("dexId"), "raydium" if chain == "solana" else "uniswap")

    # 2. Query RugCheck for Mint, Freeze, and Authority Checks (Solana / EVM)
    rug_data: dict = {}
    rug_ok = False
    rug_error: str | None = None
    try:
        url = f"https://api.rugcheck.xyz/v1/tokens/{clean_addr}/report"
        req = urllib.request.Request(url, headers=ua)
        with urllib.request.urlopen(req, timeout=8) as resp:
            rug_data = json.loads(resp.read().decode("utf-8"))
        rug_ok = isinstance(rug_data, dict)
    except urllib.error.HTTPError as e:
        rug_error = f"HTTP {e.code}"
        rug_data = {}
        rug_ok = False
    except Exception as e:
        rug_error = type(e).__name__
        rug_data = {}
        rug_ok = False

    # Authority fields live under "tokenInfo" in RugCheck's report shape;
    # other shapes put them under "token" or at top level — check all
    # three, and distinguish "key present, value null" (= renounced,
    # verified) from "key absent" (= unknown, NOT renounced). The old
    # parser read only "token", missed tokenInfo entirely, and scored
    # the resulting None as renounced — fail-open (fixed in M2.1 after
    # the feed probe flagged unknown-authority reports).
    def _authority(key: str) -> tuple[bool, Any]:
        for container in (rug_data.get("tokenInfo"), rug_data.get("token"), rug_data):
            if isinstance(container, dict) and key in container:
                return True, container.get(key)
        return False, None

    mint_found, mint_auth = _authority("mintAuthority")
    freeze_found, freeze_auth = _authority("freezeAuthority")
    authorities_verified = bool(rug_ok and mint_found and freeze_found)

    # Fallback to tokenMeta if name wasn't in DexScreener
    if name == "Unknown Token" and rug_ok:
        meta = rug_data.get("tokenMeta", {}) or {}
        name = _str_or(meta.get("name"), "Unknown Token")
        symbol = _str_or(meta.get("symbol"), "MEME")

    # 3. Calculate Rug Risk Score (0 = Clean/Safe, 100 = Fatal Trap)
    score = 10
    red_flags = []
    green_flags = []

    # Unknown-source penalties (+70 each) deliberately reach the executor's
    # hard block (>= 80 with the base 10): MoonbagSniperExecutor approves
    # anything below 80, so a merely "cast aside by the worker" score of
    # 60 would still let an unaudited token through the /api/sniper/execute
    # path. Unverified must mean blocked at every gate, not just alerted.
    if not dex_ok:
        score += 70
        red_flags.append("DexScreener data unavailable — price and liquidity unverified.")

    if not rug_ok:
        # Unknown authorities are NOT renounced authorities (audit B1).
        score += 70
        detail = f" ({rug_error})" if rug_error else ""
        red_flags.append(f"RugCheck unavailable{detail} — mint/freeze authorities UNVERIFIED (unknown is not renounced).")
    elif not authorities_verified:
        # Report parsed, but authority keys were absent (shape drift or
        # truncated payload). Absent is NOT renounced: block exactly
        # like unavailable (base 10 + 70 reaches the executor hard block).
        score += 70
        red_flags.append("RugCheck report missing mint/freeze authority fields — UNVERIFIED (unknown is not renounced).")
    else:
        # Check Mint Authority (Can developer print infinite supply?)
        if mint_auth is not None:
            score += 35
            red_flags.append("Mint Authority is ACTIVE — creator can inflate supply infinitely.")
        else:
            green_flags.append("Mint Authority Renounced — no new tokens can be printed.")

        # Check Freeze Authority (Honeypot risk — can developer freeze buyer wallets?)
        if freeze_auth is not None:
            score += 40
            red_flags.append("Freeze Authority is ACTIVE — creator can blacklist or freeze holder wallets.")
        else:
            green_flags.append("No Freeze Authority — wallets cannot be frozen.")

    is_honeypot = freeze_auth is not None

    # Check Liquidity Pool Depth
    if liquidity_usd < 5_000 and liquidity_usd > 0:
        score += 25
        red_flags.append(f"Dangerously low liquidity (${liquidity_usd:,.0f}) — severe slippage risk.")
    elif liquidity_usd >= 50_000:
        green_flags.append(f"Solid liquidity pool (${liquidity_usd:,.0f}) available for trading.")

    # Check Age / Top Holders (only meaningful when RugCheck responded)
    if rug_ok:
        markets = rug_data.get("markets", []) or []
        if markets and isinstance(markets[0], dict):
            lp_raw = markets[0].get("lp", {})
            lp = lp_raw if isinstance(lp_raw, dict) else {}
            lp_locked_pct = _float_or(lp.get("lpLockedPct"))
            if lp_locked_pct > 80.0:
                green_flags.append(f"Liquidity pool is {lp_locked_pct:.0f}% burned or locked.")
            elif lp_locked_pct < 20.0 and liquidity_usd > 0:
                score += 20
                red_flags.append("Liquidity pool is NOT locked — developer can remove liquidity (rug pull).")
        else:
            score += 20
            red_flags.append("RugCheck returned no market/LP data — lock status unverified.")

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
        authorities_verified=authorities_verified,
    )
