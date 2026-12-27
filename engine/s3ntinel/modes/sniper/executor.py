from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import os
from s3ntinel.config import settings
from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.modes.sniper.scanner import TokenAuditReport, scan_onchain_token

journal = ExecutionJournal()


@dataclass
class MoonbagPosition:
    token_address: str
    name: str
    symbol: str
    entry_price_usd: float
    current_price_usd: float
    initial_amount_usd: float
    tokens_total: float
    tokens_remaining: float
    capital_recovered: bool
    highest_price_usd: float
    trailing_stop_usd: float
    entry_time: str
    status: str  # ACTIVE | FREE_MOONBAG | CLOSED
    recovered_usd: float = 0.0  # actual haircut proceeds banked at the 2x sale (M3)

    def to_dict(self):
        return asdict(self)


class MoonbagSniperExecutor:
    """
    Quarantined on-chain DEX sniper executor.
    Enforces S3ntinel's Moonbag Exit Law:
    1. At +100% gain (2x): Sells 50% to extract 100% of initial capital.
    2. Remaining 50% trails with a 20% trailing stop.
    3. Emergency rug-dump stop at -25%.
    """

    def __init__(self, max_micro_risk_usd: float = 10.0, default_slippage_pct: float | None = None, default_fee_pct: float | None = None):
        self.max_micro_risk_usd = max_micro_risk_usd
        # Paper haircut assumptions (M3): conservative slippage + fee so
        # paper fills approximate real DEX execution, not screen quotes.
        # Env overrides: MEME_PAPER_SLIPPAGE_PCT (default 2.5), MEME_PAPER_FEE_PCT (default 1.0).
        self.default_slippage_pct = float(os.getenv("MEME_PAPER_SLIPPAGE_PCT", "2.5")) if default_slippage_pct is None else default_slippage_pct
        self.default_fee_pct = float(os.getenv("MEME_PAPER_FEE_PCT", "1.0")) if default_fee_pct is None else default_fee_pct

    def prepare_snipe(self, token_address: str, amount_usd: float) -> dict:
        """Runs security pre-flight check and prepares execution payload."""
        # 1. Quarantined budget check
        allocated_usd = min(amount_usd, self.max_micro_risk_usd)

        # 2. Run Anti-Rug pre-flight audit
        report = scan_onchain_token(token_address)

        # Block if critical honeypot
        if report.is_honeypot or report.risk_score >= 80:
            return {
                "approved": False,
                "reason": f"DEX Snipe BLOCKED: High Rug Risk Score ({report.risk_score}/100). Honeypot or active freeze authority detected.",
                "report": report.to_dict(),
            }

        # Calculate estimated tokens at the effective (haircut) entry price:
        # paper fills must approximate real DEX execution, not screen quotes.
        price = max(report.price_usd, 1e-12)
        effective_price = price * (1.0 + self.default_slippage_pct / 100.0)
        est_tokens = (allocated_usd * (1.0 - self.default_fee_pct / 100.0)) / effective_price

        return {
            "approved": True,
            "token_address": report.address,
            "name": report.name,
            "symbol": report.symbol,
            "price_usd": price,
            "amount_usd": allocated_usd,
            "estimated_tokens": est_tokens,
            "dex_id": report.dex_id,
            "slippage_pct": self.default_slippage_pct,
            "fee_pct": self.default_fee_pct,
            "effective_entry_price_usd": effective_price,
            "report": report.to_dict(),
        }

    def execute_snipe(self, prep_result: dict) -> MoonbagPosition:
        """Enters quarantined meme play and establishes moonbag rules."""
        if not prep_result.get("approved"):
            raise ValueError(f"Cannot execute unapproved snipe: {prep_result.get('reason')}")

        p = prep_result
        price = p.get("effective_entry_price_usd", p["price_usd"])
        initial_stop = price * 0.75  # -25% hard rug-dump exit

        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        pos = MoonbagPosition(
            token_address=p["token_address"],
            name=p["name"],
            symbol=p["symbol"],
            entry_price_usd=price,
            current_price_usd=price,
            initial_amount_usd=p["amount_usd"],
            tokens_total=p["estimated_tokens"],
            tokens_remaining=p["estimated_tokens"],
            capital_recovered=False,
            highest_price_usd=price,
            trailing_stop_usd=initial_stop,
            entry_time=now_str,
            status="ACTIVE",
        )

        journal.log("MEME_SNIPE_ENTERED", {
            "token": pos.symbol,
            "address": pos.token_address,
            "size_usd": pos.initial_amount_usd,
            "entry_price": pos.entry_price_usd,
            "hard_stop": pos.trailing_stop_usd,
            "law": "Sell 50% at 2x (+100%), trail remaining with 20% band",
            "paper_slippage_pct": self.default_slippage_pct,
            "paper_fee_pct": self.default_fee_pct,
            "time": now_str,
        })
        return pos

    def update_moonbag(self, pos: MoonbagPosition, current_price_usd: float) -> tuple[MoonbagPosition, dict | None]:
        """
        Evaluates current price against S3ntinel Moonbag Exit Law:
        - If 2x reached and capital not yet recovered: Sell 50% -> capital safe!
        - If trailing stop breached: Sell remaining tokens and close.
        """
        pos.current_price_usd = current_price_usd
        pos.highest_price_usd = max(pos.highest_price_usd, current_price_usd)
        event = None

        # Level 1: The 2x Capital Extraction Law (once only).
        # Proceeds are haircut by paper slippage+fees (M3): at exactly 2x the
        # banked cash is slightly UNDER the initial amount, and the position
        # is only labelled capital-recovered when proceeds actually cover it.
        if (
            not pos.capital_recovered
            and pos.tokens_remaining >= pos.tokens_total * 0.999
            and current_price_usd >= pos.entry_price_usd * 2.0
        ):
            sold_tokens = pos.tokens_total * 0.5
            pos.tokens_remaining -= sold_tokens
            haircut = (1.0 - self.default_slippage_pct / 100.0) * (1.0 - self.default_fee_pct / 100.0)
            proceeds = sold_tokens * current_price_usd * haircut
            pos.recovered_usd = proceeds
            pos.capital_recovered = proceeds >= pos.initial_amount_usd
            if pos.capital_recovered:
                pos.status = "FREE_MOONBAG"
                # Set trailing stop at entry price so remaining bag cannot lose money
                pos.trailing_stop_usd = pos.entry_price_usd

            event = {
                "action": "CAPITAL_RECOVERED_AT_2X",
                "message": f"2x Hit! Sold 50% of {pos.symbol}. Recovered ${proceeds:.2f} after paper slippage/fees (initial ${pos.initial_amount_usd:.2f}). Remaining {pos.tokens_remaining:,.0f} tokens now trail the Moonbag stop.",
                "recovered_usd": round(proceeds, 2),
                "capital_fully_recovered": pos.capital_recovered,
            }
            journal.log("MOONBAG_CAPITAL_RECOVERED", event)

        # Level 2: Trailing Stop Ratchet for Moonbag (20% below highest price reached)
        if pos.capital_recovered:
            trailing_level = pos.highest_price_usd * 0.80
            pos.trailing_stop_usd = max(pos.trailing_stop_usd, trailing_level)

        # Level 3: Stop Breach Check
        if current_price_usd <= pos.trailing_stop_usd:
            pos.status = "CLOSED"
            haircut = (1.0 - self.default_slippage_pct / 100.0) * (1.0 - self.default_fee_pct / 100.0)
            remaining_val = pos.tokens_remaining * current_price_usd * haircut
            total_realized_usd = pos.recovered_usd + remaining_val
            net_profit_usd = total_realized_usd - pos.initial_amount_usd

            event = {
                "action": "MOONBAG_EXITED",
                "message": f"Trailing stop triggered for {pos.symbol} @ ${current_price_usd:.8f}. Net profit: ${net_profit_usd:+.2f}",
                "net_profit_usd": net_profit_usd,
            }
            journal.log("MOONBAG_EXITED", event)

        return pos, event
