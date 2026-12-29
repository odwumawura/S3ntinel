"""Paper broker: simulated fills at real market prices with realistic costs.

Fills use the live DexScreener price; slippage + fees are charged per config
so paper results stay comparable to live. Bankroll, positions and trades are
persisted in SQLite (see db.py).
"""
from __future__ import annotations

import time
import uuid
from typing import Dict, List, Optional

from ..config import Config
from ..db import get_conn, get_open_positions, save_position, save_trade
from ..log import logger
from ..models import Chain, Position, TokenCandidate, Trade

import requests as _requests

SOL_MINT = "So11111111111111111111111111111111111111112"
LAMPORTS = 1_000_000_000

_sol_price_cache = {"ts": 0.0, "px": 0.0}


def sol_price_usd() -> float:
    """Live SOL/USD from DexScreener, 60s cache. 0.0 when unavailable."""
    if time.time() - _sol_price_cache["ts"] < 60:
        return _sol_price_cache["px"]
    try:
        r = _requests.get(
            f"https://api.dexscreener.com/latest/dex/tokens/{SOL_MINT}",
            timeout=8)
        for p in r.json().get("pairs") or []:
            if p.get("priceUsd"):
                _sol_price_cache["px"] = float(p["priceUsd"])
                _sol_price_cache["ts"] = time.time()
                return _sol_price_cache["px"]
    except Exception:
        pass
    return _sol_price_cache["px"]


def jupiter_price_impact_pct(input_mint: str, output_mint: str,
                             amount_in_raw: int,
                             slippage_bps: int = 150) -> Optional[float]:
    """REAL route price impact (PERCENT) from Jupiter's quote for this exact
    amount, or None when no route / API unavailable. Pool fees are already
    inside Jupiter's outAmount, so callers using this must NOT add the dex
    fee again."""
    from ..sources.jupiter import jupiter_quote, quote_price_impact_pct
    q = jupiter_quote(None, input_mint, output_mint, amount_in_raw,
                      slippage_bps=slippage_bps)
    return quote_price_impact_pct(q)


def estimate_slippage_pct(size_usd: float, liquidity_usd: float,
                          overhead_pct: float = 0.3,
                          impact_multiplier: float = 1.5,
                          fallback_pct: float = 1.5) -> float:
    """Liquidity-aware slippage estimate, PERCENT, one-way.

    Constant-product price impact for spending `size_usd` into a pool with
    total liquidity `liquidity_usd` (both sides) is size / (liquidity/2).
    We add a routing overhead constant and multiply the raw impact to cover
    adverse selection between signal and fill (the price moves while we
    act). Clamped to sane bounds; falls back to the fixed estimate when
    liquidity is unknown (0 liquidity).
    """
    if liquidity_usd and liquidity_usd > 0:
        impact_pct = size_usd / (liquidity_usd / 2.0) * 100.0
        est = overhead_pct + impact_multiplier * impact_pct
    else:
        est = fallback_pct
    return max(0.1, min(50.0, est))


class PaperBroker:
    def __init__(self, config: Config, conn):
        self.config = config
        self.conn = conn
        self.starting_bankroll = float(config.get("risk", "starting_bankroll_usd", default=1000))
        # frictions (percent): fixed fallback slippage each way + dex fee
        self.slippage_pct = float(config.get("risk", "slippage_pct_each_way", default=1.5))
        self.dex_fee_pct = float(config.get("risk", "dex_fee_pct", default=0.5))
        # liquidity-aware slippage model knobs (see estimate_slippage_pct)
        self.slippage_overhead_pct = float(config.get("risk", "slippage_overhead_pct", default=0.3))
        self.slippage_impact_multiplier = float(config.get("risk", "slippage_impact_multiplier", default=1.5))
        # real route quotes (Solana): fill slippage from Jupiter's actual
        # price impact for the traded amount; falls back to the CPMM model
        self.use_real_quotes = bool(config.get("risk", "use_real_quotes", default=True))

    # ---------------- fills ---------------- #
    def _fill_costs(self, value_usd: float, token_address: str,
                    chain: Chain, liquidity_usd: float) -> tuple[float, float]:
        """Returns (slippage_pct, dex_fee_pct) for a fill of `value_usd`.
        Solana with real quotes: Jupiter's route price impact for the
        equivalent SOL value; pool fees are inside the route so fee=0.
        Sells use the value-equivalent buy route's impact (symmetry
        approximation — fee asymmetry is small at our sizes). Anything
        without a route (pre-graduation, EVM) uses the CPMM model."""
        if (self.use_real_quotes and chain.family == "solana"):
            solpx = sol_price_usd()
            if solpx > 0:
                lamports = int(value_usd / solpx * LAMPORTS)
                impact = jupiter_price_impact_pct(SOL_MINT, token_address,
                                                  lamports)
                if impact is not None:
                    return max(impact, 0.05), 0.0
        slip = estimate_slippage_pct(
            value_usd, liquidity_usd, self.slippage_overhead_pct,
            self.slippage_impact_multiplier, self.slippage_pct)
        return slip, self.dex_fee_pct

    def buy(self, c: TokenCandidate, size_usd: float, strategy: str = "") -> Trade:
        slip, fee = self._fill_costs(size_usd, c.address, c.chain,
                                     c.liquidity_usd)
        fill_price = c.price_usd * (1 + (slip + fee) / 100)
        qty = (size_usd * (1 - fee / 100)) / fill_price
        logger.info("PAPER BUY %s %.2f USD @ %.10f slip=%.2f%% fee=%.2f%% (%s)",
                    c.symbol, size_usd, fill_price, slip, fee,
                    "jupiter-quote" if fee == 0 else "cpmm-model")
        t = Trade(
            id=uuid.uuid4().hex[:12], chain=c.chain, address=c.address,
            symbol=c.symbol, side="buy", size_usd=size_usd, price_usd=fill_price,
            strategy=strategy, mode="paper",
        )
        save_trade(self.conn, t)
        pos = Position(
            trade_id=t.id, chain=c.chain, address=c.address, symbol=c.symbol,
            size_usd=size_usd, entry_price=fill_price, current_price=c.price_usd,
            stop_loss_price=0.0, strategy=strategy, mode="paper",
        )
        save_position(self.conn, pos)
        return t

    def sell(self, trade_id: str, price_usd: float, fraction: float = 1.0,
             reason: str = "", liquidity_usd: float = 0.0) -> Optional[Trade]:
        """fraction 0..1 of remaining position. Returns the closing trade."""
        pos_row = self.conn.execute(
            "SELECT * FROM positions WHERE trade_id=? AND closed=0",
            (trade_id,)).fetchone()
        if not pos_row:
            return None
        pos = dict(pos_row)
        remaining_usd = pos["size_usd"] * (1 - pos.get("sold_fraction", 0))
        entry_price = pos["entry_price"]
        est_sell_value = remaining_usd * fraction * (
            price_usd / max(entry_price, 1e-12))
        slip, fee = self._fill_costs(est_sell_value, pos["address"],
                                     Chain(pos["chain"]), liquidity_usd)
        sell_usd = remaining_usd * fraction
        exit_price = price_usd * (1 - (slip + fee) / 100)
        pnl_usd = sell_usd * (exit_price / entry_price - 1)
        t = Trade(
            id=uuid.uuid4().hex[:12], chain=Chain(pos["chain"]),
            address=pos["address"], symbol=pos["symbol"], side="sell",
            size_usd=sell_usd, price_usd=exit_price, pnl_usd=pnl_usd,
            status="closed", closed_at=time.time(), exit_reason=reason,
            strategy=pos.get("strategy", ""), mode="paper",
        )
        save_trade(self.conn, t)
        # `fraction` is of the REMAINING position; convert to of-original
        sold_before = pos.get("sold_fraction") or 0
        new_sold = min(1.0, sold_before + (1 - sold_before) * fraction)
        self.conn.execute(
            "UPDATE positions SET sold_fraction = ?, current_price=? "
            "WHERE trade_id=?",
            (new_sold, price_usd, trade_id))
        if fraction >= 0.999:
            self.conn.execute(
                "UPDATE positions SET closed=1, closed_at=?, exit_reason=? "
                "WHERE trade_id=?", (time.time(), reason, trade_id))
        self.conn.commit()
        logger.info("PAPER SELL %s %.2f USD @ %.10f pnl=%.2f (%s)",
                    pos["symbol"], sell_usd, exit_price, pnl_usd, reason)
        return t
