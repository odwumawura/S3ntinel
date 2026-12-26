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


# Provider presets: (default base URL, default model) used only when
# the matching env var is unset. Any unlisted provider name is treated
# as a custom OpenAI-compatible endpoint driven purely by env vars.
PROVIDER_PRESETS: dict[str, tuple[str, str]] = {
    "deepseek": ("https://api.deepseek.com/v1", "deepseek-chat"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
}


class OpenAICompatibleProvider(LLMProvider):
    """
    Any OpenAI-compatible chat-completions endpoint (DeepSeek, OpenAI,
    or a custom/local server), selected purely by env vars:
    LLM_API_KEY + LLM_BASE_URL + LLM_MODEL (+ optional LLM_PROVIDER label).
    """

    def __init__(
        self,
        s: Settings | None = None,
        provider_name: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ):
        self.s = s or settings
        self.name = provider_name or str(getattr(self.s, "llm_provider", "") or "openai-compatible")
        self.base_url = base_url if base_url is not None else (getattr(self.s, "llm_base_url", "") or "")
        self.model = model or getattr(self.s, "llm_model", "") or "deepseek-chat"
        self.api_key = getattr(self.s, "llm_api_key", "")

    def _request_json(self, payload: dict) -> dict:
        url = self.base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": "s3ntinel/1.0",
        }
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def complete_json(self, system: str, user: str) -> dict:
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
        }
        try:
            data = self._request_json(payload)
        except Exception:
            # Some OpenAI-compatible servers/models reject response_format
            # (400). Retry once without it — model-agnostic compatibility.
            payload.pop("response_format", None)
            data = self._request_json(payload)

        content = data["choices"][0]["message"]["content"].strip()
        # Robust JSON extraction: handles markdown fences or conversational preambles
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        content = content.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return json.loads(content)


def get_llm_provider(s: Settings | None = None) -> LLMProvider:
    """Env-driven, model-agnostic provider selection.

    LLM_PROVIDER=mock (or no LLM_API_KEY) -> deterministic MockProvider.
    Otherwise an OpenAI-compatible provider: LLM_BASE_URL / LLM_MODEL
    from env win; unset values fall back to the provider preset
    (deepseek/openai), and any other provider name uses pure env values
    (last-resort defaults: DeepSeek endpoint/model).
    """
    cfg = s or settings
    provider_name = str(getattr(cfg, "llm_provider", "") or "").strip().lower()
    if provider_name == "mock" or not getattr(cfg, "llm_api_key", ""):
        return MockProvider()
    preset_url, preset_model = PROVIDER_PRESETS.get(provider_name, ("", ""))
    base_url = (getattr(cfg, "llm_base_url", "") or "").strip() or preset_url or "https://api.deepseek.com/v1"
    model = (getattr(cfg, "llm_model", "") or "").strip() or preset_model or "deepseek-chat"
    return OpenAICompatibleProvider(cfg, provider_name=provider_name, base_url=base_url, model=model)
