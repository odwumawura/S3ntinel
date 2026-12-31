"""Configuration loading: merges config.yaml with .env and CLI overrides.

Secrets live in `.env`; tunables live in `config.yaml`. The Config object is
imported everywhere else so the rest of the code never touches env vars directly.
"""
from __future__ import annotations

import os
from typing import Any, Dict

import yaml
from dotenv import load_dotenv

from .log import logger

_ROOT = os.path.dirname(os.path.dirname(__file__))


def _deep_merge(base: Dict, override: Dict) -> Dict:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class Config:
    def __init__(self, yaml_path: str = None, env_path: str = None):
        # override=True: keys present in .env WIN over stale os.environ
        # placeholders. Without this, the empty-string values that ship in
        # .env poison os.environ at first load and later saves via the
        # dashboard/hot-reload are silently ignored (file says X, environ
        # still says ""). Keys NOT present in .env keep their process-env
        # values, so explicit exports still work.
        load_dotenv(env_path or os.path.join(_ROOT, ".env"), override=True)
        yaml_path = yaml_path or os.path.join(_ROOT, "config.yaml")
        with open(yaml_path, "r") as f:
            self.yaml: Dict[str, Any] = yaml.safe_load(f) or {}

        # Secrets / external keys (read from env, never from yaml)
        self.secrets: Dict[str, str] = {
            "DEEPSEEK_API_KEY": os.environ.get("DEEPSEEK_API_KEY", ""),
            "DEEPSEEK_BASE_URL": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            "DEEPSEEK_MODEL": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
            "BIRDEYE_API_KEY": os.environ.get("BIRDEYE_API_KEY", ""),
            "HELIUS_API_KEY": os.environ.get("HELIUS_API_KEY", ""),
            "HELIUS_RPC_URL": os.environ.get("HELIUS_RPC_URL", ""),
            "GMGN_API_KEY": os.environ.get("GMGN_API_KEY", ""),
            "RUGCHECK_API_KEY": os.environ.get("RUGCHECK_API_KEY", ""),
            "FLUX_RPC_URL": os.environ.get("FLUX_RPC_URL", ""),
            "TELEGRAM_BOT_TOKEN": os.environ.get("TELEGRAM_BOT_TOKEN", ""),
            "TELEGRAM_CHAT_ID": os.environ.get("TELEGRAM_CHAT_ID", ""),
            "GITHUB_PAT": os.environ.get("GITHUB_PAT", ""),
            "GITHUB_REPO": os.environ.get("GITHUB_REPO", ""),
            "GITHUB2_PAT": os.environ.get("GITHUB2_PAT", ""),
            "GITHUB2_REPO": os.environ.get("GITHUB2_REPO", ""),
            "TURSO_DATABASE_URL": os.environ.get("TURSO_DATABASE_URL", ""),
            "TURSO_AUTH_TOKEN": os.environ.get("TURSO_AUTH_TOKEN", ""),
            "CRON_SECRET": os.environ.get("CRON_SECRET", ""),
            "BOT_ENTRY_MODE": os.environ.get("BOT_ENTRY_MODE", ""),
            "BOT_COPILOT_WAIT_SECONDS": os.environ.get("BOT_COPILOT_WAIT_SECONDS", ""),
            "ALLOW_LIVE_TRADING": os.environ.get("ALLOW_LIVE_TRADING", "false").lower() == "true",
            "SOLANA_PRIVATE_KEY": os.environ.get("SOLANA_PRIVATE_KEY", ""),
            "EVM_PRIVATE_KEY": os.environ.get("EVM_PRIVATE_KEY", ""),
            "SOLANA_RPC_URL": os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com"),
        }

    def get(self, *keys, default=None):
        node = self.yaml
        for k in keys:
            if not isinstance(node, dict) or k not in node:
                return default
            node = node[k]
        return node

    def as_dict(self) -> Dict[str, Any]:
        return self.yaml

    @property
    def chains(self):
        from .models import Chain
        return [Chain.from_str(c) for c in self.get("bot", "chains", default=["solana"])]

    def override(self, patch: Dict[str, Any]) -> None:
        self.yaml = _deep_merge(self.yaml, patch)


# Module-level singleton (imported by other modules)
_cfg = None


_ASK_VALUES = {"ask", "askfirst", "copilot", "confirm"}
_AUTO_VALUES = {"", "auto", "autopilot", "handsfree", "autonomous"}


def normalize_entry_mode(raw: str) -> str:
    """Canonical entry-mode resolver — THE single copy (engine, dashboard
    and api all call this). Returns "auto" (Hands-Free) or "ask"
    (Ask First). Unknown values FAIL CLOSED to "ask": a typo makes the bot
    ASK, never silently trade. Exits are machine-enforced in both modes."""
    raw = (raw or "").strip().lower()
    if raw in _AUTO_VALUES:
        return "auto"
    if raw in _ASK_VALUES:
        return "ask"
    if raw:
        logger.warning("unknown BOT_ENTRY_MODE=%r — failing CLOSED to 'ask'",
                       raw[:32])
    return "ask"


def load_config(yaml_path: str = None, env_path: str = None) -> Config:
    global _cfg
    _cfg = Config(yaml_path, env_path)
    # TRIAL LEDGER profile (docs/IMPROVEMENTS.md live-trial plan): the trial
    # Vercel project sets BOT_TRIAL_MODE=1 + TRIAL_* env vars — same repo,
    # same Turso DB, but a $100 micro-bankroll with concentrated sizing and
    # (optionally) stricter safety checks. The control instance never sets
    # these and keeps its exact behavior.
    import os as _os
    if _os.environ.get("BOT_TRIAL_MODE", "").strip() == "1":
        from .db import active_mode
        trial_patch: Dict[str, Any] = {"risk": {}, "safety": {}}
        r = trial_patch["risk"]
        r["mode"] = "paper"                       # trial is ALWAYS paper until
                                                  # ALLOW_LIVE_TRADING flow
        if _os.environ.get("TRIAL_STARTING_BANKROLL"):
            r["starting_bankroll_usd"] = float(
                _os.environ["TRIAL_STARTING_BANKROLL"])
        if _os.environ.get("TRIAL_RISK_PER_TRADE_PCT"):
            r["risk_per_trade_pct"] = float(
                _os.environ["TRIAL_RISK_PER_TRADE_PCT"])
        if _os.environ.get("TRIAL_MAX_POSITION_PCT"):
            r["max_position_pct"] = float(
                _os.environ["TRIAL_MAX_POSITION_PCT"])
        if _os.environ.get("TRIAL_MAX_OPEN_POSITIONS"):
            r["max_open_positions"] = int(
                _os.environ["TRIAL_MAX_OPEN_POSITIONS"])
        if _os.environ.get("TRIAL_STRICT_CHECKS", "").strip() == "1":
            # S3ntinel law: unverified means blocked at every gate
            trial_patch["safety"]["require_sell_route"] = "block"
        _cfg.override(trial_patch)
        logger.info("TRIAL ledger profile active (mode=%s)", active_mode())
    logger.debug("config loaded: chains=%s mode=%s",
                 _cfg.get("bot", "chains"), _cfg.get("risk", "mode"))
    return _cfg


def cfg() -> Config:
    if _cfg is None:
        return load_config()
    return _cfg
