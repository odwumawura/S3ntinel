from __future__ import annotations
import pandas as pd


class Strategy:
    name = "base"
    description = ""

    def signals(self, df: pd.DataFrame) -> pd.Series:
        """Return target position per bar: 1=long, 0=flat, -1=short."""
        raise NotImplementedError


class TrendFollowing(Strategy):
    name = "trend_following"
    description = "Long when fast SMA > slow SMA, short when reversed. Buy strength, cut fast."

    def signals(self, df):
        s = (df["sma_fast"] > df["sma_slow"]).astype(int) - (df["sma_fast"] < df["sma_slow"]).astype(int)
        return s.rename("signal")


class MeanReversion(Strategy):
    name = "mean_reversion"
    description = "Long oversold (z<-1.5 & RSI<35), exit at mean, short overbought mirror."

    def signals(self, df):
        sig, pos = [], 0
        for _, r in df.iterrows():
            if pos == 0 and r["zscore"] < -1.5 and r["rsi"] < 35:
                pos = 1
            elif pos == 0 and r["zscore"] > 1.5 and r["rsi"] > 65:
                pos = -1
            elif pos != 0 and abs(r["zscore"]) < 0.3:
                pos = 0
            sig.append(pos)
        return pd.Series(sig, index=df.index, name="signal")


class MomentumBreakout(Strategy):
    name = "momentum_breakout"
    description = "Long/short on 20-bar high/low breakout confirmed by volume spike."

    def signals(self, df):
        d = df.copy()
        d["hh"] = d["high"].rolling(20).max().shift(1)
        d["ll"] = d["low"].rolling(20).min().shift(1)
        sig, pos = [], 0
        for _, r in d.iterrows():
            if pos == 0 and r["close"] > r["hh"] and r["vol_spike"] > 1.2:
                pos = 1
            elif pos == 0 and r["close"] < r["ll"] and r["vol_spike"] > 1.2:
                pos = -1
            elif pos == 1 and r["close"] < r["ema_20"]:
                pos = 0
            elif pos == -1 and r["close"] > r["ema_20"]:
                pos = 0
            sig.append(pos)
        return pd.Series(sig, index=df.index, name="signal")


ALL_STRATEGIES = [TrendFollowing(), MeanReversion(), MomentumBreakout()]
