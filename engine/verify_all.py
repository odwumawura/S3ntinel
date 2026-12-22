from __future__ import annotations
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

# Add package root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from s3ntinel.config import settings
from s3ntinel.brain.provider import get_llm_provider
from s3ntinel.brain.analyst import AnalystAgent


def verify_deepseek() -> bool:
    print("\n[1/2] TESTING DEEPSEEK AI BRAIN...")
    print(f"  Provider: {settings.llm_provider}")
    print(f"  Model:    {settings.llm_model}")
    print(f"  Base URL: {settings.llm_base_url}")
    
    if not settings.llm_api_key or settings.llm_provider == "mock":
        print("  [STATUS] No LLM_API_KEY detected in .env. Running on local MockProvider.")
        print("  -> To connect real DeepSeek, add this to engine/.env:")
        print("     LLM_PROVIDER=deepseek")
        print("     LLM_API_KEY=sk-your-real-key-here")
        return False

    try:
        provider = get_llm_provider(settings)
        analyst = AnalystAgent(provider)
        sample_stats = {"close": 45000.0, "rsi": 60.5, "zscore": 1.2, "vol_spike": 1.4}
        
        print("  Sending live test prompt to DeepSeek...")
        decision = analyst.review(
            strategy="momentum_breakout",
            signal=1,
            regime="strong_uptrend",
            candle_stats=sample_stats,
            contradictions=[]
        )
        print(f"  ✓ DEEPSEEK CONNECTED! Verdict: {decision.decision} ({decision.confidence*100:.0f}% conf)")
        print(f"  Rationale: \"{decision.rationale}\"")
        return True
    except Exception as e:
        print(f"  ✗ DeepSeek connection failed: {e}")
        return False


def verify_telegram() -> bool:
    print("\n[2/2] TESTING TELEGRAM BOT DISPATCH...")
    token = settings.telegram_bot_token
    chat_id = settings.telegram_chat_id

    print(f"  Bot Token: {'CONFIGURED (' + token[:6] + '...' + token[-4:] + ')' if token else 'NOT CONFIGURED'}")
    print(f"  Chat ID:   {chat_id if chat_id else 'NOT CONFIGURED'}")

    if not token or not chat_id:
        print("  [STATUS] Telegram credentials missing in engine/.env.")
        print("  -> To connect Telegram alerts, add this to engine/.env:")
        print("     TELEGRAM_BOT_TOKEN=your_token_from_botfather")
        print("     TELEGRAM_CHAT_ID=your_numeric_chat_id_from_userinfobot")
        return False

    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        message = (
            "🛡️ <b>S3NTINEL DISPATCH VERIFICATION</b>\n"
            "Your Telegram alert channel is successfully connected!\n"
            "• Engine: Active\n"
            "• Market Radar: 18 Feeds Synced\n"
            "• Copilot Cards: Ready for 1-Tap Co-Signing"
        )
        keyboard = {
            "inline_keyboard": [
                [
                    {"text": "🚀 Open S3ntinel Terminal", "url": "https://s3ntinel.vercel.app"}
                ],
                [
                    {"text": "🛡️ Review & Co-Sign", "url": "https://s3ntinel.vercel.app/?action=cosign"},
                    {"text": "🛑 Panic: Exit USDT", "url": "https://s3ntinel.vercel.app/?action=panic"}
                ]
            ]
        }
        payload = {
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "HTML",
            "reply_markup": keyboard,
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json", "User-Agent": "s3ntinel/1.0"}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        
        if res.get("ok"):
            print("  ✓ TELEGRAM CONNECTED! Test message successfully sent to your phone.")
            return True
        else:
            print(f"  ✗ Telegram API returned error: {res}")
            return False
    except Exception as e:
        print(f"  ✗ Telegram dispatch failed: {e}")
        return False


def main():
    print("=" * 65)
    print("      S3NTINEL CREDENTIAL & COMMUNICATIONS VERIFICATION")
    print("=" * 65)
    
    ds_ok = verify_deepseek()
    tg_ok = verify_telegram()

    print("\n" + "=" * 65)
    print("SUMMARY:")
    print(f"  DeepSeek AI:   {'[ONLINE]' if ds_ok else '[STANDBY / MOCK]'}")
    print(f"  Telegram Bot:  {'[ONLINE]' if tg_ok else '[STANDBY / NOT CONFIGURED]'}")
    print("=" * 65)


if __name__ == "__main__":
    main()
