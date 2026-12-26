from __future__ import annotations
import pandas as pd


def scan_opportunities(df: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    """Scanner v1 (price/volume based, exchange-agnostic). Funding-rate and cross-exchange
    spread modules plug in here once a derivatives/2nd-exchange feed is connected.
    Scores recent bars for: volume spikes, extreme z-scores (mean-reversion setups),
    and breakout proximity — the raw material the AI brain later ranks."""
    d = df.copy()
    d["score"] = (
        (d["vol_spike"].clip(0, 4) / 4 * 40)                       # unusual activity
        + (d["zscore"].abs().clip(0, 3) / 3 * 35)                   # stretched price
        + ((d["close"] > d["sma_fast"]).astype(int) * 10)           # trend alignment
        + (d["rsi"].apply(lambda r: 15 if r < 30 or r > 70 else 0))  # exhaustion zones
    )
    cols = ["time", "close", "rsi", "zscore", "vol_spike", "score"]
    return d.nlargest(top_n, "score")[cols].round(2)
