from __future__ import annotations
import sys
from pathlib import Path

# Add package root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from s3ntinel.config import settings
from s3ntinel.brain.provider import get_llm_provider
from s3ntinel.brain.analyst import AnalystAgent


def test_brain_connection():
    print("=" * 65)
    print("S3NTINEL AI BRAIN VERIFICATION TEST")
    print("=" * 65)
    print(f"Provider:   {settings.llm_provider}")
    print(f"Model:      {settings.llm_model}")
    print(f"Base URL:   {settings.llm_base_url}")
    print(f"Key set:    {'YES (' + settings.llm_api_key[:6] + '...' + settings.llm_api_key[-4:] + ')' if settings.llm_api_key else 'NO (Falling back to MockProvider)'}")
    print("-" * 65)

    provider = get_llm_provider(settings)
    analyst = AnalystAgent(provider)

    sample_stats = {
        "close": 47120.0,
        "rsi": 62.4,
        "zscore": 1.85,
        "vol_spike": 1.45,
    }
    sample_contradictions = []

    print("\nSending test breakout setup to Brain...")
    print(f"  Asset:       BTCUSDT")
    print(f"  Signal:      +1 (Bullish Breakout)")
    print(f"  Regime:      strong_uptrend")
    print(f"  Stats:       RSI=62.4 | Volume Spike=1.45x")
    print(f"  Divergences: None (All Clear)")

    decision = analyst.review(
        strategy="momentum_breakout",
        signal=1,
        regime="strong_uptrend",
        candle_stats=sample_stats,
        contradictions=sample_contradictions,
    )

    print("\n" + "-" * 65)
    print(f"BRAIN VERDICT:    {decision.decision}")
    print(f"Confidence:       {decision.confidence * 100:.1f}%")
    print(f"Rationale:        \"{decision.rationale}\"")
    print(f"Provider engine:  {decision.brain}")
    print("=" * 65)

    if settings.llm_provider == "mock" or not settings.llm_api_key:
        print("\n[NOTE] You are currently running the rule-based Mock brain.")
        print("To connect your real DeepSeek account, add this to your engine/.env file:")
        print("  LLM_PROVIDER=deepseek")
        print("  LLM_API_KEY=sk-your-real-deepseek-key-here")
    else:
        print("\n[SUCCESS] DeepSeek is connected and actively evaluating trade setups!")


if __name__ == "__main__":
    test_brain_connection()
