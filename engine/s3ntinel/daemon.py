from __future__ import annotations
import html as html_lib
import math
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
from s3ntinel.brain.reviewer import run_shadow_review
from s3ntinel.config import settings
from s3ntinel.core.collectors import collect_all_evidence
from s3ntinel.core.market_data import MarketDataUnavailable, get_market_candles
from s3ntinel.core.radar import classify_regime, compute_signals, find_contradictions
from s3ntinel.core.scanner import WatchlistScanner
from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.execution.mode import get_effective_mode, live_adapter_available
from s3ntinel.execution.operating_mode import AUTONOMOUS, auto_exec_allowed, get_operating_state
from s3ntinel.risk.manager import RiskManager
from s3ntinel.strategies.breakout import MomentumBreakout

# --- Render-resident tick loop status (GitHub-cron migration) ---
# The majors tick moved from GitHub Actions cron (best-effort delays of
# minutes-to-hours) into the Render process as a thread calling
# start_daemon(); see docs/RENDER_RUNTIME.md. Status is module-level so
# /health and /api/status can report lag honestly instead of hiding it.
DEFAULT_TICK_INTERVAL_SECONDS = 1800  # parity with the old :17/:47 cron

_TICK_STATUS: dict = {
    "started_at": None,
    "interval_seconds": None,
    "last_tick_at": None,
    "last_success_at": None,
    "cycles_completed": 0,
    "consecutive_errors": 0,
    "last_error_type": None,
}


def parse_tick_interval(raw) -> int:
    """Validated MAJORS_TICK_INTERVAL_SECONDS: garbage ⇒ 1800, clamp [60, 3600]."""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_TICK_INTERVAL_SECONDS
    return max(60, min(3600, value))


def majors_tick_enabled(raw) -> bool:
    """Default ON (Render is primary); explicit 0/false/no/off disables."""
    if raw is None:
        return True
    return str(raw).strip().lower() not in ("0", "false", "no", "off")


def get_tick_status() -> dict:
    return dict(_TICK_STATUS)


# D2 futures paper marking (unattended): rides the daemon tick but is
# throttled so short tick intervals never hammer the venues, and it
# only fetches snapshots for instruments with OPEN paper positions.
FUTURES_MARK_MIN_INTERVAL_SECONDS = 300
_FUTURES_LAST_MARK_AT = 0.0


journal = ExecutionJournal()
risk_manager = RiskManager(settings)
dispatcher = AlertDispatcher(settings)
provider = get_llm_provider(settings)
analyst = AnalystAgent(provider)
scanner = WatchlistScanner(settings)
strategy = MomentumBreakout(lookback=20, volume_threshold=1.2, spot_only=settings.spot_only)


def _tick_futures_paper(now_ts: float | None = None) -> dict:
    """D2 unattended futures-paper marking (fail-soft, isolated).

    Accrues funding and liquidates crossed positions for OPEN futures
    paper positions only, using fresh venue snapshots for just those
    instruments. ``mark_positions`` is state-first and returns journal
    payloads for the caller, so liquidations are journalled only after
    the simulator state has been applied. Any failure (state load,
    venue fetch, mark, journal) is contained here: this helper never
    raises into the health-gated majors tick. Marks are throttled to
    FUTURES_MARK_MIN_INTERVAL_SECONDS so a short tick interval cannot
    hammer venue endpoints; the throttle stamps attempts (including
    failed fetches) to avoid retry storms. This only *manages* existing
    paper positions — it never opens futures trades.
    """
    global _FUTURES_LAST_MARK_AT
    summary: dict = {"open": 0, "instruments": [], "liquidations": 0,
                     "throttled": False}
    try:
        from s3ntinel.execution.futures import get_futures_state, mark_positions
        from s3ntinel.execution.venues import get_snapshot

        state = get_futures_state()
        opens = [p for p in state.get("positions", [])
                 if isinstance(p, dict) and p.get("status") == "OPEN"]
        instruments = sorted({p["instrument"] for p in opens
                              if isinstance(p.get("instrument"), str)
                              and p["instrument"]})
        summary["open"] = len(opens)
        summary["instruments"] = instruments
        if not opens:
            return summary
        # Validate the clock BEFORE stamping the throttle: a NaN/inf
        # or garbage now_ts must reject cleanly — stamping it would
        # poison _FUTURES_LAST_MARK_AT (NaN comparisons never throttle
        # again) and crash the mark math downstream.
        if isinstance(now_ts, bool):
            summary["error_type"] = "ValueError"
            print("[daemon futures] mark skipped: invalid now_ts (bool)")
            return summary
        try:
            now = time.time() if now_ts is None else float(now_ts)
        except (TypeError, ValueError, OverflowError):
            summary["error_type"] = "ValueError"
            print(f"[daemon futures] mark skipped: invalid now_ts {now_ts!r}")
            return summary
        if not math.isfinite(now):
            summary["error_type"] = "ValueError"
            print("[daemon futures] mark skipped: non-finite now_ts")
            return summary
        if (_FUTURES_LAST_MARK_AT
                and now - _FUTURES_LAST_MARK_AT < FUTURES_MARK_MIN_INTERVAL_SECONDS):
            summary["throttled"] = True
            return summary
        _FUTURES_LAST_MARK_AT = now
        snaps: dict[str, dict] = {}
        failures = 0
        for inst in instruments:
            try:
                raw_snap = get_snapshot(inst)
            except Exception:
                failures += 1
                snaps[inst] = {}
                continue
            if isinstance(raw_snap, dict):
                snaps[inst] = raw_snap
            else:
                # A non-dict payload (transport seam surprise) counts
                # as a failed snapshot — never let it reach
                # mark_positions and surface as a misleading
                # AttributeError there.
                failures += 1
                snaps[inst] = {}
        summary["snapshot_failures"] = failures
        events = mark_positions(snaps, now_ts=now)
        journal_failures = 0
        for ev, data in events:
            try:
                journal.log(ev, data)
            except Exception as je:
                journal_failures += 1
                print(f"[daemon futures] journal failed for {ev} "
                      f"(state already applied): {type(je).__name__}: {je}")
        summary["liquidations"] = len(events)
        summary["journal_failures"] = journal_failures
        if events or failures:
            print(f"[daemon futures] marked {len(opens)} open position(s) "
                  f"({', '.join(instruments) or 'no instruments'}); "
                  f"liquidations={len(events)} snapshot_failures={failures}")
        return summary
    except Exception as e:
        print(f"[daemon futures] mark skipped: {type(e).__name__}: {e}")
        summary["error_type"] = type(e).__name__
        return summary


def run_daemon_tick(auto_exec: bool = False) -> dict:
    """Run one tick and return real metrics for callers/loggers (docs §9.2).

    The returned dict carries the effective execution mode, wallet,
    position count, feed count, and whatever market metrics were actually
    collected this tick (``None`` where a feed was unavailable) — the cloud
    runner logs these instead of fabricated constants.
    """
    now_utc = datetime.now(timezone.utc)
    now_str = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")
    effective_mode = get_effective_mode()
    # Operating mode (M4): engine state is the authority for who may
    # transact. The legacy --auto flag / runner "lite" dispatch is now
    # only a *request*; auto-exec happens solely in Autonomous mode.
    op_state = get_operating_state()
    operating_mode = op_state["operating_mode"]
    enabled_types = op_state["enabled_types"]
    print(f"\n[daemon] === TICK @ {now_str} (execution_mode={effective_mode}, operating_mode={operating_mode}) ===")

    st = get_engine_state()
    kill_on = bool(st.get("kill_switch", False))
    if kill_on:
        # UI-2: kill switch pauses NEW entries only. Exit management below
        # keeps running so open positions retain stop protection; the
        # signal-generation block is gated on `kill_on`.
        print("[daemon] Kill-switch ACTIVE: new entries paused; exits still managed.")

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

    if (not kill_on and len(surviving_positions) < settings.max_open_positions
            and st.get("pending_signal") is None):
        print(f"[daemon] Scanning watchlist {settings.watchlist} (Active: {len(surviving_positions)}/{settings.max_open_positions}, Exposure: ${current_exposure:.2f})...")
        snapshots = scanner.scan()
        candidates = [s for s in snapshots if s.signal != 0 and s.symbol not in open_symbols and s.confirmed]
        for s in snapshots:
            if s.signal != 0 and not s.confirmed and s.symbol not in open_symbols:
                print(f"[daemon] Signal withheld (unconfirmed): {s.symbol} sources={s.data_sources} deviation_pct={s.price_deviation_pct} halt={getattr(s, 'halt_reason', None)}")

        if candidates:
            prime = candidates[0]
            target_sym = prime.symbol
            target_sig = prime.signal
            print(f"[daemon] Breakout candidate found in basket: {target_sym} (score={prime.setup_quality}, signal={target_sig})")

            try:
                cand_df = get_market_candles(symbol=target_sym, timeframe=settings.timeframe, limit=50)
            except MarketDataUnavailable as e:
                print(f"[daemon] Market data unavailable for {target_sym}; candidate skipped this cycle: {e}")
                cand_df = None
            if cand_df is not None and not enabled_types.get("spot", True):
                journal.log("SIGNAL_WITHHELD", {
                    "symbol": target_sym,
                    "trade_type": "spot",
                    "reason": "type_disabled",
                    "operating_mode": operating_mode,
                })
                print(f"[daemon] Signal withheld (spot type disabled in settings): {target_sym}")
            elif cand_df is not None:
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
                    # S1 shadow Reviewer (vision §12): fresh-context
                    # verdict journaled for later judgement against
                    # outcomes. Zero behaviour change -- isolated
                    # try, verdict never gates anything here.
                    try:
                        _shadow = run_shadow_review(
                            provider,
                            strategy=strategy.name,
                            signal=target_sig,
                            regime=prime.regime,
                            candle_stats=candle_stats,
                            contradictions=contradictions,
                            fused_decision=brain_dec.decision,
                            fused_confidence=brain_dec.confidence,
                        )
                        if _shadow is not None:
                            journal.log("REVIEWER_SHADOW",
                                        {"symbol": target_sym, **_shadow})
                    except Exception:
                        pass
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
                            "issued_at": now_utc.timestamp(),
                            "execution_mode": effective_mode,
                            "trade_type": "spot",
                            "operating_mode": operating_mode,
                        }

                        # Mode gates (docs §6 + M4): auto-exec writes orders only
                        # in Autonomous operating mode with spot enabled, inside
                        # the paper/live ceiling. The legacy --auto flag is a
                        # request the engine may refuse; refusal demotes the
                        # signal to a pending approval for human co-sign.
                        can_auto_exec, auto_block_reason = auto_exec_allowed(
                            operating_mode=operating_mode,
                            enabled_types=enabled_types,
                            effective_execution_mode=effective_mode,
                            live_adapter=live_adapter_available(),
                        )
                        if operating_mode == AUTONOMOUS and not can_auto_exec:
                            print(f"[daemon] Autonomous auto-exec blocked ({auto_block_reason}). Demoting to pending signal.")
                        if auto_exec and not can_auto_exec:
                            print(f"[daemon] Auto-exec request refused: operating_mode={operating_mode} ({auto_block_reason}). Demoting to pending signal.")
                            journal.log("AUTO_EXEC_REFUSED_MODE", {
                                "symbol": target_sym,
                                "execution_mode": effective_mode,
                                "operating_mode": operating_mode,
                                "reason": auto_block_reason or "live_mode_unavailable",
                            })

                        if can_auto_exec:
                            pos_entry = {
                                "symbol": target_sym,
                                "strategy": strategy.name,
                                "entry_price": c_price,
                                "current_stop": risk_dec.stop_price,
                                "size_usd": risk_dec.qty_usd,
                                "risk_usd": new_signal["risk_usd"],
                                "side": "LONG" if target_sig > 0 else "SHORT",
                                "execution_mode": effective_mode,
                                "trade_type": "spot",
                                "operating_mode": operating_mode,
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
                            journal.log("SIGNAL_PREPARED", {
                                "symbol": target_sym,
                                "side": "LONG" if target_sig > 0 else "SHORT",
                                "price": new_signal.get("price"),
                                "stop_loss": new_signal.get("stop_loss"),
                                "size_usd": new_signal.get("size_usd"),
                                "risk_usd": new_signal.get("risk_usd"),
                            })
                            print(f"[daemon] Signal dispatched to Copilot Card for {target_sym}. Awaiting trader co-signature.")

                            if settings.telegram_bot_token and settings.telegram_chat_id:
                                tg_msg = (
                                    f"🛡️ <b>S3NTINEL COPILOT SIGNAL</b>\n\n"
                                    f"<b>Asset:</b> {html_lib.escape(str(target_sym))} Breakout ({html_lib.escape(str(settings.timeframe))})\n"
                                    f"<b>Execution Mode:</b> {effective_mode.upper()} (simulated — no real order placed)\n"
                                    f"<b>AI Review:</b> {html_lib.escape(str(brain_dec.decision))}\n"
                                    f"<b>Rationale:</b> \"{html_lib.escape(str(brain_dec.rationale))}\"\n\n"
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
        elif e.key == "macro.dxy" and isinstance(e.value, (int, float)):
            metrics["dxy"] = e.value
        elif e.key == "market.eth_usd" and isinstance(e.value, (int, float)):
            metrics["eth_price"] = e.value
        elif e.key == "market.sol_usd" and isinstance(e.value, (int, float)):
            metrics["sol_price"] = e.value

    fired = dispatcher.evaluate(metrics, now=now_utc)
    for a in fired:
        print(f"[daemon alert] [{a['severity'].upper()}] {a['title']}: {a['message']}")

    # UI-2 user price alerts: fire once on breach; journalled so the
    # notifications inbox (derived from the journal) surfaces them.
    try:
        from s3ntinel.execution.price_alerts import PriceAlertStore
        _prices = {
            "BTCUSDT": metrics.get("price"),
            "ETHUSDT": metrics.get("eth_price"),
            "SOLUSDT": metrics.get("sol_price"),
        }
        for _a in PriceAlertStore().check(_prices):
            journal.log("PRICE_ALERT_FIRED", {
                k: _a.get(k) for k in
                ("id", "symbol", "condition", "threshold", "fired_price", "fired_at")})
            print(f"[daemon alert] PRICE {_a['symbol']} {_a['condition']} "
                  f"{_a['threshold']} breached @ {_a.get('fired_price')}")
    except Exception as e:
        print(f"[daemon] price-alert check skipped: {type(e).__name__}: {e}")

    # D2 unattended futures-paper marking. Runs even under the kill
    # switch (it only manages/liquidates existing paper positions,
    # never opens new ones) and is fully isolated from the majors
    # path above — a venue outage degrades to a skipped mark here,
    # never a failed tick.
    try:
        futures_summary = _tick_futures_paper(now_ts=now_utc.timestamp())
    except Exception as e:  # helper is fail-soft; this is belt-and-braces
        print(f"[daemon futures] tick step skipped: {type(e).__name__}: {e}")
        futures_summary = {"open": 0, "instruments": [], "liquidations": 0,
                           "throttled": False, "error_type": type(e).__name__}

    # Real metrics for the cloud runner / Neon writers (docs §9.2) —
    # None means "feed unavailable this tick", never a fabricated constant.
    return {
        "execution_mode": effective_mode,
        "operating_mode": operating_mode,
        "enabled_types": enabled_types,
        "kill_switch": kill_on,
        "wallet_balance": st.get("wallet_balance"),
        "active_positions": len(surviving_positions),
        "feeds_synced": len(evidence),
        "btc_price": metrics.get("price") or None,
        "eth_price": metrics.get("eth_price"),
        "sol_price": metrics.get("sol_price"),
        "fng_value": metrics.get("fng"),
        "funding_rate_pct": metrics.get("funding_pct"),
        "ust10y_yield": metrics.get("ust10y"),
        "dxy_index": metrics.get("dxy"),
        "regime": regime.get("name") if isinstance(regime, dict) else None,
        "contradictions": len(contradictions),
        "futures_paper": futures_summary,
    }


def start_daemon(interval_seconds: int = DEFAULT_TICK_INTERVAL_SECONDS,
                 auto_exec: bool = False, max_cycles: int | None = None,
                 _tick_fn=None, _sleep_fn=None):
    """Loop calling run_daemon_tick, tracking lag honestly in _TICK_STATUS.

    auto_exec stays False for the Render thread: execution authority is
    the engine's own gate (can_auto_exec), the legacy flag only ever
    produced refusal-journal noise (see run_daemon_tick).
    """
    tick_fn = _tick_fn or run_daemon_tick
    sleep_fn = _sleep_fn or time.sleep
    _TICK_STATUS["started_at"] = time.time()
    _TICK_STATUS["interval_seconds"] = int(interval_seconds)
    print(f"[daemon] Starting S3ntinel Multi-Asset Daemon (poll interval: {interval_seconds}s, auto_exec={auto_exec})...")
    cycles = 0
    while True:
        _TICK_STATUS["last_tick_at"] = time.time()
        try:
            tick_fn(auto_exec=auto_exec)
            _TICK_STATUS["last_success_at"] = time.time()
            _TICK_STATUS["consecutive_errors"] = 0
            _TICK_STATUS["last_error_type"] = None
        except Exception as e:
            _TICK_STATUS["consecutive_errors"] += 1
            _TICK_STATUS["last_error_type"] = type(e).__name__
            print(f"[daemon error] Unhandled loop exception ({type(e).__name__})")
        cycles += 1
        _TICK_STATUS["cycles_completed"] = cycles
        if max_cycles is not None and cycles >= max_cycles:
            return
        sleep_fn(interval_seconds)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="S3ntinel Background Loop Daemon")
    parser.add_argument("--interval", type=int, default=60, help="Loop interval in seconds (default: 60)")
    parser.add_argument("--auto", action="store_true", help="Legacy auto-exec REQUEST (Lite/runner). Engine operating mode decides: only Autonomous auto-executes; Co-Pilot/Expert demote to pending approval.")
    args = parser.parse_args()
    start_daemon(interval_seconds=args.interval, auto_exec=args.auto)
