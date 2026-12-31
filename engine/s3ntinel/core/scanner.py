from __future__ import annotations
from dataclasses import dataclass, asdict
import pandas as pd
from s3ntinel.config import Settings, settings
from s3ntinel.core.market_data import get_watchlist_confirmed_candles
from s3ntinel.strategies.breakout import MomentumBreakout


@dataclass
class WatchlistAssetSnapshot:
    symbol: str
    price: float
    ret_24h_pct: float
    relative_strength_vs_btc_pct: float
    volume_spike_ratio: float
    regime: str
    signal: int  # 1 = Breakout Long, -1 = Breakdown Short, 0 = Flat/Chop
    setup_quality: float  # Score 0 to 100
    # M2 cross-confirmation: True only when both live sources agree.
    confirmed: bool = False
    data_sources: list[str] | None = None
    price_deviation_pct: float | None = None
    # F1: which manipulation defence withheld confirmation, if any
    # (single_source | disagreement | stale_skew | stale_bar |
    # outlier_bar); None when confirmed.
    halt_reason: str | None = None

    def to_dict(self):
        return asdict(self)


class WatchlistScanner:
    def __init__(self, s: Settings | None = None):
        self.s = s or settings
        self.strategy = MomentumBreakout(lookback=20, volume_threshold=1.2, spot_only=self.s.spot_only)

    def scan(self, symbols: list[str] | None = None) -> list[WatchlistAssetSnapshot]:
        """
        Scan all assets in the watchlist.
        Computes 24h returns, relative strength vs BTC, and breakout setups.
        """
        target_symbols = symbols or self.s.watchlist
        confirmed_map = get_watchlist_confirmed_candles(target_symbols, timeframe=self.s.timeframe, limit=100)
        candles_map = {s: df for s, (df, _meta) in confirmed_map.items()}
        meta_map = {s: meta for s, (_df, meta) in confirmed_map.items()}

        btc_ret_24h = 0.0
        btc_df = candles_map.get("BTCUSDT")
        if btc_df is not None and len(btc_df) >= 24:
            btc_ret_24h = (btc_df["close"].iloc[-1] / btc_df["close"].iloc[-24] - 1.0) * 100.0

        snapshots: list[WatchlistAssetSnapshot] = []

        for sym in target_symbols:
            df = candles_map.get(sym)
            if df is None or len(df) < 25:
                continue

            cur = df.iloc[-1]
            close_p = float(cur["close"])

            # 24h return
            ret_24h = (close_p / df["close"].iloc[-24] - 1.0) * 100.0
            rs_btc = ret_24h - btc_ret_24h if sym != "BTCUSDT" else 0.0
            vol_spike = float(cur.get("vol_spike", 1.0))
            regime = str(cur.get("regime", "range"))

            # Strategy signal
            sig_series = self.strategy.generate_signals(df)
            signal = int(sig_series.iloc[-1])

            # Setup quality score (0 to 100)
            score = 50.0
            if signal != 0:
                score += 25.0
            if vol_spike > 1.5:
                score += 15.0
            elif vol_spike > 1.2:
                score += 10.0
            if rs_btc > 2.0:
                score += 10.0
            elif rs_btc < -2.0:
                score -= 10.0

            score = max(0.0, min(100.0, score))

            snapshots.append(WatchlistAssetSnapshot(
                symbol=sym,
                price=float(round(close_p, 2 if close_p > 10 else 4)),
                ret_24h_pct=float(round(ret_24h, 2)),
                relative_strength_vs_btc_pct=float(round(rs_btc, 2)),
                volume_spike_ratio=float(round(vol_spike, 2)),
                regime=regime,
                signal=int(signal),
                setup_quality=float(round(score, 1)),
                confirmed=bool(meta_map.get(sym, {}).get("confirmed", False)),
                data_sources=list(meta_map.get(sym, {}).get("sources_ok", [])),
                price_deviation_pct=meta_map.get(sym, {}).get("deviation_pct"),
                halt_reason=meta_map.get(sym, {}).get("halt_reason"),
            ))

        # Sort by setup quality descending
        snapshots.sort(key=lambda x: (abs(x.signal), x.setup_quality), reverse=True)
        return snapshots
