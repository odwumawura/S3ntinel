from __future__ import annotations
import json
import re
import urllib.request
from s3ntinel.config import Settings, settings


class LLMProvider:
    name: str = "base"

    def complete_json(self, system: str, user: str) -> dict:
        raise NotImplementedError


class MockProvider(LLMProvider):
    """
    Cautious rule-based stand-in brain.
    Allows running and validating the entire pipeline with zero API keys or external billing.
    """
    name = "mock"

    def complete_json(self, system: str, user: str) -> dict:
        ctx = json.loads(user)
        regime = ctx.get("regime", "range")
        strat = ctx.get("strategy", "")
        sig = ctx.get("signal", 0)
        contradictions = ctx.get("contradictions", [])

        # S3ntinel rule: if there are major macro/positioning contradictions, veto the breakout!
        if len(contradictions) >= 2:
            return {
                "decision": "VETO",
                "confidence": 0.85,
                "rationale": f"Multiple market contradictions active ({len(contradictions)} divergences) — stand aside."
            }

        # Validate breakout alignment
        if strat == "momentum_breakout":
            if regime in ("strong_uptrend", "strong_downtrend"):
                return {
                    "decision": "APPROVE",
                    "confidence": 0.72,
                    "rationale": f"Breakout signal ({sig}) aligns with verified {regime} regime."
                }
            return {
                "decision": "VETO",
                "confidence": 0.65,
                "rationale": f"Breakout proposed during {regime} — high false-breakout risk."
            }

        # Baseline trend following
        if strat == "trend_following":
            if regime in ("strong_uptrend", "strong_downtrend"):
                return {
                    "decision": "APPROVE",
                    "confidence": 0.68,
                    "rationale": f"Trend signal agrees with {regime} structure."
                }
            return {
                "decision": "VETO",
                "confidence": 0.60,
                "rationale": f"Trend signal fights consolidation in {regime}."
            }

        return {"decision": "VETO", "confidence": 0.50, "rationale": "Strategy not recognized."}


class OpenAICompatibleProvider(LLMProvider):
    """
    Direct integration for DeepSeek (default) or any OpenAI-compatible completions endpoint.
    """

    def __init__(self, s: Settings | None = None):
        self.s = s or settings
        self.name = self.s.llm_provider

    def complete_json(self, system: str, user: str) -> dict:
        url = self.s.llm_base_url.rstrip("/") + "/chat/completions"
        payload = json.dumps({
            "model": self.s.llm_model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user}
            ],
            "response_format": {"type": "json_object"}
        }).encode("utf-8")

        headers = {
            "Authorization": f"Bearer {self.s.llm_api_key}",
            "Content-Type": "application/json",
            "User-Agent": "s3ntinel/1.0"
        }

        req = urllib.request.Request(url, data=payload, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        content = data["choices"][0]["message"]["content"].strip()
        # Robust JSON extraction: handles markdown fences or conversational preambles
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        content = content.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return json.loads(content)


def get_llm_provider(s: Settings | None = None) -> LLMProvider:
    cfg = s or settings
    if cfg.llm_provider == "mock" or not cfg.llm_api_key:
        return MockProvider()
    return OpenAICompatibleProvider(cfg)
