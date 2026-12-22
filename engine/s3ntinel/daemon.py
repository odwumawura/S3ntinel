from __future__ import annotations
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Add package root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from s3ntinel.alerts.dispatcher import AlertDispatcher
from s3ntinel.api import get_engine_state, save_engine_state
from s3ntinel.brain.analyst import AnalystAgent
from s3ntinel.brain.provider import get_llm_provider
from s3ntinel.config import settings
from s3ntinel.core.collectors import collect_all_evidence
from s3ntinel.core.market_data import get_market_candles
from s3ntinel.core.radar import classify_regime, compute_signals, find_contradictions
from s3ntinel.core.scanner import WatchlistScanner
from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.risk.manager import RiskManager
from s3ntinel.strategies.breakout import MomentumBreakout

journal = ExecutionJournal()
risk_manager = RiskManager(settings)
dispatcher = AlertDispatcher(settings)
provider = get_llm_provider(settings)
analyst = AnalystAgent(provider)
scanner = WatchlistScanner(settings)
strategy = MomentumBreakout(lookback=20, volume_threshold=1.2, spot_only=settings.spot_only)


def run_daemon_tick(auto_exec: bool = False) -> None:
    now_utc = datetime.now(timezone.utc)
    now_str = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"\n[daemon] === TICK @ {now_str} ===")

    st = get_engine_state()
    if st.get("kill_switch", False):
        print("[daemon] Kill-switch active. Skipping strategy evaluation.")
        return

    # Ingest 18 sources and detect contradictions
    try:
        evidence = collect_all_evidence()
        sig = compute_signals(evidence)
        regime = classify_regime(sig)
        contradictions = find_contradictions(evidence, sig)
    except Exception as e:
        print(f"[daemon] Radar collection error: {e}")
        evidence, sig, regime, contradictions = [], {}, {"name": "unknown"}, []

    # Support Multi-Asset Portfolio Basket (active_positions list)
    active_positions: list[dict] = st.get("active_positions", [])
    if st.get("active_position") and not any(p.get("symbol") == st["active_position"].get("symbol") for p in active_positions):
        active_positions.append(st["active_position"])

    # -----------------------------------------------------------------
    # 1. Active Position Management for ALL Open Coins in the Basket
    # -----------------------------------------------------------------
    surviving_positions = []
    for pos in active_positions:
        sym = pos.get("symbol", settings.symbol)
        try:
            df = get_market_candles(symbol=sym, timeframe=settings.timeframe, limit=50)
            cur_row = df.iloc[-1]
            close_p = float(cur_row["close"])
            atr_val = float(cur_row.get("atr", close_p * 0.015))
        except Exception as e:
            print(f"[daemon] Could not update {sym}: {e}")
            surviving_positions.append(pos)
            continue

        side = 1 if pos.get("side") == "LONG" else -1
        current_stop = float(pos["current_stop"])
        entry_price = float(pos["entry_price"])
        stopped_out = False
        exit_p = 0.0

        if side > 0 and float(cur_row["low"]) <= current_stop:
            stopped_out = True
            exit_p = current_stop * (1.0 - settings.slippage_pct / 100.0)
        elif side < 0 and float(cur_row["high"]) >= current_stop:
            stopped_out = True
            exit_p = current_stop * (1.0 + settings.slippage_pct / 100.0)

        if stopped_out:
            qty = float(pos["size_usd"])
            fee_rate = settings.fee_pct / 100.0
            gross_pnl = ((exit_p - entry_price) / entry_price * qty) if side > 0 else ((entry_price - exit_p) / entry_price * qty)
            net_pnl = gross_pnl - (qty * fee_rate * 2.0)
            pnl_r = net_pnl / float(pos.get("risk_usd", 1.0))

            st["wallet_balance"] = round(st.get("wallet_balance", 100.0) + net_pnl, 2)
            journal.log("POSITION_CLOSED", {
                "symbol": sym,
                "side": pos.get("side"),
                "entry_price": entry_price,
                "exit_price": exit_p,
                "pnl_usd": round(net_pnl, 2),
                "pnl_r": round(pnl_r, 2),
                "exit_reason": "trailing_stop" if pnl_r > 0 else "stop_loss",
                "time": now_str,
            })
            print(f"[daemon] {sym} stopped out @ ${exit_p:,.2f}. PnL: ${net_pnl:+.2f} ({pnl_r:+.2f}R)")
        else:
            # Trailing stop update
            new_stop = risk_manager.update_trailing_stop(
                entry_price=entry_price,
                current_price=close_p,
                current_stop=current_stop,
                atr=atr_val,
                signal=side,
            )
            if new_stop != current_stop:
                pos["current_stop"] = new_stop
                journal.log("TRAILING_STOP_RATCHET", {
                    "symbol": sym,
                    "old_stop": round(current_stop, 2),
                    "new_stop": round(new_stop, 2),
                    "current_price": round(close_p, 2),
                })
                print(f"[daemon] {sym} trailing stop ratcheted: ${current_stop:,.2f} -> ${new_stop:,.2f}")
            surviving_positions.append(pos)

    st["active_positions"] = surviving_positions
    st["active_position"] = surviving_positions[0] if surviving_positions else None
    save_engine_state(st)

    # -----------------------------------------------------------------
    # 2. Check for New Breakout Triggers Across the Watchlist Basket
    # -----------------------------------------------------------------
    current_exposure = sum(float(p.get("size_usd", 0.0)) for p in surviving_positions)
    open_symbols = {p.get("symbol") for p in surviving_positions}

    if len(surviving_positions) < settings.max_open_positions and st.get("pending_signal") is None:
        print(f"[daemon] Scanning watchlist {settings.watchlist} (Active: {len(surviving_positions)}/{settings.max_open_positions}, Exposure: ${current_exposure:.2f})...")
        snapshots = scanner.scan()
        candidates = [s for s in snapshots if s.signal != 0 and s.symbol not in open_symbols]

        if candidates:
            prime = candidates[0]
            target_sym = prime.symbol
            target_sig = prime.signal
            print(f"[daemon] Breakout candidate found in basket: {target_sym} (score={prime.setup_quality}, signal={target_sig})")

            cand_df = get_market_candles(symbol=target_sym, timeframe=settings.timeframe, limit=50)
            cand_cur = cand_df.iloc[-1]
            c_price = float(cand_cur["close"])
            c_atr = float(cand_cur.get("atr", c_price * 0.015))

            candle_stats = {
                "close": c_price,
                "rsi": cand_cur.get("rsi", 50.0),
                "zscore": cand_cur.get("zscore", 0.0),
                "vol_spike": cand_cur.get("vol_spike", 1.0),
            }
            brain_dec = analyst.review(
                strategy=strategy.name,
                signal=target_sig,
                regime=prime.regime,
                candle_stats=candle_stats,
                contradictions=contradictions,
            )
            journal.log("BRAIN_REVIEW", {"symbol": target_sym, **brain_dec.to_dict()})

            if brain_dec.decision == "APPROVE":
                risk_dec = risk_manager.check_entry(
                    equity=st.get("wallet_balance", 100.0),
                    open_positions=len(surviving_positions),
                    price=c_price,
                    atr=c_atr,
                    signal=target_sig,
                    calendar_day=now_utc.date(),
                    current_exposure_usd=current_exposure,
                )

                if risk_dec.approved:
                    new_signal = {
                        "id": f"SIG-{now_utc.strftime('%Y%m%d-%H%M')}",
                        "symbol": target_sym,
                        "strategy": f"MomentumBreakout ({target_sym})",
                        "price": c_price,
                        "stop_loss": risk_dec.stop_price,
                        "stop_distance_pct": round(abs(c_price - risk_dec.stop_price) / c_price * 100.0, 2),
                        "size_usd": risk_dec.qty_usd,
                        "risk_usd": round(st.get("wallet_balance", 100.0) * (settings.risk_per_trade_pct / 100.0), 2),
                        "timeframe": settings.timeframe,
                        "deepseek_decision": brain_dec.decision,
                        "deepseek_confidence": brain_dec.confidence,
                        "deepseek_rationale": brain_dec.rationale,
                        "contradiction_status": "ALL CLEAR" if not contradictions else f"{len(contradictions)} Divergences",
                        "expires_in_seconds": 60,
                    }

                    if auto_exec:
                        pos_entry = {
                            "symbol": target_sym,
                            "strategy": strategy.name,
                            "entry_price": c_price,
                            "current_stop": risk_dec.stop_price,
                            "size_usd": risk_dec.qty_usd,
                            "risk_usd": new_signal["risk_usd"],
                            "side": "LONG" if target_sig > 0 else "SHORT",
                        }
                        surviving_positions.append(pos_entry)
                        st["active_positions"] = surviving_positions
                        st["active_position"] = surviving_positions[0]
                        save_engine_state(st)
                        journal.log("POSITION_OPENED", pos_entry)
                        print(f"[daemon] Auto-executed {target_sym} {pos_entry['side']} entry @ ${c_price:,.2f}")
                    else:
                        st["pending_signal"] = new_signal
                        save_engine_state(st)
                        print(f"[daemon] Signal dispatched to Copilot Card for {target_sym}. Awaiting trader co-signature.")

                        if settings.telegram_bot_token and settings.telegram_chat_id:
                            tg_msg = (
                                f"🛡️ <b>S3NTINEL COPILOT SIGNAL</b>\n\n"
                                f"<b>Asset:</b> {target_sym} Breakout ({settings.timeframe})\n"
                                f"<b>DeepSeek Verdict:</b> {brain_dec.decision}\n"
                                f"<b>Rationale:</b> \"{brain_dec.rationale}\"\n\n"
                                f"<b>Planned Size:</b> ${new_signal['size_usd']}\n"
                                f"<b>Max Downside:</b> -${new_signal['risk_usd']} (1% Law)\n"
                                f"<b>Stop Loss:</b> ${risk_dec.stop_price:,.2f}\n"
                                f"<b>Trailing Upside:</b> 2.5x ATR Ratchet\n"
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
                            dispatcher.send_telegram(tg_msg, reply_markup=keyboard)

    # -----------------------------------------------------------------
    # 3. Evaluate Threshold Crossings Alerts
    # -----------------------------------------------------------------
    metrics = {
        "price": sig.get("price", 0.0),
        "above_200dma_pct": sig.get("above_200dma_pct"),
        "drawdown_pct": sig.get("drawdown_pct"),
    }
    for e in evidence:
        if e.key == "derivative.funding" and isinstance(e.value, (int, float)):
            metrics["funding_pct"] = e.value
        elif e.key == "sentiment.fng" and isinstance(e.value, (int, float)):
            metrics["fng"] = e.value
        elif e.key == "macro.ust10y" and isinstance(e.value, (int, float)):
            metrics["ust10y"] = e.value

    fired = dispatcher.evaluate(metrics, now=now_utc)
    for a in fired:
        print(f"[daemon alert] [{a['severity'].upper()}] {a['title']}: {a['message']}")


def start_daemon(interval_seconds: int = 60, auto_exec: bool = False):
    print(f"[daemon] Starting S3ntinel Multi-Asset Daemon (poll interval: {interval_seconds}s, auto_exec={auto_exec})...")
    while True:
        try:
            run_daemon_tick(auto_exec=auto_exec)
        except Exception as e:
            print(f"[daemon error] Unhandled loop exception: {e}")
        time.sleep(interval_seconds)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="S3ntinel Background Loop Daemon")
    parser.add_argument("--interval", type=int, default=60, help="Loop interval in seconds (default: 60)")
    parser.add_argument("--auto", action="store_true", help="Auto-execute approved signals (Lite mode)")
    args = parser.parse_args()
    start_daemon(interval_seconds=args.interval, auto_exec=args.auto)
