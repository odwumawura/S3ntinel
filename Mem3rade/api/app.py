"""THE Vercel entrypoint — ONE Flask app serving the dashboard page, the
data API and the CRON_SECRET-guarded cycle trigger as a single Vercel
Function (Fluid compute, concurrent requests on one warm instance).

Local runs keep using dashboard/server.py (stdlib server) — this file
exists purely for the serverless deployment (Path A, docs/DEPLOY.md).
Docs: vercel.com/docs/frameworks/backend/flask — entrypoint declared in
pyproject.toml:  [tool.vercel]  entrypoint = "api.app:app"

SELF-DIAGNOSING: if ANY import fails in the deployed bundle, `app` becomes
a raw WSGI callable whose every route reports the real traceback + the
bundle's file listing — a broken deployment then DIAGNOSES itself at the
URL instead of returning an opaque FUNCTION_INVOCATION_FAILED.

NOTES
- Serverless filesystem is read-only except /tmp: without Turso env vars
  the fallback DB lives at /tmp/bot.db (ephemeral, dev-only).
- The cron route is single-flight (cycle_lock_until in risk_state), so
  overlapping 1-minute pings return {"skipped": true} instead of double-buying.
- Engine is imported lazily inside the cron route: page/data requests must
  never pay the engine import cost (and tests must never reach real APIs).
"""
from __future__ import annotations

import json as _json
import os
import sys
import threading
import time
import traceback

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# Vercel: writable dir is /tmp only (a dev-only fallback DB lives there;
# real deployments set TURSO_DATABASE_URL and never touch this path)
os.environ.setdefault("BOT_DB_PATH", "/tmp/bot.db")

_IMPORT_ERROR = None
try:
    from flask import Flask, jsonify, request  # noqa: E402

    from src.config import cfg as get_cfg  # noqa: E402  (singleton; load_config() would RE-load per request)
    from src.db import get_conn, get_risk, set_risk  # noqa: E402
    from src.log import logger  # noqa: E402
except Exception:
    _IMPORT_ERROR = traceback.format_exc()


if _IMPORT_ERROR is None:
    # ======================= normal mode ============================ #
    app = Flask(__name__)

    # same-instance concurrency (Fluid compute runs requests as threads on
    # one warm instance); cross-instance overlap: the DB lock below
    _CYCLE_THREAD_LOCK = threading.Lock()

    @app.after_request
    def _no_store(resp):
        resp.headers["Cache-Control"] = "no-store"
        return resp

    # -------------------------------------------------------------- #
    # dashboard page + data API (payload builders shared with the local server)
    # -------------------------------------------------------------- #
    @app.get("/")
    def dashboard():
        from dashboard.server import PAGE
        return PAGE

    @app.get("/setup")
    def setup_note():
        return ("<html><head><meta charset='utf-8'><title>Mem3rade cloud</title></head>"
                "<body style='background:#0b0e14;color:#dce3ee;font-family:monospace;"
                "padding:2rem;line-height:1.6'>On the cloud deployment, keys are "
                "managed in <b>Vercel → Project → Settings → Environment "
                "Variables</b>.<br>The 🔑 keys page exists only on the local "
                "dashboard (dashboard/server.py on your machine).</body></html>")

    @app.get("/api/status")
    @app.get("/api/reports")
    @app.get("/api/positions")
    @app.get("/api/trades")
    @app.get("/api/stats")
    @app.get("/api/blacklist")
    def data_api():
        from dashboard.server import json_payload
        qs = {k: request.args.getlist(k) for k in request.args}
        try:
            conn = get_conn()
        except Exception as e:
            logger.exception("get_conn failed for %s", request.path)
            return jsonify({"error_type": type(e).__name__,
                            "error": str(e)[:300]}), 500
        try:
            return jsonify(json_payload(conn, request.path, qs))
        except Exception as e:
            # surfaced (class + short message) so serverless 500s are
            # diagnosable from the response; full trace goes to stdout logs
            logger.exception("data api failed: %s", request.path)
            return jsonify({"error_type": type(e).__name__,
                            "error": str(e)[:300]}), 500
        finally:
            conn.close()

    @app.post("/api/scan")
    def scan_now():
        # cloud scans are cron-driven; scan_requested is consumed by the LOCAL loop
        return jsonify({"ok": True,
                        "note": "cloud scans are cron-driven — data refreshed"})

    # -------------------------------------------------------------- #
    # the cycle trigger (cron-job.org → GET every 1 min)
    # -------------------------------------------------------------- #
    def _provided_secret() -> str:
        auth = request.headers.get("Authorization") or ""
        if auth.startswith("Bearer "):
            return auth[len("Bearer "):].strip()
        return (request.headers.get("x-cron-secret")
                or request.args.get("secret") or "").strip()

    @app.route("/api/cron-run", methods=["GET"])
    def cron_run():
        # LEDGER SELECT (one project, two cron jobs — docs/IMPROVEMENTS.md
        # live-trial plan): ?ledger=trial (or X-Ledger header) flips THIS
        # invocation into the trial ledger (BOT_TRIAL_MODE=1) — every piece
        # of isolation (trial:-prefixed state, mode='trial' rows, filtered
        # reads) keys off the env read per call, so the flip must happen
        # BEFORE any get_risk/get_conn/config-profile use. Default: control.
        ledger = (request.args.get("ledger")
                  or request.headers.get("x-ledger") or "paper").lower()
        if ledger not in ("paper", "trial"):
            return jsonify({"ok": False, "error": "bad ledger",
                            "detail": "ledger must be paper or trial"}), 400
        if ledger == "trial":
            os.environ["BOT_TRIAL_MODE"] = "1"
            import src.config as _sc
            _sc._cfg = None          # rebuild the singleton WITH trial profile
        try:
            return _cron_run_locked(ledger)
        finally:
            if ledger == "trial":
                os.environ.pop("BOT_TRIAL_MODE", None)
                import src.config as _sc
                _sc._cfg = None      # leave the container clean for others

    def _cron_run_locked(ledger: str):
        config = get_cfg()
        secret = (config.secrets.get("CRON_SECRET") or "").strip()
        # 403s DISTINGUISH "unset" from "mismatch" (neither leaks the value):
        # cron-job.org's execution log shows the body, so misconfig is a
        # one-look diagnosis instead of guesswork.
        provided = _provided_secret()
        if not secret:
            return jsonify({
                "ok": False, "error": "bad or missing cron secret",
                "detail": "CRON_SECRET is NOT set on the server — add it in "
                          "Vercel → Settings → Environment Variables, then "
                          "Redeploy (env changes need a fresh deployment)",
            }), 403
        if provided != secret:
            return jsonify({
                "ok": False, "error": "bad or missing cron secret",
                "detail": "secret MISMATCH — the value sent does not equal "
                          "the server value (check trailing spaces, case, "
                          "special characters; alphanumeric secrets are "
                          "safest, or send it as an X-Cron-Secret HEADER "
                          "instead of ?secret=)",
            }), 403

        if not _CYCLE_THREAD_LOCK.acquire(blocking=False):
            return jsonify({"ok": True, "ledger": ledger, "skipped": True,
                            "reason": "a cycle is already running (instance)"})
        try:
            conn = get_conn()
            try:
                # single-flight lock across instances: a second ping while one
                # cycle runs is a no-op (check-then-set race window is ms-wide,
                # self-heals in 90 s — acceptable for 1-min paper cadence)
                if get_risk(conn, "cycle_lock_until", 0.0) > time.time():
                    return jsonify({"ok": True, "ledger": ledger,
                                    "skipped": True,
                                    "reason": "a cycle is already running"})
                set_risk(conn, "cycle_lock_until", time.time() + 90)
            finally:
                conn.close()
            try:
                cap = int(os.environ.get("BOT_MAX_CANDIDATES", "20"))
                config.override({"discovery": {"max_candidates_per_scan": cap}})
                from src.engine import Engine   # lazy: heavy, network-capable
                engine = Engine(config)
                result = engine.run_cycle()
                llm = engine.llm.breaker_status()
                logger.info("cron-run cycle done: %s", result)
                return jsonify({"ok": True, "ledger": ledger, **result,
                                "entry_mode": engine._entry_mode(),
                                "llm": {"state": llm.get("state", "unknown"),
                                        "calls_today": llm.get("calls_today", 0),
                                        "budget": llm.get("budget", 0)},
                                "ts": time.time()})
            except Exception as e:
                logger.exception("cron-run cycle failed")
                return jsonify({"ok": False,
                                "error": f"{type(e).__name__}: {e}"[:300]}), 500
            finally:
                try:
                    conn = get_conn()
                    set_risk(conn, "cycle_lock_until", time.time() - 1)
                    conn.close()
                except Exception:
                    pass
        finally:
            _CYCLE_THREAD_LOCK.release()

else:
    # ==================== self-diagnosis mode ====================== #
    # Imports failed in the deployed bundle. Serve the true error from a
    # raw WSGI callable (works even if FLASK ITSELF is what failed).
    def _diagnose(environ, start_response):   # pragma: no cover
        def _ls(rel):
            try:
                return sorted(os.listdir(os.path.join(_ROOT, rel)))[:40]
            except Exception as e:
                return f"unreadable: {e}"
        payload = _json.dumps({
            "error": "entrypoint import failed — see import_error",
            "import_error": _IMPORT_ERROR,
            "cwd": os.getcwd(),
            "root": _ls("."),
            "src": _ls("src"),
            "dashboard": _ls("dashboard"),
            "python": sys.version,
        }).encode()
        start_response("500 Internal Server Error", [
            ("Content-Type", "application/json"),
            ("Cache-Control", "no-store"),
            ("Content-Length", str(len(payload))),
        ])
        return [payload]

    app = _diagnose   # noqa: F811 — the Vercel wrapper gets the diag WSGI app
