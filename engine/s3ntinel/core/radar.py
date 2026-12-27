from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from s3ntinel.config import settings
from s3ntinel.core.evidence import Evidence


def compute_signals(evidence: list[Evidence], hist_csv: Path | None = None) -> dict:
    E = {e.key: e for e in evidence}
    px = E.get("market.btc_usd")
    spot = px.value if px and px.value else None
    sig = {}
    if spot is None:
        return sig

    hist_path = hist_csv or (settings.data_dir / "btc_daily_drawdown_2011_2026.csv")
    if not hist_path.exists():
        # Real-data law (M1): never fabricate history. Without the real
        # daily series only the live spot price is known; all derived
        # cycle signals stay absent (callers treat missing keys as unknown).
        print(f"[radar] Historical series not found at {hist_path}; "
              "cycle signals unavailable (no synthetic substitute).")
        sig["price"] = spot
        return sig
    else:
        df = pd.read_csv(hist_path, parse_dates=["date"])
        df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
        # Append current spot point
        today = pd.Timestamp.now().normalize()
        df = pd.concat([df, pd.DataFrame([{"date": today, "close": spot}])], ignore_index=True)
        df = df.drop_duplicates(subset="date", keep="last").sort_values("date").reset_index(drop=True)

    df["ath"] = df["close"].cummax()
    df["dd"] = (df["close"] / df["ath"] - 1.0) * 100.0
    df["ma200"] = df["close"].rolling(200).mean()
    df["ma1400"] = df["close"].rolling(1400).mean()

    cur_close = float(df["close"].iloc[-1])
    ma200_val = float(df["ma200"].iloc[-1]) if not np.isnan(df["ma200"].iloc[-1]) else cur_close
    ma1400_val = float(df["ma1400"].iloc[-1]) if not np.isnan(df["ma1400"].iloc[-1]) else None

    sig["price"] = spot
    sig["ath"] = float(df["ath"].iloc[-1])
    sig["drawdown_pct"] = round(float(df["dd"].iloc[-1]), 1)
    sig["above_200dma_pct"] = round((cur_close / ma200_val - 1.0) * 100.0, 1)
    sig["above_200wma_pct"] = round((cur_close / ma1400_val - 1.0) * 100.0, 1) if ma1400_val else None
    sig["ma200"] = round(ma200_val, 0)
    sig["ma1400"] = round(ma1400_val, 0) if ma1400_val else None
    sig["gain_to_ath_pct"] = round((sig["ath"] / spot - 1.0) * 100.0, 1)

    # Realized Volatility (Annualized)
    returns = np.log(df["close"]).diff().dropna()
    sig["vol_30d_ann"] = round(float(returns.tail(30).std() * np.sqrt(365) * 100.0), 1)
    sig["vol_90d_ann"] = round(float(returns.tail(90).std() * np.sqrt(365) * 100.0), 1)

    # Cycle peak & low
    pk_idx = df["close"].idxmax()
    pk_date = df.loc[pk_idx, "date"]
    sig["cycle_peak_date"] = str(pk_date.date()) if hasattr(pk_date, 'date') else str(pk_date)[:10]
    sig["cycle_peak_price"] = float(df.loc[pk_idx, "close"])
    sig["days_since_peak"] = int((df["date"].iloc[-1] - pk_date).days) if hasattr(df["date"].iloc[-1] - pk_date, 'days') else 0

    post = df[df["date"] >= pk_date]
    if not post.empty:
        tr_idx = post["close"].idxmin()
        tr_date = df.loc[tr_idx, "date"]
        sig["cycle_low_price"] = float(post.loc[tr_idx, "close"])
        sig["cycle_low_date"] = str(tr_date.date()) if hasattr(tr_date, 'date') else str(tr_date)[:10]
        sig["above_cycle_low_pct"] = round((spot / sig["cycle_low_price"] - 1.0) * 100.0, 1)

    # Base rates from comparable historical drawdown states (vectorized via numpy)
    lo = -abs(sig["drawdown_pct"]) - 8.0
    hi = -abs(sig["drawdown_pct"]) + 8.0
    dd_arr = df["dd"].to_numpy()
    close_arr = df["close"].to_numpy()
    ath_arr = df["ath"].to_numpy()

    matches = np.where((dd_arr > lo) & (dd_arr < hi))[0]
    groups: list[list[int]] = []
    cur_group: list[int] = []
    for i in matches:
        if cur_group and (i - cur_group[-1] > 25):
            groups.append(cur_group)
            cur_group = [i]
        elif not cur_group:
            cur_group = [i]
        else:
            cur_group.append(i)
    if cur_group:
        groups.append(cur_group)

    mdd, f12, ath12, n = [], [], 0, 0
    total_len = len(df)
    for g in groups:
        i0 = g[0]
        end_idx = min(i0 + 366, total_len)
        seg_len = end_idx - i0
        if seg_len < 150:
            continue
        n += 1
        seg_close = close_arr[i0:end_idx]
        seg_ath = ath_arr[i0:end_idx]
        base_p = close_arr[i0]
        mdd.append((np.min(seg_close) / base_p - 1.0) * 100.0)
        f12.append((seg_close[-1] / base_p - 1.0) * 100.0)
        ath12 += int(np.any(seg_close >= seg_ath))

    if n > 0:
        sig["base_n"] = n
        sig["base_median_further_dd"] = round(float(np.median(mdd)), 1)
        sig["base_pct_fell_20_more"] = round(float(np.mean(np.array(mdd) <= -20.0) * 100.0), 0)
        sig["base_median_12m"] = round(float(np.median(f12)), 1)
        sig["base_pct_negative_12m"] = round(float(np.mean(np.array(f12) < 0.0) * 100.0), 0)
        sig["base_pct_new_ath_12m"] = round(float(ath12 / n * 100.0), 0)

    return sig


def classify_regime(sig: dict) -> dict:
    if not sig or "drawdown_pct" not in sig:
        return {"name": "unknown", "confidence": "low", "why": "insufficient data"}
    dd = sig["drawdown_pct"]
    a200 = sig.get("above_200dma_pct")
    a200w = sig.get("above_200wma_pct")

    if dd > -10.0 and a200 is not None and a200 > 0:
        name, why = "markup / uptrend", "Near all-time high and above 200-day average."
    elif dd < -20.0 and a200 is not None and a200 < 0:
        name, why = "markdown / bear", "More than 20% below peak and under 200-day average."
    elif dd < -20.0 and a200 is not None and a200 > 0:
        name, why = "recovery / contested", "Deep drawdown but holding above 200-day average (repair phase)."
    else:
        name, why = "range / transition", "Consolidation or transition regime without dominant directional trend."

    below_200w = (a200w is not None and a200w < 0)
    return {
        "name": name,
        "confidence": "medium",
        "why": why,
        "below_200wma": bool(below_200w),
        "days_since_peak": sig.get("days_since_peak", 0)
    }


def find_contradictions(evidence: list[Evidence], sig: dict) -> list[dict]:
    E = {e.key: e for e in evidence}

    def v(k: str):
        e = E.get(k)
        return e.value if e and e.value is not None else None

    out = []
    fng = v("sentiment.fng")
    fund = v("derivative.funding")
    aa = v("onchain.active_addresses")
    hr = v("onchain.hashrate")
    dd = sig.get("drawdown_pct")
    a200 = sig.get("above_200dma_pct")

    # 1. Greed while price is deep in drawdown
    if fng is not None and dd is not None and fng >= 60 and dd < -25:
        out.append({
            "pair": "sentiment.fng vs market.drawdown",
            "conflict": f"Fear & Greed reads {fng:.0f} (greed) while BTC sits {dd:.1f}% below ATH.",
            "why_it_matters": "Greed in deep drawdown means leverage is rebuilding — precondition for liquidation cascades.",
            "resolution": "Weight positioning data over sentiment survey. Wait for real capitulation or quiet basis."
        })

    # 2. Negative funding while price is above 200DMA
    if fund is not None and a200 is not None and fund < -0.005 and a200 > 5:
        out.append({
            "pair": "derivative.funding vs price trend",
            "conflict": f"Funding is negative ({fund:+.4f}%) while price is {a200:+.1f}% above 200-day average.",
            "why_it_matters": "Shorts paying longs into strength — squeeze fuel, but signals deep structural disagreement.",
            "resolution": "Elevated two-way volatility. Use trailing stop rather than target betting."
        })

    # 3. On-chain active addresses falling while price holds trend
    if aa is not None and isinstance(aa, dict) and a200 is not None and aa.get("chg30d", 0) < -10 and a200 > 0:
        out.append({
            "pair": "onchain.active_addresses vs price",
            "conflict": f"Active addresses down {aa['chg30d']:.1f}% in 30d while price is above 200DMA.",
            "why_it_matters": "Rallies without network activity are flow/leverage-driven, making them vulnerable to reversals.",
            "resolution": "Favor tighter trailing stops on breakout long positions."
        })

    # 4. Hashrate falling while price holds trend
    if hr is not None and isinstance(hr, dict) and a200 is not None and hr.get("chg30d", 0) < -8 and a200 > 0:
        out.append({
            "pair": "onchain.hashrate vs price",
            "conflict": f"Hashrate down {hr['chg30d']:.1f}% in 30d while price holds above 200DMA.",
            "why_it_matters": "Miner stress often precedes inventory liquidation into rallies.",
            "resolution": "Monitor miner exchange inflows before adding size."
        })

    # 5. Macro headwind: US 10-year yield > 5.0%
    y = v("macro.ust10y")
    if y is not None and y > 5.01:
        out.append({
            "pair": "macro.ust10y vs risk assets",
            "conflict": f"US 10-year Treasury yield at {y:.3f}% is above the 5.01% headwind threshold.",
            "why_it_matters": "Rising risk-free rates compete directly for liquidity and capital against non-yielding crypto.",
            "resolution": "Treat as active macro resistance for all risk-on assets."
        })

    return out


def format_briefing(sig: dict, evidence: list[Evidence], contradictions: list[dict], regime: dict) -> str:
    lines = [
        "=" * 78,
        "S3NTINEL INTELLIGENCE DESK — LIVE RADAR & REGIME REPORT",
        "=" * 78,
        "",
        f"BTC SPOT: ${sig.get('price', 0):,.0f} | Drawdown: {sig.get('drawdown_pct', 0):+.1f}% from ATH (${sig.get('ath', 0):,.0f})",
        f"REGIME:   {regime.get('name', 'UNKNOWN').upper()} — {regime.get('why', '')}",
        "",
        "-" * 78,
        "KEY STRUCTURAL LEVELS",
        "-" * 78,
        f"  200-Day Moving Average:  ${sig.get('ma200', 0):,.0f} (Price: {sig.get('above_200dma_pct', 0):+.1f}%)",
        f"  200-Week Moving Average: ${sig.get('ma1400', 0):,.0f}" if sig.get('ma1400') else "  200-Week Moving Average: N/A",
        f"  Cycle Low Reference:     ${sig.get('cycle_low_price', 0):,.0f} (Price: {sig.get('above_cycle_low_pct', 0):+.1f}%)",
        "",
        "-" * 78,
        f"ACTIVE CONTRADICTIONS & DIVERGENCES ({len(contradictions)})",
        "-" * 78,
    ]
    if not contradictions:
        lines.append("  [ALL CLEAR] No material divergences between market, on-chain, and macro.")
    else:
        for c in contradictions:
            lines.append(f"  • {c['pair']}")
            lines.append(f"    Conflict: {c['conflict']}")
            lines.append(f"    Impact:   {c['why_it_matters']}")
            lines.append(f"    Action:   {c['resolution']}")
            lines.append("")

    lines.extend([
        "-" * 78,
        "TELEMETRY SUMMARY",
        "-" * 78,
    ])
    for e in evidence:
        lines.append(f"  [{e.family.upper():<10}] {e.label:<32} {e.display}")

    lines.extend([
        "",
        "=" * 78,
        "DEFAULT SYSTEM DIRECTIVE: PRESERVE CAPITAL",
        "Sentinel enforces asymmetric trend breakouts. If contradictory signals exist, capital remains parked.",
        "=" * 78,
    ])
    return "\n".join(lines)
