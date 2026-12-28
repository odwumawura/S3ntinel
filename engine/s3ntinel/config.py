from __future__ import annotations
import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
# override=True is load-bearing (docs/SETUP_PAGE.md): platform env may
# carry empty placeholders (KEY=) which, with the default override=False,
# silently shadow real values saved in the file — the exact bug that made
# saved keys look unsaved in the owner's earlier bot. On Render no .env
# file ships (git-ignored), so platform env is unaffected there.
load_dotenv(BASE_DIR / ".env", override=True)


@dataclass
class Settings:
    # Environment & Storage
    base_dir: Path = BASE_DIR
    data_dir: Path = BASE_DIR / "data"
    state_dir: Path = BASE_DIR / "s3ntinel" / "state"
    output_dir: Path = BASE_DIR / "outputs"

    # Trading Defaults
    symbol: str = os.getenv("SYMBOL", "BTCUSDT")
    watchlist: list[str] = field(default_factory=lambda: [
        s.strip() for s in os.getenv("WATCHLIST", "BTCUSDT,ETHUSDT,SOLUSDT").split(",") if s.strip()
    ])
    timeframe: str = os.getenv("TIMEFRAME", "1h")
    market_type: str = os.getenv("MARKET_TYPE", "futures")  # "spot" | "futures" (USDT-M Perpetual)
    spot_only: bool = os.getenv("SPOT_ONLY", "false").lower() == "true"  # Set false to allow native futures shorting
    leverage: float = float(os.getenv("LEVERAGE", "1.0"))  # 1.0x default (100% collateralized, zero borrowing danger)
    initial_equity: float = float(os.getenv("INITIAL_EQUITY", "100.0"))

    # Configurable Risk Guardrails (with Hard Safety Ceilings)
    risk_per_trade_pct: float = float(os.getenv("RISK_PER_TRADE_PCT", "1.0"))  # Default 1.0% (Hard ceiling: 5.0%)
    max_daily_loss_pct: float = float(os.getenv("MAX_DAILY_LOSS_PCT", "3.0"))  # Default 3.0% (Circuit breaker: 2%-10%)
    max_open_positions: int = int(os.getenv("MAX_OPEN_POSITIONS", "3"))  # Max concurrent slots: 1 to 5
    max_system_exposure_pct: float = float(os.getenv("MAX_SYSTEM_EXPOSURE_PCT", "20.0"))  # Default 20% (Hard ceiling: 50%)
    min_notional_usd: float = float(os.getenv("MIN_NOTIONAL_USD", "5.0"))  # Exchange minimum (5 USDT)
    portfolio_mode: str = os.getenv("PORTFOLIO_MODE", "multi")  # "single" | "multi"

    # Execution Costs
    fee_pct: float = float(os.getenv("FEE_PCT", "0.10"))  # 0.10% spot fee
    slippage_pct: float = float(os.getenv("SLIPPAGE_PCT", "0.05"))  # 0.05% slippage

    # Trailing Stop & Asymmetry Parameters
    initial_stop_atr_mult: float = float(os.getenv("STOP_ATR_MULT", "2.0"))  # 2x ATR initial stop
    breakeven_r_mult: float = float(os.getenv("BREAKEVEN_R_MULT", "1.5"))  # Move SL to BE at +1.5R
    trailing_atr_mult: float = float(os.getenv("TRAILING_ATR_MULT", "2.5"))  # 2.5x ATR trailing band

    # Brain / AI Provider
    # Default deepseek (not mock): get_llm_provider() falls back to the
    # MockProvider automatically when no API key is set, and an explicit
    # LLM_PROVIDER=mock is still honored. Defaulting to "mock" here made
    # a configured LLM_API_KEY silently ignored.
    # Fully env-driven + model-agnostic: any provider name other than
    # "mock" uses an OpenAI-compatible client; LLM_BASE_URL / LLM_MODEL
    # from env win, unset values resolve from per-provider presets in
    # brain/provider.py (deepseek / openai; custom names = pure env).
    llm_provider: str = os.getenv("LLM_PROVIDER", "deepseek")  # mock | deepseek | openai | any custom name
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "")  # "" -> provider preset
    llm_model: str = os.getenv("LLM_MODEL", "")  # "" -> provider preset

    # Alerts & Telegram
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")
    min_alert_severity: str = os.getenv("MIN_ALERT_SEVERITY", "info")  # act | watch | info
    telegram_heartbeat_interval_hours: int = int(os.getenv("TELEGRAM_HEARTBEAT_INTERVAL_HOURS", "24"))

    # Database (Neon Serverless PostgreSQL)
    database_url: str = os.getenv("DATABASE_URL", os.getenv("NEON_DATABASE_URL", ""))

    def get_risk_profile(self) -> dict:
        profile_file = self.state_dir / "risk_profile.json"
        if profile_file.exists():
            try:
                with open(profile_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "risk_per_trade_pct": self.risk_per_trade_pct,
            "max_system_exposure_pct": self.max_system_exposure_pct,
            "max_daily_loss_pct": self.max_daily_loss_pct,
            "max_open_positions": self.max_open_positions,
            "hard_ceilings": {
                "max_risk_per_trade_pct": 5.0,  # Hard ceiling: cannot exceed 5% per trade
                "max_system_exposure_pct": 50.0,  # Hard ceiling: at least 50% must remain in cash reserves
                "max_daily_loss_pct": 10.0,  # Circuit breaker ceiling
                "max_open_positions": 5,  # Max slots
            }
        }

    def update_risk_profile(self, updates: dict) -> dict:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        profile_file = self.state_dir / "risk_profile.json"
        cur = self.get_risk_profile()

        # Enforce Hard Ceilings against reckless parameters
        if "risk_per_trade_pct" in updates:
            val = float(updates["risk_per_trade_pct"])
            self.risk_per_trade_pct = max(0.25, min(5.0, val))  # Clamped to [0.25%, 5.0%]
            cur["risk_per_trade_pct"] = self.risk_per_trade_pct

        if "max_system_exposure_pct" in updates:
            val = float(updates["max_system_exposure_pct"])
            self.max_system_exposure_pct = max(10.0, min(50.0, val))  # Clamped to [10.0%, 50.0%]
            cur["max_system_exposure_pct"] = self.max_system_exposure_pct

        if "max_daily_loss_pct" in updates:
            val = float(updates["max_daily_loss_pct"])
            self.max_daily_loss_pct = max(1.5, min(10.0, val))
            cur["max_daily_loss_pct"] = self.max_daily_loss_pct

        if "max_open_positions" in updates:
            val = int(updates["max_open_positions"])
            self.max_open_positions = max(1, min(5, val))
            cur["max_open_positions"] = self.max_open_positions

        try:
            with open(profile_file, "w", encoding="utf-8") as f:
                json.dump(cur, f, indent=2)
        except Exception:
            pass

        return cur


settings = Settings()
# Initialize profile state if not already set
try:
    _p = settings.get_risk_profile()
    settings.risk_per_trade_pct = _p["risk_per_trade_pct"]
    settings.max_system_exposure_pct = _p["max_system_exposure_pct"]
    settings.max_daily_loss_pct = _p["max_daily_loss_pct"]
    settings.max_open_positions = _p["max_open_positions"]
except Exception:
    pass
