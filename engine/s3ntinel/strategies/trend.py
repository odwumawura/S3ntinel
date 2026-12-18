from __future__ import annotations
import pandas as pd
from s3ntinel.config import settings
from s3ntinel.strategies.base import Strategy


class TrendFollowing(Strategy):
    name = "trend_following"
    description = "Long when fast SMA(10) > slow SMA(30). Baseline benchmark (Spot-safe)."

    def __init__(self, spot_only: bool | None = None):
        self.spot_only = settings.spot_only if spot_only is None else spot_only

    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        d = df.copy()
        if self.spot_only:
            sig = (d["sma_fast"] > d["sma_slow"]).astype(int)
        else:
            sig = (d["sma_fast"] > d["sma_slow"]).astype(int) - (d["sma_fast"] < d["sma_slow"]).astype(int)
        return sig.rename("signal")
