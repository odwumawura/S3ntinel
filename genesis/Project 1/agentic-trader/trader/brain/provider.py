from __future__ import annotations
import json
import requests
from ..config import Settings


class LLMProvider:
    name = "base"

    def complete_json(self, system: str, user: str) -> dict:
        raise NotImplementedError


class MockProvider(LLMProvider):
    """Rule-based stand-in brain. Lets the whole system run/test with zero API keys.
    It deliberately behaves like a cautious analyst so paper results stay meaningful."""
    name = "mock"

    def complete_json(self, system: str, user: str) -> dict:
        ctx = json.loads(user)
        regime, strat, sig = ctx["regime"], ctx["strategy"], ctx["signal"]
        # A cautious analyst: approve signals that agree with regime, veto counter-regime noise.
        agree = (
            (strat == "trend_following" and regime in ("strong_uptrend", "strong_downtrend"))
            or (strat == "mean_reversion" and regime == "range")
            or (strat == "momentum_breakout" and regime in ("strong_uptrend", "strong_downtrend", "high_volatility_chop"))
        )
        if agree:
            return {"decision": "APPROVE", "confidence": 0.68,
                    "rationale": f"{strat} signal ({sig}) agrees with {regime} regime."}
        return {"decision": "VETO", "confidence": 0.62,
                "rationale": f"{strat} signal fights the {regime} regime — stand aside."}


class OpenAICompatibleProvider(LLMProvider):
    """Works with DeepSeek (default), OpenAI, and most OpenAI-compatible endpoints."""

    def __init__(self, settings: Settings):
        self.s = settings
        self.name = settings.llm_provider

    def complete_json(self, system: str, user: str) -> dict:
        url = self.s.llm_base_url.rstrip("/") + "/chat/completions"
        r = requests.post(url, timeout=60,
                          headers={"Authorization": f"Bearer {self.s.llm_api_key}",
                                   "Content-Type": "application/json"},
                          json={"model": self.s.llm_model, "temperature": 0.2,
                                "messages": [{"role": "system", "content": system},
                                             {"role": "user", "content": user}]})
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"].strip()
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return json.loads(text)


def make_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "mock":
        print("[brain] using MOCK brain (rule-based). Set LLM_* env vars for DeepSeek/real LLM.")
        return MockProvider()
    print(f"[brain] using {settings.llm_provider} model={settings.llm_model}")
    return OpenAICompatibleProvider(settings)
