from __future__ import annotations
import pandas as pd
from s3ntinel.config import settings
from s3ntinel.strategies.base import Strategy


class MomentumBreakout(Strategy):
    name = "momentum_breakout"
    description = "Asymmetric breakout on 20-bar rolling high/low with volume confirmation. Spot-safe."

    def __init__(self, lookback: int = 20, volume_threshold: float = 1.2, spot_only: bool | None = None):
        self.lookback = lookback
        self.volume_threshold = volume_threshold
        self.spot_only = settings.spot_only if spot_only is None else spot_only

    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        d = df.copy()
        # Shift 1 to ensure strictly no lookahead into current bar
        d["hh"] = d["high"].rolling(self.lookback).max().shift(1)
        d["ll"] = d["low"].rolling(self.lookback).min().shift(1)

        signals = []
        pos = 0
        for _, r in d.iterrows():
            close_p = r["close"]
            hh = r["hh"]
            ll = r["ll"]
            vol_spike = r.get("vol_spike", 1.0)
            ema20 = r.get("ema_20", close_p)

            if pd.isna(hh) or pd.isna(ll):
                signals.append(0)
                continue

            # Entry Logic (only from flat position)
            if pos == 0:
                if close_p > hh and vol_spike >= self.volume_threshold:
                    pos = 1
                elif not self.spot_only and close_p < ll and vol_spike >= self.volume_threshold:
                    pos = -1

            # Trend Exit Logic
            elif pos == 1 and close_p < ema20:
                pos = 0
            elif pos == -1 and close_p > ema20:
                pos = 0

            signals.append(pos)

        return pd.Series(signals, index=df.index, name="signal")
