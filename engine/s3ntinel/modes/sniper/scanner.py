from __future__ import annotations
import json
import math
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any

from s3ntinel.modes.sniper.probes import parse_rugcheck_probes, run_sell_sim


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
    # C1 safety probes (probes.py): Jupiter sell-sim exit check,
    # Token-2022 dangerous extensions, holder/creator evidence.
    # None = unknown (unverified), never a guessed safe.
    sell_sim_status: str = "unknown"  # pass | fail | unknown | skipped
    sell_sim_roundtrip_pct: float | None = None
    sell_price_impact_pct: float | None = None
    token_2022_danger: bool | None = None
    top10_holder_pct: float | None = None
    creator_address: str | None = None
    creator_holdings_pct: float | None = None
    # C4 dev-watch assignment inputs (probes parser).
    top_holder_address: str | None = None
    insider_address: str | None = None
    # C3 detector inputs (DexScreener pair micro-data): 5m trade
    # counts/volume, 1h price change, pair age. None = the pair
    # payload carried no such field (unknown, never guessed);
    # detectors treat unknown inputs as ineligible.
    buys_5m: int | None = None
    sells_5m: int | None = None
    volume_5m_usd: float | None = None
    price_change_1h_pct: float | None = None
    pair_age_seconds: float | None = None
    # Circulating market cap (DexScreener marketCap) — the donor
    # detectors gate on market cap, not fdv. None when absent;
    # the detector adapter falls back to fdv_usd.
    market_cap_usd: float | None = None
    # Profit-hunt momentum inputs (DexScreener pair priceChange /
    # volume / txns at h1+h6+h24). None = absent from the payload
    # (unknown, never guessed). momentum_score is the capped
    # composite the hunter ranks by; None when no momentum input
    # exists at all (ranked below every measured token).
    price_change_6h_pct: float | None = None
    price_change_24h_pct: float | None = None
    volume_1h_usd: float | None = None
    volume_6h_usd: float | None = None
    buys_1h: int | None = None
    sells_1h: int | None = None
    momentum_score: float | None = None
    # F1 wash sanity (evidence only, NOT scored yet -- enforcement
    # waits for shadow evidence like other sanity flags): True =
    # churn signature (24h volume >=100x liquidity with balanced 1h
    # buy/sell flow); False = clearly not churn (ratio <20x);
    # None = inputs missing (unknown, never guessed).
    wash_suspect: bool | None = None
    volume_liq_ratio_24h: float | None = None
    # Wider perception (§12 backlog #1, probe-gated EVIDENCE ONLY):
    # identity/presence fields parsed from the same DexScreener pair
    # payload (info/socials/websites/image, boosts, labels) plus a
    # txn-activity acceleration ratio. None = absent from payload
    # (unknown, never guessed). These NEVER enter risk_score and are
    # never triggers -- enforcement would need its own probe pass +
    # shadow evidence first. Link URLs are counted, never fetched:
    # no social/news ingestion in the meme lane.
    social_link_count: int | None = None
    website_present: bool | None = None
    has_image: bool | None = None
    boost_active: bool | None = None
    pair_labels: list[str] | None = None
    activity_acceleration: float | None = None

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


def _finite_num(v: Any) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(float(v)))


def compute_wash_suspect(volume_24h_usd: Any = None,
                         liquidity_usd: Any = None,
                         buys_1h: Any = None,
                         sells_1h: Any = None) -> tuple[bool | None, float | None]:
    """F1 wash sanity: (suspect, volume_24h/liquidity ratio).

    Churn signature = 24h volume >=100x the liquidity pool AND
    near-balanced 1h buy/sell counts (0.8..1.25) -- manufactured
    flow recycling the same pool. Ratio <20x is clearly not churn
    (False). Anything between, or missing inputs, is None (unknown,
    never guessed). Evidence only -- not scored/enforced yet.
    """
    if not _finite_num(volume_24h_usd) or not _finite_num(liquidity_usd):
        return None, None
    vol, liq = float(volume_24h_usd), float(liquidity_usd)
    if vol <= 0 or liq <= 0:
        return None, None
    ratio = vol / liq
    if not math.isfinite(ratio):
        return None, None
    ratio = round(ratio, 2)
    if ratio < 20:
        return False, ratio
    if ratio >= 100 and _finite_num(buys_1h) and _finite_num(sells_1h):
        buys, sells = float(buys_1h), float(sells_1h)
        if buys > 0 and sells > 0 and 0.8 <= buys / sells <= 1.25:
            return True, ratio
    return None, ratio


def compute_momentum(price_change_1h_pct: Any = None,
                     price_change_6h_pct: Any = None,
                     price_change_24h_pct: Any = None,
                     volume_1h_usd: Any = None,
                     volume_24h_usd: Any = None,
                     buys_1h: Any = None,
                     sells_1h: Any = None) -> float | None:
    """Momentum composite for profit-hunt ranking (owner: safety
    gates, momentum orders). Price trend dominates (h1/h6/h24
    renormalized over whichever are present, each capped so one
    vertical candle can't swamp the score); 1h volume pace vs the
    24h average and 1h buy pressure adjust. Every input optional:
    missing/non-finite components drop out, and no usable input at
    all returns None — unknown momentum, ranked last, never guessed.
    """
    weighted: list[tuple[float, float]] = []
    for v, w, lo, hi in ((price_change_1h_pct, 0.5, -60.0, 120.0),
                         (price_change_6h_pct, 0.3, -80.0, 200.0),
                         (price_change_24h_pct, 0.2, -90.0, 300.0)):
        if _finite_num(v):
            weighted.append((max(lo, min(hi, float(v))), w))
    score = 0.0
    seen = bool(weighted)
    if weighted:
        total_w = sum(w for _, w in weighted)
        score += sum(v * w for v, w in weighted) / total_w
    if _finite_num(volume_1h_usd) and _finite_num(volume_24h_usd) \
            and float(volume_24h_usd) > 0:
        ratio = (float(volume_1h_usd) * 24.0) / float(volume_24h_usd)
        score += max(-15.0, min(30.0, (ratio - 1.0) * 15.0))
        seen = True
    if _finite_num(buys_1h) and _finite_num(sells_1h):
        total = float(buys_1h) + float(sells_1h)
        if total > 0:
            score += ((float(buys_1h) / total) - 0.5) * 30.0
            seen = True
    return round(score, 1) if seen else None


def compute_activity_acceleration(buys_1h: Any = None, sells_1h: Any = None,
                                  buys_24h: Any = None,
                                  sells_24h: Any = None) -> float | None:
    """Txn pace now vs the 24h average pace (evidence only).

    (buys+sells over 1h) * 24 / (buys+sells over 24h). 1.0 = steady
    pace; >1 = accelerating. None when any input is missing,
    non-finite, negative, or the 24h total is zero -- unknown pace
    is never guessed. NOT scored into risk or momentum.
    """
    vals = (buys_1h, sells_1h, buys_24h, sells_24h)
    if not all(_finite_num(v) and float(v) >= 0 for v in vals):
        return None
    total_24h = float(buys_24h) + float(sells_24h)
    if total_24h <= 0:
        return None
    ratio = ((float(buys_1h) + float(sells_1h)) * 24.0) / total_24h
    if not math.isfinite(ratio):
        return None
    return round(ratio, 2)


def _count_link_entries(entries: Any) -> int | None:
    """Count entries carrying a non-empty url; None when the field
    itself is absent/not a list (unknown, not zero). Present-but-
    empty list is a measured 0."""
    if not isinstance(entries, list):
        return None
    count = 0
    for e in entries:
        if isinstance(e, dict):
            url = e.get("url")
            if isinstance(url, str) and url.strip():
                count += 1
    return count


def parse_perception_fields(pair: Any) -> dict[str, Any]:
    """Wider-perception evidence fields from one DexScreener pair
    payload. Pure parser -- every shape surprise degrades to None
    (unknown), never to a guessed presence/absence. Evidence only:
    callers must not score or trigger on these.
    """
    out: dict[str, Any] = {
        "social_link_count": None, "website_present": None,
        "has_image": None, "boost_active": None, "pair_labels": None,
    }
    if not isinstance(pair, dict):
        return out
    info = pair.get("info")
    if isinstance(info, dict):
        if "socials" in info:
            out["social_link_count"] = _count_link_entries(info.get("socials"))
        if "websites" in info:
            n = _count_link_entries(info.get("websites"))
            out["website_present"] = (n > 0) if n is not None else None
        if "imageUrl" in info:
            out["has_image"] = bool(
                isinstance(info.get("imageUrl"), str)
                and str(info.get("imageUrl")).strip())
    boosts = pair.get("boosts")
    if isinstance(boosts, dict) and _finite_num(boosts.get("active")):
        out["boost_active"] = float(boosts["active"]) > 0
    labels = pair.get("labels")
    if isinstance(labels, list):
        cleaned: list[str] = []
        for lab in labels:
            if isinstance(lab, str) and lab.strip():
                cleaned.append(lab.strip()[:40])
            if len(cleaned) >= 10:
                break
        out["pair_labels"] = cleaned
    return out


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
    # C3 detector micro-data (optional in DexScreener payloads).
    def _opt_float(v):
        f = _float_or(v, default=None)
        return f if (f is not None and math.isfinite(f)) else None
    _txns5 = (best_pair.get("txns") or {}).get("h5") or {}
    _buys5 = _opt_float(_txns5.get("buys"))
    _sells5 = _opt_float(_txns5.get("sells"))
    buys_5m = int(_buys5) if _buys5 is not None else None
    sells_5m = int(_sells5) if _sells5 is not None else None
    volume_5m_usd = _opt_float((best_pair.get("volume") or {}).get("h5"))
    price_change_1h_pct = _opt_float((best_pair.get("priceChange") or {}).get("h1"))
    # Profit-hunt momentum inputs (same pair payload).
    price_change_6h_pct = _opt_float((best_pair.get("priceChange") or {}).get("h6"))
    price_change_24h_pct = _opt_float((best_pair.get("priceChange") or {}).get("h24"))
    volume_1h_usd = _opt_float((best_pair.get("volume") or {}).get("h1"))
    volume_6h_usd = _opt_float((best_pair.get("volume") or {}).get("h6"))
    _txns1 = (best_pair.get("txns") or {}).get("h1") or {}
    _buys1 = _opt_float(_txns1.get("buys"))
    _sells1 = _opt_float(_txns1.get("sells"))
    buys_1h = int(_buys1) if _buys1 is not None else None
    sells_1h = int(_sells1) if _sells1 is not None else None
    _txns24 = (best_pair.get("txns") or {}).get("h24") or {}
    _buys24 = _opt_float(_txns24.get("buys"))
    _sells24 = _opt_float(_txns24.get("sells"))
    buys_24h = int(_buys24) if _buys24 is not None else None
    sells_24h = int(_sells24) if _sells24 is not None else None
    activity_acceleration = compute_activity_acceleration(
        buys_1h, sells_1h, buys_24h, sells_24h)
    # Wider perception evidence (§12 #1): same payload, presence
    # only -- never scored (see TokenAuditReport field notes).
    perception = parse_perception_fields(best_pair)
    momentum_score = compute_momentum(
        price_change_1h_pct, price_change_6h_pct, price_change_24h_pct,
        volume_1h_usd, volume_24h, buys_1h, sells_1h)
    market_cap_usd = _opt_float(best_pair.get("marketCap"))
    pair_age_seconds = None
    _created_ms = _opt_float(best_pair.get("pairCreatedAt"))
    if _created_ms is not None and _created_ms > 0:
        pair_age_seconds = max(0.0, time.time() - _created_ms / 1000.0)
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

    # --- C1 safety probes (§13.1): sell-sim exit gate, Token-2022
    # danger gate, holder/creator evidence. Unknown blocks for the
    # hard gates; holder gaps are scored evidence (see probes.py).
    probe_info = parse_rugcheck_probes(rug_data if rug_ok else {})

    if probe_info["token_2022_danger"]:
        score += 70
        exts = ", ".join(probe_info["danger_extensions"]) or "dangerous extension"
        red_flags.append(f"Token-2022 dangerous extension ({exts}) — can tax, block, or seize sells after entry.")

    if rug_ok:
        if not probe_info["holders_verified"]:
            score += 25
            red_flags.append("Holder distribution unverified — top-holder concentration unknown.")
        else:
            top10 = probe_info["top10_holder_pct"]
            if top10 is not None and top10 >= 50.0:
                score += 25
                red_flags.append(f"Top-10 holders own {top10:.0f}% — concentrated supply, dump risk.")
            elif top10 is not None and top10 < 35.0:
                green_flags.append(f"Holder distribution dispersed (top-10 own {top10:.0f}%).")
            creator_pct = probe_info["creator_holdings_pct"]
            if creator_pct is not None and creator_pct >= 10.0:
                score += 15
                red_flags.append(f"Creator still holds {creator_pct:.1f}% — dev dump overhang.")

    if chain == "solana" and not clean_addr.startswith("0x"):
        sim = run_sell_sim(clean_addr)
    else:
        sim = {"status": "skipped", "roundtrip_pct": None, "impact_pct": None}
    sell_sim_status = str(sim.get("status") or "unknown")
    if sell_sim_status == "fail":
        score += 70
        is_honeypot = True
        reason = sim.get("reason") or "sell simulation failed"
        red_flags.append(f"Jupiter sell-sim FAILED — {reason} (likely sell-blocked/honeypot).")
    elif sell_sim_status == "unknown":
        score += 70
        red_flags.append("Jupiter sell-sim unavailable — exit route UNVERIFIED (unknown is not sellable).")
    elif sell_sim_status == "pass":
        rt = sim.get("roundtrip_pct")
        green_flags.append(
            f"Jupiter sell-sim passed — round trip returns {rt:.0f}% (exit route verified)."
            if isinstance(rt, (int, float)) else
            "Jupiter sell-sim passed — exit route verified.")
        impact = sim.get("impact_pct")
        if isinstance(impact, (int, float)) and impact >= 5.0:
            score += 25
            red_flags.append(f"Jupiter sell price impact {impact:.1f}% — severe slippage on exit.")

    score = max(0, min(100, score))

    if score <= 25:
        risk_level = "SAFE"
    elif score <= 50:
        risk_level = "CAUTION"
    elif score <= 75:
        risk_level = "RISKY"
    else:
        risk_level = "CRITICAL_RUG"

    # F1 wash sanity (evidence only -- deliberately NOT scored into
    # risk_score until shadow evidence says the thresholds bite).
    wash_suspect, volume_liq_ratio = compute_wash_suspect(
        volume_24h, liquidity_usd, buys_1h, sells_1h)
    if wash_suspect:
        red_flags.append(
            f"Wash-suspect volume (24h volume {volume_liq_ratio:.0f}x liquidity "
            "with balanced buy/sell flow) — treat reported volume as manufactured.")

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
        sell_sim_status=sell_sim_status,
        sell_sim_roundtrip_pct=sim.get("roundtrip_pct"),
        sell_price_impact_pct=sim.get("impact_pct"),
        token_2022_danger=probe_info["token_2022_danger"],
        top10_holder_pct=probe_info["top10_holder_pct"],
        creator_address=probe_info["creator_address"],
        creator_holdings_pct=probe_info["creator_holdings_pct"],
        top_holder_address=probe_info.get("top_holder_address"),
        insider_address=probe_info.get("insider_address"),
        buys_5m=buys_5m,
        sells_5m=sells_5m,
        volume_5m_usd=volume_5m_usd,
        price_change_1h_pct=price_change_1h_pct,
        pair_age_seconds=pair_age_seconds,
        market_cap_usd=market_cap_usd,
        price_change_6h_pct=price_change_6h_pct,
        price_change_24h_pct=price_change_24h_pct,
        volume_1h_usd=volume_1h_usd,
        volume_6h_usd=volume_6h_usd,
        buys_1h=buys_1h,
        sells_1h=sells_1h,
        momentum_score=momentum_score,
        wash_suspect=wash_suspect,
        volume_liq_ratio_24h=volume_liq_ratio,
        social_link_count=perception["social_link_count"],
        website_present=perception["website_present"],
        has_image=perception["has_image"],
        boost_active=perception["boost_active"],
        pair_labels=perception["pair_labels"],
        activity_acceleration=activity_acceleration,
    )
