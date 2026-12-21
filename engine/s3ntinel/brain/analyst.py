from __future__ import annotations
import json
from dataclasses import dataclass, asdict
from s3ntinel.brain.provider import LLMProvider

SYSTEM_PROMPT = """You are the risk-aware analyst brain of the S3ntinel trading system.
A quantitative strategy has proposed a trading signal. Your job is NOT to predict future price.
Your job: judge whether the signal agrees with the technical regime and cross-market context, or whether it fights active contradictions across macro, on-chain, and derivatives positioning.
Be skeptical: most signals in crypto are false breakouts or chop traps that deserve a VETO.
Reply with ONLY valid JSON in this exact schema:
{"decision": "APPROVE" | "VETO", "confidence": 0.0-1.0, "rationale": "one concise sentence explaining why"}"""


@dataclass
class AgentDecision:
    strategy: str
    signal: int
    regime: str
    decision: str  # APPROVE | VETO
    confidence: float
    rationale: str
    brain: str

    def to_dict(self) -> dict:
        return asdict(self)


class AnalystAgent:
    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def review(
        self,
        strategy: str,
        signal: int,
        regime: str,
        candle_stats: dict,
        contradictions: list[dict] | None = None,
    ) -> AgentDecision:
        ctx = {
            "strategy": strategy,
            "signal": int(signal),
            "signal_side": "BUY_LONG" if signal > 0 else "SELL_SHORT",
            "regime": regime,
            "close": round(float(candle_stats.get("close", 0.0)), 2),
            "rsi": round(float(candle_stats.get("rsi", 50.0)), 1),
            "zscore": round(float(candle_stats.get("zscore", 0.0)), 2),
            "volume_spike_ratio": round(float(candle_stats.get("vol_spike", 1.0)), 2),
            "contradictions": [c.get("conflict", "") for c in (contradictions or [])],
        }

        # Check for user-adopted learned lessons (Gated: only active if explicitly enabled and adopted)
        prompt = SYSTEM_PROMPT
        try:
            from s3ntinel.brain.learner import JournalLearner
            addon = JournalLearner().get_learned_prompt_addon()
            if addon:
                prompt += "\n" + addon
        except Exception:
            pass

        try:
            out = self.provider.complete_json(prompt, json.dumps(ctx))
            decision = str(out.get("decision", "VETO")).upper()
            if decision not in ("APPROVE", "VETO"):
                decision = "VETO"

            conf = float(out.get("confidence", 0.5))
            rationale = str(out.get("rationale", ""))[:300]
            return AgentDecision(
                strategy=strategy,
                signal=int(signal),
                regime=regime,
                decision=decision,
                confidence=conf,
                rationale=rationale,
                brain=self.provider.name,
            )
        except Exception as e:
            # Brain failure must FAIL CLOSED (VETO). Never trade blind on an exception.
            return AgentDecision(
                strategy=strategy,
                signal=int(signal),
                regime=regime,
                decision="VETO",
                confidence=0.0,
                rationale=f"brain failure -> fail safe veto ({type(e).__name__})",
                brain=self.provider.name,
            )
