from __future__ import annotations
import html
import os
import time
import urllib.parse
from datetime import datetime, timezone
from s3ntinel.alerts.dispatcher import AlertDispatcher
from s3ntinel.config import settings
from s3ntinel.db.neon import get_neon_client
from s3ntinel.execution.mode import get_effective_mode
from s3ntinel.modes.sniper.hunter import hunt_safe_memecoins

DEFAULT_POLL_INTERVAL_SECONDS = 25
MIN_POLL_INTERVAL_SECONDS = 5
MAX_POLL_INTERVAL_SECONDS = 3600
MAX_SEEN_TOKENS = 500

# Live worker status for the render health endpoint (audit B5): the health
# payload is derived from this instead of a hardcoded "active".
_WORKER_STATUS: dict = {
    "status": "starting",
    "started_at": None,           # epoch float (loop entry; startup grace)
    "cycles_completed": 0,
    "last_cycle_at": None,        # epoch float
    "last_success_at": None,      # epoch float (last cycle that completed a hunt)
    "last_error": None,
}


def parse_poll_interval(raw: str | None) -> int:
    """Validated MEME_POLL_INTERVAL (audit B5): garbage/empty ⇒ default,
    clamped to [MIN, MAX] so 0 cannot busy-loop and a negative can never
    reach ``time.sleep``."""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = DEFAULT_POLL_INTERVAL_SECONDS
    return max(MIN_POLL_INTERVAL_SECONDS, min(MAX_POLL_INTERVAL_SECONDS, value))


def get_worker_status() -> dict:
    """Snapshot of loop liveness for health checks."""
    return dict(_WORKER_STATUS)


def _telegram_for_gem(gem, safety_pct: int, execution_mode: str) -> tuple[str, dict]:
    """Build the alert card from the audit's *actual* flags (audit B1/B3).

    Every untrusted DexScreener field is HTML-escaped before it enters a
    ``parse_mode=HTML`` message. In paper mode the card says so and does
    not pitch a real-money snipe.
    """
    name = html.escape(str(gem.name or "Unknown Token"))
    symbol = html.escape(str(gem.symbol or "MEME"))
    dex_id = html.escape(str(getattr(gem, "dex_id", None) or "unknown").upper())
    passed = [
        html.escape(flag) for flag in (getattr(gem, "green_flags", []) or [])[:3]
    ]
    checks_block = ""
    if passed:
        checks_block = "\n".join(f"✅ {flag}" for flag in passed) + "\n"
    mode_line = (
        "<b>Mode:</b> LIVE\n"
        if execution_mode == "live"
        else "<b>Mode:</b> PAPER — simulation only, no trade executed.\n"
    )
    tg_text = (
        f"🚀 <b>S3NTINEL MEME RADAR: GEM DISCOVERED</b>\n\n"
        f"<b>Token:</b> {name} (<code>${symbol}</code>)\n"
        f"<b>Safety Score:</b> 🟢 <b>{safety_pct}% SAFE</b>\n"
        f"<b>Liquidity:</b> ${float(gem.liquidity_usd):,.2f} USD\n"
        f"<b>24h Volume:</b> ${float(gem.volume_24h_usd):,.2f}\n"
        f"<b>DEX:</b> {dex_id}\n"
        f"{mode_line}"
        f"{checks_block}"
        f"<i>Anti-Rug audit passed the checks above (see flags) — always verify before signing anything.</i>"
    )
    token_param = urllib.parse.quote(str(gem.address), safe="")
    # Button captions are plain text (not HTML) in the Telegram API.
    plain_symbol = str(gem.symbol or "TOKEN")[:32]
    if execution_mode == "live":
        snipe_label = f"⚡ Snipe $10 Into ${plain_symbol}"
    else:
        snipe_label = f"🧪 Inspect ${plain_symbol} in Paper Sniper"
    keyboard = {
        "inline_keyboard": [
            [
                {"text": snipe_label, "url": f"https://s3ntinel.vercel.app/?tab=sniper&token={token_param}"}
            ],
            [
                {"text": "📈 DexScreener Live Chart", "url": f"https://dexscreener.com/solana/{token_param}"}
            ]
        ]
    }
    return tg_text, keyboard


def run_continuous_meme_worker(poll_interval_seconds: int = DEFAULT_POLL_INTERVAL_SECONDS):
    """
    Continuous 24/7 background meme coin hunter daemon.
    Designed for cloud worker platforms (Koyeb, Raspberry Pi, VPS).
    Monitors DexScreener every 20-30 seconds, runs pre-flight Anti-Rug audits,
    persists records to Neon DB, and alerts Telegram for high-safety gems.
    """
    poll_interval_seconds = parse_poll_interval(str(poll_interval_seconds))
    print("=" * 65)
    print("   S3NTINEL 24/7 CONTINUOUS MEME SURVEILLANCE WORKER")
    print(f"   Poll Interval: {poll_interval_seconds}s | Target: Solana DEX / Pump.fun")
    print("=" * 65)

    dispatcher = AlertDispatcher()
    neon = get_neon_client()
    # Ordered set (dict keys): eviction drops the *oldest* entries (audit B2).
    seen_tokens: dict[str, None] = {}
    cycle_count = 0

    _WORKER_STATUS.update({"status": "running", "started_at": time.time(), "last_error": None})

    while True:
        cycle_count += 1
        now_epoch = time.time()
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        _WORKER_STATUS["last_cycle_at"] = now_epoch

        try:
            execution_mode = get_effective_mode()
            # Hunt safe tokens scoring <= 25 risk (>= 75% Safety)
            gems = hunt_safe_memecoins(min_liquidity_usd=10_000.0, max_risk_score=25, max_results=3)
            _WORKER_STATUS["last_success_at"] = time.time()
            _WORKER_STATUS["last_error"] = None

            for gem in gems:
                address = str(getattr(gem, "address", "") or "")
                if not address or address in seen_tokens:
                    continue

                try:
                    safety_pct = max(0, min(100, 100 - int(gem.risk_score)))
                    print(f"[worker alert] [{now_str}] Verified Gem Discovered: {gem.name} (${gem.symbol}) — Safety: {safety_pct}%")

                    # 1. Persist to Neon PostgreSQL (checked, audit B2)
                    persisted = True
                    if neon.is_configured:
                        persisted = bool(neon.record_token_audit(
                            address=address,
                            symbol=gem.symbol,
                            name=gem.name,
                            chain=gem.chain,
                            dex_id=gem.dex_id,
                            price_usd=gem.price_usd,
                            liquidity_usd=gem.liquidity_usd,
                            volume_24h_usd=gem.volume_24h_usd,
                            risk_score=gem.risk_score,
                            risk_level=gem.risk_level,
                            is_honeypot=gem.is_honeypot,
                            audit_details=gem.to_dict(),
                            execution_mode=execution_mode,
                        ))

                    # 2. Dispatch Telegram Co-Pilot Card (checked, audit B2)
                    alerted = True
                    if settings.telegram_bot_token and settings.telegram_chat_id:
                        tg_text, keyboard = _telegram_for_gem(gem, safety_pct, execution_mode)
                        alerted = bool(dispatcher.send_telegram(tg_text, reply_markup=keyboard))

                    if persisted and alerted:
                        # Only now is the gem done: a failed persist/alert is
                        # retried next cycle instead of being lost forever.
                        seen_tokens[address] = None
                        while len(seen_tokens) > MAX_SEEN_TOKENS:
                            seen_tokens.pop(next(iter(seen_tokens)))
                    else:
                        print(f"[worker retry] {address}: persisted={persisted} alerted={alerted} — will retry next cycle.")
                except Exception as gem_err:
                    # One bad gem must not abort the rest of the cycle, and
                    # it is not marked seen (audit B2/B9).
                    print(f"[worker error] gem {address}: {gem_err}")
                    continue

            if cycle_count % 20 == 0:
                print(f"[worker status] [{now_str}] Cycle #{cycle_count} healthy. Active tracking: {len(seen_tokens)} audited tokens.")

        except Exception as e:
            _WORKER_STATUS["last_error"] = str(e)
            print(f"[worker error] Loop exception: {e}")

        _WORKER_STATUS["cycles_completed"] = cycle_count
        time.sleep(poll_interval_seconds)


if __name__ == "__main__":
    interval = parse_poll_interval(os.getenv("MEME_POLL_INTERVAL"))
    run_continuous_meme_worker(poll_interval_seconds=interval)
