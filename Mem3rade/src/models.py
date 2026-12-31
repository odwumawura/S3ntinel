"""Core data models for the memecoin bot.

Everything that flows through the pipeline is described here: discovered
candidates, the individual safety checks, the aggregated report, trades,
positions and the live risk state.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class Chain(str, Enum):
    SOLANA = "solana"
    ETH = "ethereum"
    BASE = "base"
    BNB = "bsc"

    @property
    def family(self) -> str:
        return "evm" if self in (Chain.ETH, Chain.BASE, Chain.BNB) else "solana"

    @property
    def goplus_chain_id(self) -> Optional[int]:
        return {"ethereum": 1, "base": 8453, "bsc": 56}.get(self.value)

    @classmethod
    def from_str(cls, s: str) -> "Chain":
        return cls(s.strip().lower())


class CheckStatus(str, Enum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    SKIP = "skip"


@dataclass
class TokenCandidate:
    chain: Chain
    address: str
    symbol: str = ""
    name: str = ""
    dex: str = ""
    pair_address: str = ""
    source: str = ""
    price_usd: float = 0.0
    liquidity_usd: float = 0.0
    volume_24h: float = 0.0
    volume_5m: float = 0.0
    market_cap: float = 0.0
    fdv: float = 0.0
    age_seconds: float = 0.0
    buys_5m: int = 0
    sells_5m: int = 0
    buys_1h: int = 0
    sells_1h: int = 0
    price_change_5m_pct: float = 0.0
    price_change_1h_pct: float = 0.0
    price_change_24h_pct: float = 0.0
    socials: List[str] = field(default_factory=list)
    websites: List[str] = field(default_factory=list)
    image_url: str = ""
    discovered_at: float = field(default_factory=time.time)
    extra: Dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.chain.value}:{self.address.lower()}"


@dataclass
class CheckResult:
    name: str
    status: CheckStatus
    weight: float            # 0..1 contribution to safety; negative if it failed
    reason: str
    detail: Dict[str, Any] = field(default_factory=dict)
    source: str = ""


@dataclass
class TokenReport:
    candidate: TokenCandidate
    checks: List[CheckResult] = field(default_factory=list)
    safety_score: float = 0.0          # 0..100
    alpha_score: float = 0.0           # 0..100
    narrative_score: Optional[float] = None
    decision: str = "WATCH"            # BUY | REJECT | WATCH
    reasons: List[str] = field(default_factory=list)
    strategy: str = ""
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chain": self.candidate.chain.value,
            "address": self.candidate.address,
            "symbol": self.candidate.symbol,
            "name": self.candidate.name,
            "dex": self.candidate.dex,
            "price_usd": self.candidate.price_usd,
            "liquidity_usd": self.candidate.liquidity_usd,
            "volume_24h": self.candidate.volume_24h,
            "market_cap": self.candidate.market_cap,
            "age_seconds": round(self.candidate.age_seconds, 1),
            "safety_score": round(self.safety_score, 1),
            "alpha_score": round(self.alpha_score, 1),
            "narrative_score": self.narrative_score,
            "decision": self.decision,
            "strategy": self.strategy,
            "reasons": self.reasons,
            "checks": [
                {"name": c.name, "status": c.status.value, "reason": c.reason,
                 "source": c.source} for c in self.checks
            ],
            "socials": self.candidate.socials,
            "discovered_at": self.candidate.discovered_at,
        }


@dataclass
class Trade:
    id: str
    chain: Chain
    address: str
    symbol: str
    side: str                       # "buy" | "sell"
    size_usd: float
    price_usd: float
    pnl_usd: float = 0.0
    status: str = "open"            # open | closed
    opened_at: float = field(default_factory=time.time)
    closed_at: Optional[float] = None
    exit_reason: str = ""
    strategy: str = ""
    mode: str = "paper"            # paper | live


@dataclass
class Position:
    trade_id: str
    chain: Chain
    address: str
    symbol: str
    size_usd: float
    entry_price: float
    current_price: float = 0.0
    tp_hit: List[bool] = field(default_factory=list)
    stop_loss_price: float = 0.0
    trailing_peak: float = 0.0
    break_even: bool = False
    strategy: str = ""
    opened_at: float = field(default_factory=time.time)
    mode: str = "paper"
    entry_costs_usd: float = 0.0    # tx fees + rent charged at entry (real
                                    # money eaten before any price move)
