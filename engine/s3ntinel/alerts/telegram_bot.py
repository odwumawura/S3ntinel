from __future__ import annotations
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

# Add package root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from s3ntinel.api import _paper_portfolio, get_engine_state, save_engine_state
from s3ntinel.config import settings
from s3ntinel.core.collectors import collect_all_evidence
from s3ntinel.core.radar import classify_regime, compute_signals, find_contradictions
from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.modes.sniper.scanner import scan_onchain_token

journal = ExecutionJournal()


class InteractiveTelegramBot:
    """
    Two-Way Interactive Telegram Bot Command Desk.
    Uses Telegram getUpdates long-polling to run reliably from any environment.
    Handles: /start, /status, /radar, /pnl, /panic, /rearm, and raw contract address pastes.
    """

    def __init__(self, token: str | None = None, chat_id: str | None = None):
        self.token = token or settings.telegram_bot_token
        self.allowed_chat_id = str(chat_id or settings.telegram_chat_id).strip()
        self.offset = 0

    def _send(self, text: str, reply_markup: dict | None = None) -> bool:
        if not self.token or not self.allowed_chat_id:
            return False
        try:
            url = f"https://api.telegram.org/bot{self.token}/sendMessage"
            payload = {
                "chat_id": self.allowed_chat_id,
                "text": text,
                "parse_mode": "HTML",
            }
            if reply_markup:
                payload["reply_markup"] = json.dumps(reply_markup)
            data = urllib.parse.urlencode(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "s3ntinel/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            return bool(res.get("ok"))
        except Exception as e:
            print(f"[telegram_bot] Send error: {e}")
            return False

    def handle_command(self, text: str) -> None:
        cmd = text.strip().lower()

        # Command: /start
        if cmd == "/start" or cmd == "/help":
            msg = (
                "🛡️ <b>S3NTINEL TWO-WAY COMMAND DESK</b>\n\n"
                "Available Commands:\n"
                "• <b>/status</b> — Live engine posture, bankroll & open positions\n"
                "• <b>/radar</b> — Ingest 18 feeds & check active contradictions\n"
                "• <b>/pnl</b> — Journal performance, win rate & closed trades\n"
                "• <b>/panic</b> — Emergency kill-switch: park 100% in USDT\n"
                "• <b>/rearm</b> — Restore engine to active monitoring mode\n"
                "• <b>/tracked</b> — ⭐ Starred tokens &amp; their progress (2x/3x/…)\n\n"
                "💡 <i>Meme alerts carry ⭐ Star (track milestones) and ⏭ Skip (suppress) buttons.</i>\n"
                "💡 <i>Tip: Paste any Solana or EVM token address directly into this chat to run an instant Anti-Rug Audit!</i>"
            )
            self._send(msg)

        # Command: /status
        elif cmd == "/status":
            st = get_engine_state()
            active_pos = st.get("active_position")
            active_list = st.get("active_positions", [])
            pos_count = len(active_list) if active_list else (1 if active_pos else 0)

            try:
                _pf = _paper_portfolio(st)
                _bankroll = (
                    f"• <b>Paper cash:</b> ${_pf['cash_usd']:.2f} "
                    f"(${_pf['deployed_usd']:.2f} in open spot trades, "
                    f"equity ${_pf['equity_usd']:.2f})\n"
                )
            except Exception:
                _bankroll = f"• <b>Bankroll:</b> ${float(st.get('wallet_balance', 100.0) or 100.0):.2f}\n"
            msg = (
                "📊 <b>S3NTINEL ENGINE STATUS</b>\n\n"
                f"{_bankroll}"
                f"• <b>Kill-Switch:</b> {'🔴 ACTIVE (LOCKED IN USDT)' if st.get('kill_switch') else '🟢 ARMED (NORMAL)'}\n"
                f"• <b>Active Positions:</b> {pos_count} / {settings.max_open_positions} Slots\n"
                f"• <b>Risk Sizing:</b> {settings.risk_per_trade_pct}% per trade (1R)\n"
                f"• <b>Max Exposure Cap:</b> {settings.max_system_exposure_pct}%\n"
            )
            if active_pos:
                msg += (
                    f"\n<b>Active Holding:</b> {active_pos.get('symbol')} {active_pos.get('side')}\n"
                    f"• Entry: ${float(active_pos.get('entry_price', 0)):,.2f}\n"
                    f"• Trailing Stop: ${float(active_pos.get('current_stop', 0)):,.2f}\n"
                    f"• Position Size: ${float(active_pos.get('size_usd', 0)):.2f}"
                )
            self._send(msg)

        # Command: /radar
        elif cmd == "/radar":
            self._send("📡 Ingesting 18 multi-dimensional feeds...")
            try:
                evidence = collect_all_evidence()
                sig = compute_signals(evidence)
                regime = classify_regime(sig)
                contra = find_contradictions(evidence, sig)

                msg = (
                    "📡 <b>S3NTINEL 18-SOURCE RADAR BRIEFING</b>\n\n"
                    f"• <b>BTC Spot:</b> ${sig.get('price', 0):,.0f} ({sig.get('drawdown_pct', 0):+.1f}% from ATH)\n"
                    f"• <b>Regime:</b> <code>{regime.get('name', 'UNKNOWN').upper()}</code>\n"
                    f"• <b>200-Day MA:</b> ${sig.get('ma200', 0):,.0f} ({sig.get('above_200dma_pct', 0):+.1f}%)\n"
                    f"• <b>Fear & Greed:</b> {next((e.value for e in evidence if e.key == 'sentiment.fng'), 'N/A')}/100\n"
                    f"• <b>OKX Funding:</b> {next((e.display for e in evidence if e.key == 'derivative.funding'), 'N/A')}\n"
                    f"• <b>Hashrate:</b> {next((e.display for e in evidence if e.key == 'onchain.hashrate'), 'N/A')}\n"
                    f"• <b>US 10Y Yield:</b> {next((e.display for e in evidence if e.key == 'macro.ust10y'), 'N/A')}\n\n"
                    f"<b>Active Divergences:</b> {len(contra)} flags"
                )
                self._send(msg)
            except Exception as e:
                self._send(f"✗ Radar scan error: {e}")

        # Command: /pnl
        elif cmd == "/pnl":
            journal_path = settings.output_dir / "journal.jsonl"
            closed = []
            if journal_path.exists():
                with open(journal_path, "r", encoding="utf-8") as f:
                    for line in f:
                        if "POSITION_CLOSED" in line:
                            try:
                                closed.append(json.loads(line.strip())["data"])
                            except Exception:
                                pass

            total = len(closed)
            wins = sum(1 for t in closed if float(t.get("pnl_usd", 0)) > 0)
            losses = total - wins
            total_pnl = sum(float(t.get("pnl_usd", 0)) for t in closed)
            wr = (wins / total * 100.0) if total > 0 else 0.0

            msg = (
                "📈 <b>S3NTINEL AUDITED TRADE LEDGER</b>\n\n"
                f"• <b>Total Closed Trades:</b> {total}\n"
                f"• <b>Win Rate:</b> {wr:.1f}% ({wins}W / {losses}L)\n"
                f"• <b>Net Realized PnL:</b> ${total_pnl:+.2f}\n"
                f"• <b>Current Equity:</b> ${settings.initial_equity + total_pnl:.2f}\n\n"
                f"<i>All trade decisions logged in outputs/journal.jsonl</i>"
            )
            self._send(msg)

        # Command: /panic
        elif cmd == "/panic":
            st = get_engine_state()
            st["active_position"] = None
            st["active_positions"] = []
            st["pending_signal"] = None
            st["kill_switch"] = True
            save_engine_state(st)
            journal.log("EMERGENCY_KILL_SWITCH", {"source": "TELEGRAM_PANIC_COMMAND"})

            msg = (
                "🛑 <b>EMERGENCY KILL-SWITCH TRIGGERED FROM TELEGRAM</b>\n\n"
                "• All open bot orders have been canceled.\n"
                "• All open positions liquidated to USDT.\n"
                "• Capital is 100% safe in cash.\n"
                "• Send <b>/rearm</b> when ready to resume monitoring."
            )
            self._send(msg)

        # Command: /rearm
        elif cmd == "/rearm":
            st = get_engine_state()
            st["kill_switch"] = False
            save_engine_state(st)
            journal.log("ENGINE_REARMED", {"source": "TELEGRAM_REARM_COMMAND"})
            self._send("🟢 <b>S3NTINEL RE-ARMED</b>\nRisk gate restored to active monitoring posture.")

        # Command: /tracked — starred-token progress report
        elif cmd == "/tracked":
            try:
                import html as _html
                from s3ntinel.modes.sniper.tracking import (
                    STATE_SKIPPED,
                    STATE_STARRED,
                    get_meme_registry,
                )

                registry = get_meme_registry()
                starred = registry.list_by_state(STATE_STARRED)
                skipped = registry.list_by_state(STATE_SKIPPED)
                if starred:
                    lines = ["⭐ <b>STARRED TOKENS</b>"]
                    for rec in starred:
                        mult = rec.multiple()
                        mult_txt = f"{mult:.2f}x" if mult else "—"
                        hits = ", ".join(rec.milestones) or "none yet"
                        lines.append(
                            f"• <b>{_html.escape(rec.symbol or 'TOKEN')}</b> "
                            f"<code>{_html.escape(rec.address[:8])}…</code> — "
                            f"{mult_txt} · milestones: {_html.escape(hits)}"
                        )
                    msg = "\n".join(lines)
                else:
                    msg = "⭐ No starred tokens yet. Press <b>⭐ Star &amp; Track</b> on any meme alert card."
                msg += f"\n\n⏭ Skipped (suppressed): {len(skipped)}"
            except Exception as e:
                msg = f"✗ Tracking registry error: {e}"
            self._send(msg)

        # If user pasted a token address (Solana base58 ~32-44 chars or EVM 0x... 42 chars)
        elif re.match(r"^(0x[a-fA-F0-9]{40}|[1-9A-HJ-NP-Za-km-z]{32,44})$", text.strip()):
            addr = text.strip()
            self._send(f"🔍 <b>Running Pre-Flight Anti-Rug Audit on:</b> <code>{addr[:8]}...{addr[-6:]}</code>")
            try:
                rep = scan_onchain_token(addr)
                score_color = "🟢 SAFE" if rep.risk_score <= 25 else ("🟡 CAUTION" if rep.risk_score <= 50 else "🔴 DANGER")
                msg = (
                    f"🎯 <b>ON-CHAIN TOKEN AUDIT</b>\n\n"
                    f"• <b>Token:</b> {rep.name} (${rep.symbol})\n"
                    f"• <b>Chain:</b> {rep.chain.upper()} ({rep.dex_id.upper()})\n"
                    f"• <b>Price:</b> ${rep.price_usd:.8f}\n"
                    f"• <b>Liquidity:</b> ${rep.liquidity_usd:,.0f}\n"
                    f"• <b>24h Volume:</b> ${rep.volume_24h_usd:,.0f}\n"
                    f"• <b>Rug Score:</b> {rep.risk_score}/100 [{score_color}]\n"
                    f"• <b>Honeypot:</b> {'🔴 YES (CANNOT SELL)' if rep.is_honeypot else '🟢 NO (SELLABLE)'}\n"
                    f"• <b>Mint Authority:</b> {'🔴 ACTIVE' if rep.mint_authority else '🟢 RENOUNCED'}\n"
                    f"• <b>Freeze Authority:</b> {'🔴 ACTIVE' if rep.freeze_authority else '🟢 DISABLED'}\n"
                )
                if rep.red_flags:
                    msg += f"\n⚠️ <b>Red Flags:</b>\n- " + "\n- ".join(rep.red_flags[:2])

                # Register for the ⭐/⏭ lifecycle (worker stays silent on
                # re-sightings; buttons work immediately).
                buttons = []
                try:
                    from s3ntinel.modes.sniper.tracking import (
                        MemeTokenRecord,
                        get_meme_registry,
                        meme_callback_data,
                    )

                    registry = get_meme_registry()
                    if registry.get(addr) is None:
                        registry.upsert(MemeTokenRecord.create_from_report(rep), sync=True)
                    buttons = [[
                        {"text": "⭐ Star & Track", "callback_data": meme_callback_data("star", addr)},
                        {"text": "⏭ Skip", "callback_data": meme_callback_data("skip", addr)},
                    ]]
                except Exception:
                    buttons = []
                keyboard = {
                    "inline_keyboard": buttons + [
                        [{"text": f"🚀 Snipe $10 Into ${rep.symbol}", "url": f"https://s3ntinel.vercel.app/?snipe={addr}"}]
                    ]
                }
                self._send(msg, reply_markup=keyboard)
            except Exception as e:
                self._send(f"✗ Token audit failed: {e}")

    def poll_once(self) -> None:
        if not self.token:
            return
        try:
            url = f"https://api.telegram.org/bot{self.token}/getUpdates?offset={self.offset}&timeout=5"
            req = urllib.request.Request(url, headers={"User-Agent": "s3ntinel/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            for update in data.get("result", []):
                self.offset = update["update_id"] + 1

                # ⭐/⏭ button presses (shared handler with the 24/7 worker)
                callback = update.get("callback_query")
                if callback:
                    try:
                        from s3ntinel.alerts.dispatcher import AlertDispatcher
                        from s3ntinel.modes.sniper.tracking import (
                            get_meme_registry,
                            handle_meme_callback,
                        )

                        if getattr(self, "_dispatcher", None) is None:
                            self._dispatcher = AlertDispatcher()
                        if getattr(self, "_registry", None) is None:
                            self._registry = get_meme_registry()
                        handle_meme_callback(callback, self._registry, self._dispatcher)
                    except Exception as e:
                        print(f"[telegram_bot] callback error: {e}")
                    continue

                msg = update.get("message", {})
                chat_id = str(msg.get("chat", {}).get("id", ""))
                text = msg.get("text", "")

                # Only respond to authorized trader chat ID
                if self.allowed_chat_id and chat_id != self.allowed_chat_id:
                    continue

                if text:
                    self.handle_command(text)
        except Exception:
            pass


def start_telegram_listener(poll_interval_sec: int = 3):
    bot = InteractiveTelegramBot()
    if not bot.token:
        print("[telegram_bot] No TELEGRAM_BOT_TOKEN set in engine/.env. Listener exiting.")
        return

    print(f"[telegram_bot] Two-Way Telegram Command Desk is ACTIVE for Chat ID: {bot.allowed_chat_id}")
    while True:
        try:
            bot.poll_once()
        except Exception as e:
            print(f"[telegram_bot] Polling error: {e}")
        time.sleep(poll_interval_sec)


if __name__ == "__main__":
    start_telegram_listener()
