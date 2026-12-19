from __future__ import annotations
import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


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
    risk_per_trade_pct: float = float(os.getenv("RISK_PER_TRADE_PCT", "1.0"))  # Trader-chosen risk per trade (e.g. 0.5% - 2.0%)
    max_daily_loss_pct: float = float(os.getenv("MAX_DAILY_LOSS_PCT", "3.0"))  # 3% circuit breaker
    max_open_positions: int = int(os.getenv("MAX_OPEN_POSITIONS", "3"))  # Multi-asset basket: up to 3 concurrent positions
    portfolio_mode: str = os.getenv("PORTFOLIO_MODE", "multi")  # "single" (1 focused asset) | "multi" (basket across all)
    min_notional_usd: float = float(os.getenv("MIN_NOTIONAL_USD", "5.0"))  # Exchange minimum (5 USDT)
    max_system_exposure_pct: float = float(os.getenv("MAX_SYSTEM_EXPOSURE_PCT", "20.0"))  # Hard system cap: max 20% equity across ALL open trades!

    # Execution Costs
    fee_pct: float = float(os.getenv("FEE_PCT", "0.10"))  # 0.10% spot fee
    slippage_pct: float = float(os.getenv("SLIPPAGE_PCT", "0.05"))  # 0.05% slippage

    # Trailing Stop & Asymmetry Parameters
    initial_stop_atr_mult: float = float(os.getenv("STOP_ATR_MULT", "2.0"))  # 2x ATR initial stop
    breakeven_r_mult: float = float(os.getenv("BREAKEVEN_R_MULT", "1.5"))  # Move SL to BE at +1.5R
    trailing_atr_mult: float = float(os.getenv("TRAILING_ATR_MULT", "2.5"))  # 2.5x ATR trailing band

    # Brain / AI Provider
    llm_provider: str = os.getenv("LLM_PROVIDER", "mock")  # mock | deepseek | openai
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    llm_model: str = os.getenv("LLM_MODEL", "deepseek-chat")

    # Alerts & Telegram
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")
    min_alert_severity: str = os.getenv("MIN_ALERT_SEVERITY", "info")  # act | watch | info


settings = Settings()
