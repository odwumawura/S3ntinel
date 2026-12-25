from __future__ import annotations
import os
import time
from datetime import datetime, timezone
from s3ntinel.alerts.dispatcher import AlertDispatcher
from s3ntinel.config import settings
from s3ntinel.db.neon import get_neon_client
from s3ntinel.modes.sniper.hunter import hunt_safe_memecoins


def run_continuous_meme_worker(poll_interval_seconds: int = 25):
    """
    Continuous 24/7 background meme coin hunter daemon.
    Designed for cloud worker platforms (Koyeb, Raspberry Pi, VPS).
    Monitors DexScreener every 20-30 seconds, runs pre-flight Anti-Rug audits,
    persists records to Neon DB, and alerts Telegram for high-safety gems.
    """
    print("=" * 65)
    print("   S3NTINEL 24/7 CONTINUOUS MEME SURVEILLANCE WORKER")
    print(f"   Poll Interval: {poll_interval_seconds}s | Target: Solana DEX / Pump.fun")
    print("=" * 65)

    dispatcher = AlertDispatcher()
    neon = get_neon_client()
    seen_tokens: set[str] = set()
    cycle_count = 0

    while True:
        cycle_count += 1
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        try:
            # Hunt safe tokens scoring <= 25 risk (>= 75% Safety)
            gems = hunt_safe_memecoins(min_liquidity_usd=10_000.0, max_risk_score=25, max_results=3)

            for gem in gems:
                if gem.address in seen_tokens:
                    continue

                seen_tokens.add(gem.address)
                safety_pct = max(0, min(100, 100 - gem.risk_score))

                print(f"[worker alert] [{now_str}] Verified Gem Discovered: {gem.name} (${gem.symbol}) — Safety: {safety_pct}%")

                # 1. Persist to Neon PostgreSQL
                if neon.is_configured:
                    neon.record_token_audit(
                        address=gem.address,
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
                    )

                # 2. Dispatch Telegram Co-Pilot Card
                if settings.telegram_bot_token and settings.telegram_chat_id:
                    tg_text = (
                        f"🚀 <b>S3NTINEL MEME RADAR: GEM DISCOVERED</b>\n\n"
                        f"<b>Token:</b> {gem.name} (<code>${gem.symbol}</code>)\n"
                        f"<b>Safety Score:</b> 🟢 <b>{safety_pct}% SAFE</b>\n"
                        f"<b>Liquidity:</b> ${gem.liquidity_usd:,.2f} USD\n"
                        f"<b>24h Volume:</b> ${gem.volume_24h_usd:,.2f}\n"
                        f"<b>Price:</b> ${gem.price_usd:.8f}\n"
                        f"<b>DEX:</b> {gem.dex_id.upper()}\n\n"
                        f"<i>Anti-Rug Passed: Freeze renounced, mint disabled, LP healthy</i>"
                    )
                    keyboard = {
                        "inline_keyboard": [
                            [
                                {"text": f"⚡ Snipe $10 Into ${gem.symbol}", "url": f"https://s3ntinel.vercel.app/?tab=sniper&token={gem.address}"}
                            ],
                            [
                                {"text": "📈 DexScreener Live Chart", "url": f"https://dexscreener.com/solana/{gem.address}"}
                            ]
                        ]
                    }
                    dispatcher.send_telegram(tg_text, reply_markup=keyboard)

            if cycle_count % 20 == 0:
                print(f"[worker status] [{now_str}] Cycle #{cycle_count} healthy. Active tracking: {len(seen_tokens)} audited tokens.")

            # Keep cache from growing unboundedly
            if len(seen_tokens) > 200:
                seen_tokens = set(list(seen_tokens)[-100:])

        except Exception as e:
            print(f"[worker error] Loop exception: {e}")

        time.sleep(poll_interval_seconds)


if __name__ == "__main__":
    interval = int(os.getenv("MEME_POLL_INTERVAL", "25"))
    run_continuous_meme_worker(poll_interval_seconds=interval)
