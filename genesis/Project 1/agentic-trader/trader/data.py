from __future__ import annotations
import numpy as np
import pandas as pd
import requests

BINANCE_HOSTS = ["https://data-api.binance.vision", "https://api.binance.com"]


def fetch_binance(symbol: str = "BTCUSDT", interval: str = "1h", limit: int = 1000) -> pd.DataFrame:
    """Public klines, no API key needed. Exchange-agnostic shape: time,open,high,low,close,volume."""
    last_err = None
    for host in BINANCE_HOSTS:
        try:
            r = requests.get(f"{host}/api/v3/klines",
                             params={"symbol": symbol, "interval": interval, "limit": limit},
                             timeout=15)
            r.raise_for_status()
            rows = r.json()
            df = pd.DataFrame(rows, columns=[
                "t", "open", "high", "low", "close", "volume", "ct", "qv", "n", "tb", "tq", "ig"])
            df = df[["t", "open", "high", "low", "close", "volume"]].copy()
            df.columns = ["time", "open", "high", "low", "close", "volume"]
            df["time"] = pd.to_datetime(df["time"], unit="ms", utc=True)
            for c in ["open", "high", "low", "close", "volume"]:
                df[c] = df[c].astype(float)
            print(f"[data] fetched {len(df)} real candles: {symbol} {interval} via {host}")
            return df
        except Exception as e:  # noqa: BLE001 - try next host, then synthetic fallback
            last_err = e
    print(f"[data] live fetch failed ({last_err}); falling back to SYNTHETIC data for the demo run.")
    return generate_synthetic(limit)


def generate_synthetic(n: int = 1000, seed: int = 42) -> pd.DataFrame:
    """Geometric Brownian motion with regimes (trend/range/shock) — good enough to exercise the system."""
    rng = np.random.default_rng(seed)
    price = 30_000.0
    closes = []
    regime_len, regime_mu = 0, 0.0
    for _ in range(n):
        if regime_len <= 0:
            regime_mu = rng.choice([0.0012, 0.0, -0.0010], p=[0.4, 0.35, 0.25])
            regime_len = int(rng.integers(40, 160))
        regime_len -= 1
        closes.append(price)
        price *= float(np.exp(regime_mu + rng.normal(0, 0.006)))
    close = np.array(closes)
    open_ = np.roll(close, 1); open_[0] = close[0]
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.002, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.002, n)))
    vol = rng.lognormal(10, 0.5, n) * (1 + 3 * np.abs(np.diff(close, prepend=close[0]) / close))
    times = pd.date_range(end=pd.Timestamp.now(tz="UTC"), periods=n, freq="1h")
    return pd.DataFrame({"time": times, "open": open_, "high": high, "low": low,
                         "close": close, "volume": vol})


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["sma_fast"] = df["close"].rolling(10).mean()
    df["sma_slow"] = df["close"].rolling(30).mean()
    df["ema_20"] = df["close"].ewm(span=20, adjust=False).mean()
    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    df["rsi"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))
    mid = df["close"].rolling(20).mean()
    std = df["close"].rolling(20).std()
    df["zscore"] = (df["close"] - mid) / std
    df["atr"] = (df["high"] - df["low"]).rolling(14).mean()
    df["vol_spike"] = df["volume"] / df["volume"].rolling(20).mean()
    df["ret_1"] = df["close"].pct_change()
    return df.dropna().reset_index(drop=True)


def market_regime(row: pd.Series) -> str:
    """Crude regime label fed to the AI brain as context."""
    trend_strength = abs(row["sma_fast"] - row["sma_slow"]) / max(row["atr"], 1e-9)
    if trend_strength > 2.0:
        return "strong_uptrend" if row["sma_fast"] > row["sma_slow"] else "strong_downtrend"
    if row["vol_spike"] > 2.0:
        return "high_volatility_chop"
    return "range"
