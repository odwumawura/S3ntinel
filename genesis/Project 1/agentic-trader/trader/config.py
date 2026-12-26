from __future__ import annotations
import os
from dataclasses import dataclass


def _load_dotenv(path: str = ".env") -> None:
    """Tiny .env loader (no extra dependency). Existing env vars win."""
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


@dataclass
class Settings:
    # --- LLM brain (provider-agnostic) ---
    llm_provider: str = "mock"          # deepseek | openai-compatible | mock
    llm_model: str = "deepseek-chat"
    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: str = ""

    # --- Market (exchange-agnostic for now) ---
    symbol: str = "BTCUSDT"
    interval: str = "1h"

    # --- Risk: THE LAW. The AI can never override these. ---
    starting_equity: float = 400.0      # matches playbook: <$500 stack
    risk_per_trade_pct: float = 1.0     # risk at most 1% of equity per trade
    max_daily_loss_pct: float = 3.0     # kill-switch for the day
    max_open_positions: int = 1
    fee_pct: float = 0.10               # per side, % (typical spot taker)
    slippage_pct: float = 0.05          # per side, %

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv()
        s = cls()
        s.llm_provider = os.getenv("LLM_PROVIDER", "mock").lower()
        s.llm_model = os.getenv("LLM_MODEL", s.llm_model)
        s.llm_base_url = os.getenv("LLM_BASE_URL", s.llm_base_url)
        s.llm_api_key = os.getenv("LLM_API_KEY", "")
        if s.llm_provider != "mock" and not s.llm_api_key:
            print(f"[config] WARNING: LLM_PROVIDER={s.llm_provider} but no LLM_API_KEY set "
                  f"-> falling back to mock brain.")
            s.llm_provider = "mock"
        return s
