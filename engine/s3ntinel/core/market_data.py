from __future__ import annotations
import json
import urllib.request
from datetime import datetime, timezone
import pandas as pd


class MarketDataUnavailable(RuntimeError):
    """Raised when no live exchange source can provide candles.

    Real-data law (USER_INTENT §2.17): the engine must never fabricate
    market data. Callers catch this and withhold signals for the cycle.
    """


def fetch_bitget_candles(symbol: str = "BTCUSDT", granularity: str = "1h", limit: int = 500) -> pd.DataFrame:
    """Fetch public spot candlestick data directly from Bitget REST API."""
    url = f"https://api.bitget.com/api/v2/spot/market/candles?symbol={symbol}&granularity={granularity}&limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "s3ntinel/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        res = json.loads(resp.read().decode("utf-8"))

    raw = res.get("data", [])
    if not raw:
        raise ValueError(f"No candle data returned from Bitget for {symbol}")

    # Bitget candle schema: [ts, open, high, low, close, base_vol, quote_vol]
    rows = []
    for r in raw:
        rows.append({
            "timestamp": int(r[0]),
            "open": float(r[1]),
            "high": float(r[2]),
            "low": float(r[3]),
            "close": float(r[4]),
            "volume": float(r[5]),
        })

    df = pd.DataFrame(rows)
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.sort_values("timestamp").reset_index(drop=True)
    return validate_and_clean_candles(df)


def fetch_binance_candles(symbol: str = "BTCUSDT", interval: str = "1h", limit: int = 500) -> pd.DataFrame:
    """Fetch public spot klines from Binance REST API."""
    url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "s3ntinel/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    rows = []
    for r in raw:
        rows.append({
            "timestamp": int(r[0]),
            "open": float(r[1]),
            "high": float(r[2]),
            "low": float(r[3]),
            "close": float(r[4]),
            "volume": float(r[5]),
        })
    df = pd.DataFrame(rows)
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.sort_values("timestamp").reset_index(drop=True)
    return validate_and_clean_candles(df)



def validate_and_clean_candles(df: pd.DataFrame) -> pd.DataFrame:
    """Strict data validation: monotonic time, no duplicates, no future bars."""
    df = df.drop_duplicates(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)

    # Sanity filter against future timestamps
    current_ms = int(datetime.now(timezone.utc).timestamp() * 1000) + 60_000  # allow 1m clock skew
    df = df[df["timestamp"] <= current_ms].reset_index(drop=True)

    # Assert monotonic increase
    if not df["timestamp"].is_monotonic_increasing:
        raise ValueError("Candle timestamps are not monotonically increasing after sorting.")

    return df


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute quantitative feature set for technical indicators and regime labeling."""
    d = df.copy()

    # Moving averages
    d["sma_fast"] = d["close"].rolling(10).mean()
    d["sma_slow"] = d["close"].rolling(30).mean()
    d["ema_20"] = d["close"].ewm(span=20, adjust=False).mean()
    d["ema_200"] = d["close"].ewm(span=200, adjust=False).mean()  # Higher timeframe (4h/daily) macro trend filter

    # RSI (14)
    delta = d["close"].diff()
    up = delta.clip(lower=0)
    down = -delta.clip(upper=0)
    roll_up = up.rolling(14).mean()
    roll_down = down.rolling(14).mean()
    rs = roll_up / roll_down.replace(0, 1e-9)
    d["rsi"] = 100.0 - (100.0 / (1.0 + rs))

    # Rolling Z-score
    roll_mean = d["close"].rolling(20).mean()
    roll_std = d["close"].rolling(20).std().replace(0, 1e-9)
    d["zscore"] = (d["close"] - roll_mean) / roll_std

    # True Range & ATR (14)
    prev_close = d["close"].shift(1)
    tr1 = d["high"] - d["low"]
    tr2 = (d["high"] - prev_close).abs()
    tr3 = (d["low"] - prev_close).abs()
    d["tr"] = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    d["atr"] = d["tr"].rolling(14).mean()

    # Volume spike ratio
    vol_ma = d["volume"].rolling(20).mean().replace(0, 1e-9)
    d["vol_spike"] = d["volume"] / vol_ma

    # One-bar return
    d["ret_1"] = d["close"].pct_change()

    # Market regime classification
    def get_regime(row):
        fast, slow = row["sma_fast"], row["sma_slow"]
        vol_ratio = row["vol_spike"]
        rsi = row["rsi"]
        if pd.isna(fast) or pd.isna(slow):
            return "unknown"
        if fast > slow and rsi > 55:
            return "strong_uptrend"
        if fast < slow and rsi < 45:
            return "strong_downtrend"
        if vol_ratio > 2.0:
            return "high_volatility_chop"
        return "range"

    d["regime"] = d.apply(get_regime, axis=1)
    return d.dropna().reset_index(drop=True)


def get_market_candles(symbol: str = "BTCUSDT", timeframe: str = "1h", limit: int = 500) -> pd.DataFrame:
    """Live candle loader: tries Bitget -> Binance, else raises.

    Fail-closed by design: if both live sources fail, MarketDataUnavailable
    is raised instead of serving synthetic data. Callers must catch it and
    withhold signals (get_watchlist_candles already skips failed symbols).
    """
    errors: list[str] = []
    last_exc: Exception | None = None
    try:
        df = fetch_bitget_candles(symbol=symbol, granularity=timeframe, limit=limit)
        return compute_indicators(df)
    except Exception as e_bg:
        errors.append(f"Bitget: {type(e_bg).__name__}: {e_bg}")
    try:
        df = fetch_binance_candles(symbol=symbol, interval=timeframe, limit=limit)
        return compute_indicators(df)
    except Exception as e_bn:
        errors.append(f"Binance: {type(e_bn).__name__}: {e_bn}")
        last_exc = e_bn
    raise MarketDataUnavailable(
        f"Market data unavailable for {symbol}: " + "; ".join(errors)
    ) from last_exc


def get_watchlist_candles(symbols: list[str] | None = None, timeframe: str = "1h", limit: int = 100) -> dict[str, pd.DataFrame]:
    """Fetch candles concurrently for all symbols in the watchlist."""
    import concurrent.futures
    from s3ntinel.config import settings

    target_symbols = symbols or settings.watchlist
    results: dict[str, pd.DataFrame] = {}

    def _fetch_one(sym: str) -> tuple[str, pd.DataFrame | None]:
        try:
            return sym, get_market_candles(symbol=sym, timeframe=timeframe, limit=limit)
        except Exception as e:
            print(f"[market_data] Failed to load {sym}: {e}")
            return sym, None

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(target_symbols), 5)) as executor:
        futures = [executor.submit(_fetch_one, sym) for sym in target_symbols]
        for f in concurrent.futures.as_completed(futures):
            sym, df = f.result()
            if df is not None and not df.empty:
                results[sym] = df

    return results
