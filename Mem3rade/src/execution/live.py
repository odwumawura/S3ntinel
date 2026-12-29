"""LIVE EXECUTION SCAFFOLD — deliberately incomplete until you flip the guard.

Solana: Jupiter v6 swap API (quote -> swap transaction -> sign & submit).
EVM:    router swap via raw contract call (needs web3 / foundry cast; stubbed).

Everything here raises LiveTradingRefused unless LiveGuard.assert_live passes.
Nothing in this file executes a real transaction in paper mode.
"""
from __future__ import annotations

from typing import Dict, Optional

from ..config import Config
from ..log import logger
from ..models import Chain, TokenCandidate
from .guard import LiveGuard, LiveTradingRefused

SOL = "So11111111111111111111111111111111111111112"
JUP_QUOTE = "https://quote-api.jup.ag/v6/quote"
JUP_SWAP = "https://quote-api.jup.ag/v6/swap"
LAMPORTS_PER_SOL = 1_000_000_000


class LiveExecutor:
    def __init__(self, config: Config, guard: LiveGuard):
        self.config = config
        self.guard = guard

    # ------------------------------------------------------------------ #
    def buy_solana(self, c: TokenCandidate, size_usd: float) -> Dict:
        """SOL -> token swap via Jupiter. Returns tx signature when live."""
        self.guard.assert_live("solana")   # raises if not allowed
        import requests
        sol_price = self._sol_price_usd()
        if not sol_price:
            raise LiveTradingRefused("could not fetch SOL price")
        amount_lamports = int(size_usd / sol_price * LAMPORTS_PER_SOL)
        r = requests.post(JUP_SWAP, json={
            "quoteResponse": requests.get(JUP_QUOTE, params={
                "inputMint": SOL, "outputMint": c.address,
                "amount": amount_lamports, "slippageBps": 150}, timeout=20).json(),
            "userPublicKey": self._solana_pubkey(),
            "wrapAndUnwrapSol": True,
        }, timeout=20)
        r.raise_for_status()
        swap_tx = r.json().get("swapTransaction")
        # TODO (live): sign swap_tx with SOLANA_PRIVATE_KEY (sellPy / soldana-py)
        # and submit via SOLANA_RPC_URL sendTransaction. Return the signature.
        raise NotImplementedError(
            "live signing not implemented — scaffold only; keep paper mode")

    def sell_solana(self, mint: str, amount_raw: int) -> Dict:
        self.guard.assert_live("solana")
        # TODO (live): token -> SOL swap, same flow as buy_solana reversed.
        raise NotImplementedError("live signing not implemented — scaffold only")

    def buy_evm(self, chain: Chain, c: TokenCandidate, size_usd: float) -> Dict:
        self.guard.assert_live("evm")
        # TODO (live): web3.py -> router contract (Uniswap/V2-style per chain),
        # build approve + swapExactETHForTokens (base/eth) or PancakeSwap on BSC.
        raise NotImplementedError("live EVM execution not implemented — scaffold only")

    def sell_evm(self, chain: Chain, token: str, amount_raw: int) -> Dict:
        self.guard.assert_live("evm")
        raise NotImplementedError("live EVM execution not implemented — scaffold only")

    # ------------------------------------------------------------------ #
    def _solana_pubkey(self) -> str:
        # derived from SOLANA_PRIVATE_KEY when live tooling is added
        raise NotImplementedError("key derivation lands with the live tooling")

    def _sol_price_usd(self) -> Optional[float]:
        try:
            import requests
            r = requests.get(
                "https://api.dexscreener.com/latest/dex/tokens/" + SOL, timeout=10)
            pairs = r.json().get("pairs") or []
            for p in pairs:
                if p.get("priceUsd"):
                    return float(p["priceUsd"])
        except Exception:
            pass
        return None
