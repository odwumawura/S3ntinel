"""Alpha scorer: turns a safety-passed candidate into a 0..100 alpha score.

Weights come from config (safety 40, liquidity 12, volume 16, holders 10,
momentum 12, social 10). SAFETY IS DOMINANT AND NON-NEGOTIABLE: a rejected
token can never be recommended regardless of how hot its alpha looks.
"""
from __future__ import annotations

import math
from typing import Dict, Optional

from ..config import Config
from ..log import logger
from ..models import CheckStatus, TokenCandidate


def _norm(value: float, target: float) -> float:
    """Logistic-ish ramp: 0 below half target, 1.0 at/above target."""
    if target <= 0:
        return 0.0
    return min(1.0, max(0.0, math.log10(max(value, 1) / (target * 0.5) + 1e-9) /
                        math.log10(2.0)))


class Scorer:
    def __init__(self, config: Config):
        self.config = config
        w = config.get("scoring", "weights", default={})
        self.w = {
            "safety": float(w.get("safety", 40)),
            "liquidity": float(w.get("liquidity", 12)),
            "volume": float(w.get("volume", 16)),
            "holders": float(w.get("holders", 10)),
            "momentum": float(w.get("momentum", 12)),
            "social": float(w.get("social", 10)),
        }
        self.entry_threshold = float(config.get("scoring", "entry_threshold", default=62))
        self.narrative_weight = float(config.get("llm", "narrative_weight", default=0.6))

    def components(self, c: TokenCandidate,
                   narrative_score: Optional[float] = None) -> Dict[str, float]:
        """Each component normalized 0..1."""
        comps: Dict[str, float] = {}

        # --- safety (dominant) ---
        safety = c.extra.get("safety") or {}
        comps["safety"] = (safety.get("safety_score") or 0) / 100.0

        # --- liquidity: depth + liquidity/mcap ratio ---
        liq_score = _norm(c.liquidity_usd, 50_000)
        if c.market_cap > 0:
            ratio = c.liquidity_usd / c.market_cap
            liq_score = 0.7 * liq_score + 0.3 * min(1.0, ratio / 0.15)
        comps["liquidity"] = liq_score

        # --- volume: 24h volume, 5m activity, buy pressure ---
        v24 = _norm(c.volume_24h, 100_000)
        v5 = _norm(c.volume_5m, 2_000)
        buys, sells = c.buys_5m or c.buys_1h, c.sells_5m or c.sells_1h
        pressure = 0.5
        if (buys + sells) > 0:
            pressure = buys / (buys + sells)
        comps["volume"] = 0.45 * v24 + 0.25 * v5 + 0.30 * pressure

        # --- holders: distribution health (lower top10% = better) ---
        top10 = c.extra.get("holders_top10_pct")
        if top10 is not None:
            comps["holders"] = max(0.0, min(1.0, (50.0 - top10) / 40.0))
        else:
            comps["holders"] = 0.5   # unknown (Solana path) -> neutral

        # --- momentum: recent price action ---
        m = 0.0
        h1 = c.price_change_1h_pct
        m5 = c.price_change_5m_pct
        if h1 > 0:
            m += min(1.0, h1 / 30.0)
        if m5 > 0:
            m += min(0.5, m5 / 10.0)
        comps["momentum"] = min(1.0, m * 0.7)

        # --- social: links found + LLM narrative (if available) ---
        s = 0.4 if (c.socials or c.websites) else 0.0
        if narrative_score is not None:
            s = s * (1 - self.narrative_weight) + narrative_score * self.narrative_weight
        else:
            s += 0.2   # neutral bonus when LLM not enabled
        comps["social"] = min(1.0, s)

        return comps

    def score(self, c: TokenCandidate,
              narrative_score: Optional[float] = None) -> Dict[str, object]:
        comps = self.components(c, narrative_score)
        alpha = sum(self.w[k] * v for k, v in comps.items())
        alpha = max(0.0, min(100.0, alpha))
        c.extra["alpha_score"] = alpha
        c.extra["score_components"] = {k: round(v, 3) for k, v in comps.items()}

        safety = c.extra.get("safety") or {}
        reasons = []
        if comps["momentum"] > 0.5:
            reasons.append(f"strong momentum (1h {c.price_change_1h_pct:+.1f}%)")
        if comps["volume"] > 0.6:
            reasons.append(f"healthy volume ${c.volume_24h:,.0f}/24h, "
                           f"buy pressure {c.buys_5m}:{c.sells_5m}")
        if comps["liquidity"] > 0.6:
            reasons.append(f"deep liquidity ${c.liquidity_usd:,.0f}")
        if safety.get("warnings"):
            reasons.append(f"warnings: {'; '.join(safety['warnings'][:3])}")

        return {
            "alpha_score": alpha,
            "components": {k: round(v, 3) for k, v in comps.items()},
            "passes_threshold": (not safety.get("rejected", True)
                                 and alpha >= self.entry_threshold),
            "reasons": reasons,
        }
