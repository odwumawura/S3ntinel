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



def fetch_okx_candles(symbol: str = "BTCUSDT", interval: str = "1h", limit: int = 500) -> pd.DataFrame:
    """Fetch public spot candles from OKX REST API.

    OKX is the second cross-confirmation source (M2.1): the global
    Binance API geo-blocks many hosted runners (HTTP 451 — confirmed by
    the 2026-12-27 feed-health probe from GitHub Actions), which had
    silently demoted every confirmation to single-source. OKX answers
    from the same runners. Response rows are newest-first string arrays:
    [ts, open, high, low, close, vol, volCcy, volCcyQuote, confirm].
    The public endpoint caps at 300 bars per request.
    """
    if "-" in symbol:
        inst_id = symbol
    elif symbol.endswith("USDT"):
        inst_id = f"{symbol[:-4]}-USDT"
    else:
        inst_id = symbol
    bar = {"1m": "1m", "3m": "3m", "15m": "15m", "30m": "30m", "1h": "1H", "2h": "2H",
           "4h": "4H", "6h": "6H", "12h": "12H", "1d": "1D", "1w": "1W", "1M": "1M"}.get(interval, interval)
    capped = min(int(limit), 300)
    url = f"https://www.okx.com/api/v5/market/candles?instId={inst_id}&bar={bar}&limit={capped}"
    req = urllib.request.Request(url, headers={"User-Agent": "s3ntinel/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    if str(res.get("code", "")) != "0":
        raise ValueError(f"OKX candles error for {symbol}: {res.get('msg') or res.get('code')}")
    raw = res.get("data", [])
    if not raw:
        raise ValueError(f"No candle data returned from OKX for {symbol}")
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
    """Live candle loader: tries Bitget -> OKX -> Binance, else raises.

    Fail-closed by design: if every live source fails,
    MarketDataUnavailable is raised instead of serving synthetic data.
    Callers must catch it and withhold signals (get_watchlist_candles
    already skips failed symbols). OKX precedes Binance because the
    global Binance API geo-blocks hosted runners (HTTP 451, M2.1).
    """
    errors: list[str] = []
    last_exc: Exception | None = None
    try:
        df = fetch_bitget_candles(symbol=symbol, granularity=timeframe, limit=limit)
        return compute_indicators(df)
    except Exception as e_bg:
        errors.append(f"Bitget: {type(e_bg).__name__}: {e_bg}")
    try:
        df = fetch_okx_candles(symbol=symbol, interval=timeframe, limit=limit)
        return compute_indicators(df)
    except Exception as e_okx:
        errors.append(f"OKX: {type(e_okx).__name__}: {e_okx}")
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


_INTERVAL_MS = {"15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}


def fetch_confirmed_candles(
    symbol: str = "BTCUSDT",
    timeframe: str = "1h",
    limit: int = 100,
    max_deviation_pct: float = 0.5,
) -> tuple[pd.DataFrame, dict]:
    """Fetch from BOTH Bitget and OKX; return (indicators_df, meta).

    Pair change (M2.1): the second source was Binance until the
    2026-12-27 feed-health probe showed api.binance.com returning
    HTTP 451 (geo-block) from GitHub-hosted runners — every cloud
    confirmation had silently degraded to single-source. OKX is the
    reachable second source from the same environments.

    Cross-confirmation (M2, USER_INTENT §2.9): `meta["confirmed"]` is True
    only when both independent sources returned data, their latest closes
    agree within `max_deviation_pct`, and their last bar timestamps are
    fresh relative to each other (<= 2 intervals apart). Single-source or
    disagreeing data is explicitly labelled unconfirmed so callers can
    withhold signals. Raises MarketDataUnavailable when neither works.
    """
    raw_by_source: dict[str, pd.DataFrame] = {}
    errors: list[str] = []
    for name, fn, kw in (
        ("bitget", fetch_bitget_candles, {"granularity": timeframe}),
        ("okx", fetch_okx_candles, {"interval": timeframe}),
    ):
        try:
            raw_by_source[name] = fn(symbol=symbol, limit=limit, **kw)
        except Exception as e:
            errors.append(f"{name}: {type(e).__name__}: {e}")
    if not raw_by_source:
        raise MarketDataUnavailable(
            f"Market data unavailable for {symbol}: " + "; ".join(errors)
        )
    primary = "bitget" if "bitget" in raw_by_source else "okx"
    df = compute_indicators(raw_by_source[primary])
    meta: dict = {
        "confirmed": False,
        "sources_ok": sorted(raw_by_source.keys()),
        "errors": errors,
        "primary": primary,
        "deviation_pct": None,
        "ts_skew_ms": None,
    }
    if len(raw_by_source) == 2:
        bg = raw_by_source["bitget"].iloc[-1]
        ok = raw_by_source["okx"].iloc[-1]
        bg_close, ok_close = float(bg["close"]), float(ok["close"])
        if bg_close > 0:
            meta["deviation_pct"] = round(abs(ok_close - bg_close) / bg_close * 100.0, 4)
        skew_ms = abs(int(bg["timestamp"]) - int(ok["timestamp"]))
        meta["ts_skew_ms"] = skew_ms
        fresh_ok = skew_ms <= 2 * _INTERVAL_MS.get(timeframe, 3_600_000)
        meta["confirmed"] = bool(
            meta["deviation_pct"] is not None
            and meta["deviation_pct"] <= max_deviation_pct
            and fresh_ok
        )
    return df, meta


def get_watchlist_confirmed_candles(
    symbols: list[str] | None = None,
    timeframe: str = "1h",
    limit: int = 100,
    max_deviation_pct: float = 0.5,
) -> dict[str, tuple[pd.DataFrame, dict]]:
    """Concurrent confirmed fetch for the watchlist.

    Returns {symbol: (indicators_df, confirmation_meta)}; symbols whose
    sources both fail are omitted (fail-closed, same as before).
    """
    import concurrent.futures
    from s3ntinel.config import settings

    target_symbols = symbols or settings.watchlist
    results: dict[str, tuple[pd.DataFrame, dict]] = {}

    def _fetch_one(sym: str) -> tuple[str, tuple[pd.DataFrame, dict] | None]:
        try:
            return sym, fetch_confirmed_candles(
                symbol=sym, timeframe=timeframe, limit=limit,
                max_deviation_pct=max_deviation_pct,
            )
        except Exception as e:
            print(f"[market_data] Confirmed fetch failed for {sym}: {e}")
            return sym, None

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(target_symbols), 5)) as executor:
        futures = [executor.submit(_fetch_one, sym) for sym in target_symbols]
        for f in concurrent.futures.as_completed(futures):
            sym, res = f.result()
            if res is not None and not res[0].empty:
                results[sym] = res
    return results
