"""LIVE-TRADING GUARD.

Live execution is intentionally hard to enable. ALL of these must be true:
  1. .env has ALLOW_LIVE_TRADING=true
  2. process started with --i-understand-live
  3. the chain's private key is present in .env
Otherwise every live call raises LiveTradingRefused and the bot stays paper-only.

This mirrors what real practitioners do: paper-trade until the strategy proves
itself, and make flipping to live a conscious, explicit act.
"""
from __future__ import annotations

from ..config import Config
from ..log import logger


class LiveTradingRefused(Exception):
    pass


class LiveGuard:
    def __init__(self, config: Config, cli_flag: bool = False):
        self.env_enabled = bool(config.secrets.get("ALLOW_LIVE_TRADING"))
        self.cli_flag = cli_flag
        self.has_solana_key = bool(config.secrets.get("SOLANA_PRIVATE_KEY"))
        self.has_evm_key = bool(config.secrets.get("EVM_PRIVATE_KEY"))

    @property
    def enabled(self) -> bool:
        return self.env_enabled and self.cli_flag

    def assert_live(self, chain_family: str = "solana") -> None:
        if not self.env_enabled:
            raise LiveTradingRefused(
                "live trading refused: set ALLOW_LIVE_TRADING=true in .env")
        if not self.cli_flag:
            raise LiveTradingRefused(
                "live trading refused: start the bot with --i-understand-live")
        if chain_family == "solana" and not self.has_solana_key:
            raise LiveTradingRefused("live trading refused: no SOLANA_PRIVATE_KEY")
        if chain_family == "evm" and not self.has_evm_key:
            raise LiveTradingRefused("live trading refused: no EVM_PRIVATE_KEY")

    def status(self) -> dict:
        return {
            "env_allow_live": self.env_enabled,
            "cli_flag": self.cli_flag,
            "solana_key_present": self.has_solana_key,
            "evm_key_present": self.has_evm_key,
            "live_possible": self.enabled,
        }
