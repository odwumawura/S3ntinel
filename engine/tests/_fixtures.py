"""Test-only candle fixtures.

Deterministic OHLCV frames for unit tests. This module exists so tests
never need the network and never import production code paths that
fabricate data: `s3ntinel.core.market_data` has no synthetic generator
by design (real-data law, M1). Fixtures here are test inputs only and
must never be wired into signal/paper/backtest production paths.
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd


def make_candle_fixture(n: int = 300, base_price: float = 65000.0, seed: int = 42) -> pd.DataFrame:
    """Deterministic hourly OHLCV frame shaped like exchange candles."""
    rng = np.random.default_rng(seed)
    now_ts = int(datetime.now(timezone.utc).timestamp() * 1000)
    delta_ms = 3600 * 1000  # 1h in ms
    start_ts = now_ts - (n * delta_ms)

    timestamps = [start_ts + (i * delta_ms) for i in range(n)]
    returns = rng.normal(0.0002, 0.015, n)
    prices = base_price * np.exp(np.cumsum(returns))

    rows = []
    for i in range(n):
        close_p = prices[i]
        spread = close_p * 0.004 * rng.uniform(0.5, 1.5)
        high_p = close_p + spread
        low_p = max(close_p - spread, 1.0)
        open_p = (high_p + low_p) / 2.0
        vol = float(rng.uniform(100.0, 500.0))
        rows.append({
            "timestamp": timestamps[i],
            "open": open_p,
            "high": high_p,
            "low": low_p,
            "close": close_p,
            "volume": vol,
        })
    df = pd.DataFrame(rows)
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df
