from __future__ import annotations
import json
from dataclasses import dataclass, asdict
from .provider import LLMProvider

SYSTEM_PROMPT = """You are the risk-aware analyst brain of a paper-trading system.
A quantitative strategy has produced a signal. Your job is NOT to predict price.
Your job: judge whether the signal agrees with the market regime and context,
and APPROVE or VETO it. You may never override position sizing or risk rules —
those are enforced elsewhere. Be skeptical: most signals deserve a veto.
Reply with ONLY valid JSON: {"decision":"APPROVE"|"VETO","confidence":0.0-1.0,"rationale":"one sentence"}"""


@dataclass
class AgentDecision:
    strategy: str
    signal: int
    regime: str
    decision: str
    confidence: float
    rationale: str
    brain: str

    def to_dict(self):
        return asdict(self)


class AnalystAgent:
    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def review(self, strategy: str, signal: int, regime: str, row: dict) -> AgentDecision:
        ctx = {"strategy": strategy, "signal": int(signal), "regime": regime,
               "close": round(float(row["close"]), 2), "rsi": round(float(row["rsi"]), 1),
               "zscore": round(float(row["zscore"]), 2), "volume_spike_x": round(float(row["vol_spike"]), 2)}
        try:
            out = self.provider.complete_json(SYSTEM_PROMPT, json.dumps(ctx))
            decision = str(out.get("decision", "VETO")).upper()
            if decision not in ("APPROVE", "VETO"):
                decision = "VETO"
            return AgentDecision(strategy, int(signal), regime, decision,
                                 float(out.get("confidence", 0.5)),
                                 str(out.get("rationale", ""))[:300], self.provider.name)
        except Exception as e:  # noqa: BLE001 - brain failure must fail SAFE (veto), never trade blind
            return AgentDecision(strategy, int(signal), regime, "VETO", 0.0,
                                 f"brain error -> safe veto ({type(e).__name__})", self.provider.name)
