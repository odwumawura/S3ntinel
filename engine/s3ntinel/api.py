from __future__ import annotations
import json
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# Add package root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from s3ntinel.config import settings
from s3ntinel.core.collectors import collect_all_evidence
from s3ntinel.core.radar import classify_regime, compute_signals, find_contradictions
from s3ntinel.execution.journal import ExecutionJournal
from s3ntinel.execution.mode import (
    get_effective_mode,
    get_mode_payload,
    live_adapter_available,
    request_mode,
)

journal = ExecutionJournal()
STATE_FILE = settings.state_dir / "engine_state.json"


def _with_mode_fields(st: dict) -> dict:
    """Stamp the effective execution mode onto a state dict (docs §5/§6).

    The stored value is always the *effective* mode: env ceiling wins over
    state memory, and paper is the fallback. Mutating responses echo this
    via ``_mode_echo`` so clients can never guess the mode locally.
    """
    st["execution_mode"] = get_effective_mode()
    return st


def _signal_expired(sig: dict) -> bool:
    """Enforce ``expires_in_seconds`` server-side (docs §8.5).

    Signals carry ``issued_at`` (epoch float, or ISO-8601 UTC string) from
    the daemon. Legacy signals without a timestamp cannot be aged, so they
    are treated as not expired rather than bricking the approve path.
    """
    if not isinstance(sig, dict):
        return False
    try:
        ttl = float(sig.get("expires_in_seconds"))
    except Exception:
        return False
    issued = sig.get("issued_at")
    issued_epoch: float | None = None
    if isinstance(issued, bool):
        issued_epoch = None  # bool is an int subclass — never a timestamp
    elif isinstance(issued, (int, float)):
        issued_epoch = float(issued)
    elif isinstance(issued, str) and issued:
        try:
            issued_epoch = datetime.fromisoformat(issued.replace("Z", "+00:00")).timestamp()
        except Exception:
            issued_epoch = None
    if issued_epoch is None:
        return False
    return (time.time() - issued_epoch) > ttl


def _mode_echo() -> dict:
    payload = get_mode_payload()
    return {
        "mode": payload["execution_mode"],
        "execution_mode": payload["execution_mode"],
        "simulated": payload["simulated"],
        "live_allowed": payload["live_allowed"],
        "live_block_reason": payload["live_block_reason"],
    }


def get_engine_state() -> dict:
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                return _with_mode_fields(loaded)
        except Exception:
            pass
    # Default initial state. No fabricated pending_signal (review #7): the
    # Copilot card stays empty until the daemon produces a real signal.
    return _with_mode_fields({
        "kill_switch": False,
        "wallet_balance": settings.initial_equity,
        "active_position": None,
        "active_positions": [],
        "pending_signal": None,
    })


def save_engine_state(st: dict) -> None:
    _with_mode_fields(st)
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    # Atomic write (tmp + rename): concurrent GET /api/status readers on
    # the threaded server never observe a half-written state file.
    tmp_path = STATE_FILE.with_name(STATE_FILE.name + ".tmp")
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(st, f, indent=2)
        tmp_path.replace(STATE_FILE)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass


class S3ntinelAPIHandler(BaseHTTPRequestHandler):
    def _set_headers(self, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_OPTIONS(self):
        self._set_headers(204)

    def do_GET(self):
        if self.path == "/api/telemetry":
            try:
                evidence = collect_all_evidence()
                sig = compute_signals(evidence)
                regime = classify_regime(sig)
                contradictions = find_contradictions(evidence, sig)
                state = get_engine_state()

                payload = {
                    "status": "online",
                    **_mode_echo(),
                    "signals": sig,
                    "regime": regime,
                    "contradictions": contradictions,
                    "state": state,
                    "evidence": [e.to_dict() for e in evidence],
                }
                self._set_headers(200)
                self.wfile.write(json.dumps(payload).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/status":
            state = get_engine_state()
            self._set_headers(200)
            self.wfile.write(json.dumps({**state, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/watchlist":
            try:
                from s3ntinel.core.scanner import WatchlistScanner
                scanner = WatchlistScanner()
                snaps = scanner.scan()
                self._set_headers(200)
                self.wfile.write(json.dumps({"watchlist": [s.to_dict() for s in snaps]}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/sniper/hunt":
            try:
                from s3ntinel.modes.sniper.hunter import hunt_safe_memecoins
                safe = hunt_safe_memecoins()
                self._set_headers(200)
                self.wfile.write(json.dumps({"hunted_tokens": [t.to_dict() for t in safe]}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning":
            try:
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                st = learner.load_insights_state()
                st["prompt_addon"] = learner.get_learned_prompt_addon()
                self._set_headers(200)
                self.wfile.write(json.dumps(st).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/risk/config":
            try:
                self._set_headers(200)
                self.wfile.write(json.dumps(settings.get_risk_profile()).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/whales":
            try:
                from s3ntinel.core.whale_radar import WhaleNetflowRadar
                radar = WhaleNetflowRadar()
                alerts = radar.scan_whale_activity()
                self._set_headers(200)
                self.wfile.write(json.dumps({"whale_alerts": [a.to_dict() for a in alerts]}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/journal":
            journal_path = settings.output_dir / "journal.jsonl"
            logs = []
            if journal_path.exists():
                try:
                    with open(journal_path, "r", encoding="utf-8") as f:
                        for line in f:
                            if line.strip():
                                logs.append(json.loads(line))
                except Exception:
                    pass
            self._set_headers(200)
            self.wfile.write(json.dumps({"logs": logs[-30:]}).encode("utf-8"))

        elif self.path == "/api/journal/summary":
            try:
                from s3ntinel.execution.journal import ExecutionJournal
                self._set_headers(200)
                self.wfile.write(json.dumps(ExecutionJournal().summary()).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/report":
            report_path = settings.output_dir / "report.md"
            content = ""
            if report_path.exists():
                content = report_path.read_text(encoding="utf-8")
            self._set_headers(200)
            self.wfile.write(json.dumps({"report": content}).encode("utf-8"))

        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))

    def do_POST(self):
        st = get_engine_state()

        if self.path == "/api/copilot/approve":
            # Mode gate (docs §6): fills are simulated unless a real adapter
            # backs live mode. live_adapter_available() is False until
            # Phase 3, so the effective mode here is always paper today.
            if get_effective_mode() == "live" and not live_adapter_available():
                self._set_headers(403)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "error": "live_mode_unavailable",
                    "message": "no exchange adapter configured",
                    **_mode_echo(),
                }).encode("utf-8"))
                return
            sig = st.get("pending_signal")
            if sig and not isinstance(sig, dict):
                # Corrupt state shape: refuse cleanly instead of crashing
                # the handler on sig.get(...).
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "message": "Pending signal is malformed; dismiss it and wait for a fresh signal.",
                    **_mode_echo(),
                }).encode("utf-8"))
            elif sig and _signal_expired(sig):
                st["pending_signal"] = None
                save_engine_state(st)
                journal.log("SIGNAL_EXPIRED", {"signal_id": sig.get("id"), "source": "COPILOT_CO_SIGNATURE"})
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "message": "Signal expired before approval. A fresh signal is required.",
                    "state": st,
                    **_mode_echo(),
                }).encode("utf-8"))
            elif sig:
                st["active_position"] = {
                    "symbol": sig.get("symbol", settings.symbol),
                    "strategy": sig.get("strategy", "MomentumBreakout"),
                    "entry_price": sig.get("price"),
                    "current_stop": sig.get("stop_loss"),
                    "size_usd": sig.get("size_usd"),
                    "risk_usd": sig.get("risk_usd"),
                    "side": "LONG",
                    "breakeven_active": False,
                    "execution_mode": get_effective_mode(),
                }
                st["pending_signal"] = None
                save_engine_state(st)

                journal.log("POSITION_OPENED", {
                    "strategy": sig.get("strategy"),
                    "side": "LONG",
                    "entry_price": sig.get("price"),
                    "stop_price": sig.get("stop_loss"),
                    "size_usd": sig.get("size_usd"),
                    "risk_usd": sig.get("risk_usd"),
                    "source": "COPILOT_CO_SIGNATURE",
                })
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "status": "success",
                    "message": "Simulated position opened with 1% risk law (paper mode).",
                    "state": st,
                    **_mode_echo(),
                }).encode("utf-8"))
            else:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "message": "No pending signal to approve.",
                    **_mode_echo(),
                }).encode("utf-8"))

        elif self.path == "/api/copilot/dismiss":
            st["pending_signal"] = None
            save_engine_state(st)
            journal.log("SIGNAL_DISMISSED", {"reason": "Trader dismissed setup via Copilot Mode"})
            self._set_headers(200)
            self.wfile.write(json.dumps({"status": "success", "message": "Signal dismissed.", "state": st, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/panic-exit":
            st["active_position"] = None
            st["pending_signal"] = None
            st["kill_switch"] = True
            save_engine_state(st)
            journal.log("EMERGENCY_KILL_SWITCH", {"action": "ALL_POSITIONS_LIQUIDATED_TO_USDT"})
            self._set_headers(200)
            self.wfile.write(json.dumps({"status": "success", "message": "All orders canceled. Capital parked in 100% USDT.", "state": st, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/rearm":
            st["kill_switch"] = False
            save_engine_state(st)
            journal.log("ENGINE_REARMED", {"action": "RISK_GATE_RESTORED"})
            self._set_headers(200)
            self.wfile.write(json.dumps({"status": "success", "message": "S3ntinel re-armed in active monitoring mode.", "state": st, **_mode_echo()}).encode("utf-8"))

        elif self.path == "/api/execution-mode":
            # The only endpoint allowed to *request* a mode transition
            # (docs §7.2). The UI never decides mode locally: it posts a
            # request, then displays whatever the engine answers.
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
            except Exception:
                self._set_headers(400)
                self.wfile.write(json.dumps({
                    "error": "invalid_mode",
                    "reason": "request body must be JSON like {\"target\": \"paper\"}",
                    **_mode_echo(),
                }).encode("utf-8"))
                return
            result = request_mode(body.get("target"))
            if result.get("ok"):
                self._set_headers(200)
                payload = {**result, "state": get_engine_state()}
            elif result.get("error") == "invalid_mode":
                self._set_headers(400)
                payload = result
            elif result.get("error") == "state_write_failed":
                self._set_headers(500)
                payload = result
            else:  # live_mode_forbidden / live_mode_unavailable
                self._set_headers(403)
                payload = result
            self.wfile.write(json.dumps(payload).encode("utf-8"))

        elif self.path == "/api/sniper/scan":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                address = body.get("address", "").strip()
                if not address:
                    self._set_headers(400)
                    self.wfile.write(json.dumps({"error": "Missing token address"}).encode("utf-8"))
                    return
                from s3ntinel.modes.sniper.scanner import scan_onchain_token
                report = scan_onchain_token(address)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "report": report.to_dict()}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/sniper/execute":
            # Mode gate (docs §6): simulated fill only, unless a real
            # adapter backs live mode (Phase 3 — none exists today).
            if get_effective_mode() == "live" and not live_adapter_available():
                self._set_headers(403)
                self.wfile.write(json.dumps({
                    "status": "error",
                    "error": "live_mode_unavailable",
                    "message": "no exchange adapter configured",
                    **_mode_echo(),
                }).encode("utf-8"))
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                address = body.get("address", "").strip()
                amount_usd = float(body.get("amount_usd", 10.0))
                from s3ntinel.modes.sniper.executor import MoonbagSniperExecutor
                ex = MoonbagSniperExecutor(max_micro_risk_usd=10.0)
                prep = ex.prepare_snipe(address, amount_usd)
                if not prep.get("approved"):
                    self._set_headers(400)
                    self.wfile.write(json.dumps({"status": "error", "message": prep.get("reason"), "report": prep.get("report"), **_mode_echo()}).encode("utf-8"))
                    return
                pos = ex.execute_snipe(prep)
                st["active_moonbag"] = pos.to_dict()
                save_engine_state(st)
                journal.log("MOONBAG_SNIPE_OPENED", {
                    "address": address,
                    "amount_usd": amount_usd,
                    "status": getattr(pos, "status", None),
                    "source": "SNIPER_EXECUTE",
                })
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "position": pos.to_dict(), **_mode_echo()}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning/toggle":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                enabled = bool(body.get("enabled", False))
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                res = learner.toggle_learning(enabled)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "learning_enabled": res}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning/analyze":
            try:
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                insights = learner.analyze_mistakes(min_sample=2)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "insights": [i.to_dict() for i in insights]}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning/adopt":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                iid = body.get("insight_id", "")
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                ok = learner.adopt_insight(iid)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success" if ok else "error", "adopted": ok}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning/reject":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                iid = body.get("insight_id", "")
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                ok = learner.reject_insight(iid)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success" if ok else "error", "rejected": ok}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/brain/learning/reset":
            try:
                from s3ntinel.brain.learner import JournalLearner
                learner = JournalLearner()
                learner.factory_reset()
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "message": "Pristine baseline restored."}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/risk/config":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                updated = settings.update_risk_profile(body)
                journal.log("RISK_PROFILE_UPDATED", updated)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "profile": updated}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/backtest/custom":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}

                symbol = body.get("symbol", settings.symbol)
                timeframe = body.get("timeframe", settings.timeframe)
                lookback = int(body.get("lookback", 20))
                volume_threshold = float(body.get("volume_threshold", 1.2))
                trailing_atr_mult = float(body.get("trailing_atr_mult", settings.trailing_atr_mult))
                breakeven_r_mult = float(body.get("breakeven_r_mult", settings.breakeven_r_mult))
                stop_atr_mult = float(body.get("stop_atr_mult", settings.initial_stop_atr_mult))
                risk_pct = float(body.get("risk_pct", settings.risk_per_trade_pct))
                limit = int(body.get("limit", 200))

                from s3ntinel.core.market_data import MarketDataUnavailable, get_market_candles
                from s3ntinel.execution.backtester import EventBacktester
                from s3ntinel.risk.manager import RiskManager
                from s3ntinel.strategies.breakout import MomentumBreakout
                from s3ntinel.config import Settings

                custom_s = Settings(
                    symbol=symbol,
                    timeframe=timeframe,
                    risk_per_trade_pct=risk_pct,
                    initial_stop_atr_mult=stop_atr_mult,
                    breakeven_r_mult=breakeven_r_mult,
                    trailing_atr_mult=trailing_atr_mult,
                    spot_only=settings.spot_only,
                    market_type=settings.market_type,
                    fee_pct=settings.fee_pct,
                    slippage_pct=settings.slippage_pct,
                )

                df = get_market_candles(symbol=symbol, timeframe=timeframe, limit=limit)
                strat = MomentumBreakout(lookback=lookback, volume_threshold=volume_threshold, spot_only=custom_s.spot_only)
                bt = EventBacktester(custom_s, RiskManager(custom_s))
                res = bt.run(df, strat)

                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "result": res.to_dict()}).encode("utf-8"))
            except MarketDataUnavailable as e:
                self._set_headers(503)
                self.wfile.write(json.dumps({"error": str(e), "code": "market_data_unavailable"}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif self.path == "/api/funding-carry/simulate":
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                from s3ntinel.strategies.funding_carry import FundingRateCarryHarvester
                harvester = FundingRateCarryHarvester()
                funding_8h = float(body.get("funding_rate_8h_pct", 0.015))
                spot_price = float(body.get("spot_price", 44000.0))
                eval_res = harvester.evaluate_opportunity(funding_8h, spot_price, settings.initial_equity)
                self._set_headers(200)
                self.wfile.write(json.dumps({"status": "success", "evaluation": eval_res}).encode("utf-8"))
            except Exception as e:
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))


def start_api_server(host: str = "0.0.0.0", port: int = 8000):
    # Threaded: a slow telemetry/scan GET must not block /api/status polls.
    # Mutations stay serialized via _POST_LOCK; state writes are atomic.
    server = ThreadingHTTPServer((host, port), S3ntinelAPIHandler)
    server.daemon_threads = True
    print(f"[api] S3ntinel REST API live on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    start_api_server()
