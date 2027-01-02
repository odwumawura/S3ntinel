import os
import sys
import threading
import json
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone

# Ensure engine path is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from s3ntinel.api import S3ntinelAPIHandler
from s3ntinel.modes.sniper import worker as meme_worker
from s3ntinel.modes.sniper.worker import parse_poll_interval, run_continuous_meme_worker
from s3ntinel.daemon import (
    get_tick_status,
    majors_tick_enabled,
    parse_tick_interval,
    start_daemon,
)
from s3ntinel.modes.listing.watcher import (
    parse_listing_enabled,
    parse_poll_interval as _parse_listing_poll,
    run_listing_watch_loop,
)
from s3ntinel.setup_page import (
    apply_env_file as _apply_setup_env_file,
)
from s3ntinel.setup_page import (
    default_env_path as _setup_env_path,
)
from s3ntinel.setup_page import (
    parse_setup_form,
    render_setup_html,
    update_env as _setup_update_env,
)

# Local secrets setup page (/setup): sandbox/preview ONLY. Enabled solely
# by S3NTINEL_SETUP_PAGE=1 (set by the operator when starting a preview
# server); the flag is never set on the public Render deploy, where the
# routes 404. Values land in engine/.env (git-ignored); see
# docs/SETUP_PAGE.md. Counts are logged, values never are.
_SETUP_PATH = _setup_env_path()


_SETUP_LANDING_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>S3ntinel — sandbox preview</title><style>
body{background:#0b0e13;color:#dbe4f0;font-family:system-ui,sans-serif;margin:0;padding:32px}
main{max-width:640px;margin:0 auto}h1{font-size:20px}
a{display:inline-block;background:#1f6feb;color:#fff;text-decoration:none;
border-radius:8px;padding:12px 20px;font-size:15px;margin:8px 8px 0 0}
a.ghost{background:#1a2436}code{background:#1a2436;padding:1px 5px;border-radius:4px}
p{color:#9fb0c9;font-size:14px}</style></head><body><main>
<h1>S3ntinel — sandbox preview</h1>
<p>This preview runs the local engine with the secrets setup page enabled.
Paste credentials at <code>/setup</code> — they are written to the
workspace-local <code>engine/.env</code> (git-ignored) and never shown back.</p>
<a href="/setup">Open secrets setup (/setup)</a>
<a class="ghost" href="/health">Health JSON</a>
<a class="ghost" href="/api/status">API status</a>
</main></body></html>"""


def _setup_enabled() -> bool:
    return os.getenv("S3NTINEL_SETUP_PAGE", "").strip().lower() in ("1", "true", "yes", "on")


def _parse_port(raw: str | None) -> int:
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return 10000


def _parse_keepalive_interval(raw) -> int:
    """Validated KEEPALIVE_INTERVAL_MINUTES: garbage ⇒ 10, clamp [1, 14]
    (must stay under Render's 15-minute idle spin-down)."""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = 10
    return max(1, min(14, value))


def _resolve_keepalive_url(environ=None) -> str | None:
    """Public /health URL to self-ping, or None when not on Render.

    The ping must enter through Render's proxy to count as inbound
    traffic, so it targets RENDER_EXTERNAL_URL (set by Render) — a
    localhost ping would not reset the idle timer.
    """
    env = os.environ if environ is None else environ
    base = str(env.get("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    return f"{base}/health" if base else None


def _ping_once(url: str, timeout: float = 50) -> int | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "s3ntinel-keepalive"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(64)
            return int(resp.status)
    except urllib.error.HTTPError as e:
        return int(e.code)  # reached the service (e.g. 503 DEGRADED) — counts
    except Exception as e:
        print(f"[keepalive] ping failed ({type(e).__name__})")
        return None


def _self_ping_loop(url: str, interval_minutes: int, _sleep=time.sleep,
                    _ping=None, max_cycles: int | None = None) -> None:
    ping = _ping or _ping_once
    cycles = 0
    while True:
        _sleep(max(1, int(interval_minutes)) * 60)
        ping(url)
        cycles += 1
        if max_cycles is not None and cycles >= max_cycles:
            return


def get_health_payload(worker_thread=None, now: float | None = None,
                       tick_thread=None) -> tuple[int, dict]:
    """Honest health (audit B5): derived from the worker thread's liveness
    and its last successful cycle, never hardcoded.

    Returns ``(http_status, payload)`` — 200 only when the thread is alive
    AND a hunt completed recently; otherwise 503 DEGRADED so platform
    health checks notice a dead/hung worker.
    """
    now = time.time() if now is None else now
    status = meme_worker.get_worker_status()
    interval = parse_poll_interval(os.getenv("MEME_POLL_INTERVAL"))
    thread_alive = bool(worker_thread is not None and worker_thread.is_alive())
    last_success = status.get("last_success_at")
    success_age = (now - float(last_success)) if isinstance(last_success, (int, float)) else None
    # A healthy loop succeeds at least every few intervals. During startup
    # (thread alive, first hunt still in flight) allow a grace window
    # instead of reporting DEGRADED before the loop had a chance to run.
    started_at = status.get("started_at")
    run_age = (now - float(started_at)) if isinstance(started_at, (int, float)) else None
    grace = max(180.0, interval * 6.0)
    startup_fresh = success_age is None and run_age is not None and run_age <= grace
    fresh = (success_age is not None and success_age <= grace) or startup_fresh

    # Majors-tick loop honesty: when the Render tick thread is expected,
    # health also requires it alive and ticking within ~2 intervals
    # (startup grace mirrors the meme worker's). tick_thread=None keeps
    # the pre-migration behaviour exactly (tests/local callers).
    tick_status = get_tick_status()
    tick_interval = tick_status.get("interval_seconds") or parse_tick_interval(
        os.getenv("MAJORS_TICK_INTERVAL_SECONDS"))
    tick_last_success = tick_status.get("last_success_at")
    tick_success_age = (now - float(tick_last_success)) if isinstance(
        tick_last_success, (int, float)) else None
    tick_grace = max(300.0, float(tick_interval) * 2)
    tick_started = tick_status.get("started_at")
    tick_startup_fresh = tick_success_age is None and isinstance(
        tick_started, (int, float)) and (now - float(tick_started)) <= tick_grace
    tick_fresh = (tick_success_age is not None and tick_success_age <= tick_grace) or tick_startup_fresh
    tick_expected = tick_thread is not None
    tick_alive = bool(tick_thread.is_alive()) if tick_expected else False
    healthy = thread_alive and fresh and (not tick_expected or (tick_alive and tick_fresh))
    payload = {
        "status": "HEALTHY" if healthy else "DEGRADED",
        "service": "s3ntinel-render-worker",
        "timestamp_utc": datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "poll_interval_seconds": interval,
        "worker_active": thread_alive,
        "worker_last_success_age_seconds": round(success_age, 1) if success_age is not None else None,
        "worker_startup_grace": bool(startup_fresh),
        "worker_cycles_completed": status.get("cycles_completed", 0),
        "worker_last_error": status.get("last_error"),
        "majors_tick_expected": tick_expected,
        "majors_tick_thread_alive": tick_alive,
        "majors_tick_interval_seconds": tick_interval,
        "majors_tick_last_success_age_seconds": round(tick_success_age, 1) if tick_success_age is not None else None,
        "majors_tick_cycles_completed": tick_status.get("cycles_completed", 0),
        "majors_tick_consecutive_errors": tick_status.get("consecutive_errors", 0),
        "majors_tick_last_error_type": tick_status.get("last_error_type"),
    }
    return (200 if healthy else 503), payload


class CombinedHandler(S3ntinelAPIHandler):
    """Render entrypoint handler on $PORT: honest health on `/` and
    `/health`, the real engine REST API (s3ntinel.api: /api/status,
    /api/watchlist, /api/sniper/execute, ...) everywhere else.

    Previously this server returned health JSON for *every* path and
    never started the API, so the deployed dashboard (polling
    `{VITE_API_URL}/api/status`) could never reach the engine and
    always showed ENGINE OFFLINE with mutations disabled.
    """

    # Set from main() before serve_forever; read by get_health_payload.
    worker_thread = None
    tick_thread = None

    def _send_json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self._set_headers(code)
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_html(self, code, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/" and _setup_enabled():
            # Sandbox preview landing (flag-gated): the bare root would
            # otherwise show health JSON, which renders as a blank page
            # in the preview browser. Production (flag off) is untouched.
            self._send_html(200, _SETUP_LANDING_HTML.encode("utf-8"))
            return
        if self.path.split("?", 1)[0] == "/setup":
            if not _setup_enabled():
                self._send_json(404, {"error": "not found"})
                return
            self._send_html(200, render_setup_html(_SETUP_PATH).encode("utf-8"))
            return
        if self.path in ("/", "/health"):
            code, payload = get_health_payload(
                CombinedHandler.worker_thread,
                tick_thread=CombinedHandler.tick_thread)
            self._send_json(code, payload)
        else:
            super().do_GET()

    def do_POST(self):
        if self.path.split("?", 1)[0] == "/setup":
            if not _setup_enabled():
                self._send_json(404, {"error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length < 0 or length > 65536:
                self._send_json(413, {"error": "payload too large"})
                return
            raw = self.rfile.read(length) if length else b""
            updates, clears = parse_setup_form(raw)
            try:
                summary = _setup_update_env(_SETUP_PATH, updates, clears)
            except ValueError:
                self._send_html(400, render_setup_html(
                    _SETUP_PATH,
                    error="Could not save: a value contained a newline. "
                          "Please re-paste single-line values.",
                ).encode("utf-8"))
                return
            except OSError as e:
                self._send_html(500, render_setup_html(
                    _SETUP_PATH,
                    error=f"Could not save (error type: {type(e).__name__}).",
                ).encode("utf-8"))
                return
            # Counts only — submitted values are never logged or echoed.
            print(f"[setup] saved updated={summary['updated']} "
                  f"cleared={summary['cleared']} ignored={summary['ignored']}")
            self._send_html(200, render_setup_html(
                _SETUP_PATH,
                message="Saved to engine/.env (git-ignored). "
                        "Statuses below are masked previews; values are "
                        "never shown back.",
            ).encode("utf-8"))
            return
        return super().do_POST()

    def do_HEAD(self):
        if self.path in ("/", "/health"):
            code, payload = get_health_payload(
                CombinedHandler.worker_thread,
                tick_thread=CombinedHandler.tick_thread)
            self._send_json(code, payload)
        else:
            self._set_headers(404)

    def log_message(self, format, *args):
        # Quiet logger for ping checks
        pass


# Backwards-compatible alias (older code/tests referenced HealthHandler).
HealthHandler = CombinedHandler


def start_http_server(port: int):
    # ThreadingHTTPServer (audit B5): one slow client must not block
    # every subsequent health check. CombinedHandler serves health on
    # / + /health and the engine REST API on /api/*, same port.
    server = ThreadingHTTPServer(("0.0.0.0", port), CombinedHandler)
    server.daemon_threads = True
    print(f"[render] HTTP API + health server active on port {port}")
    server.serve_forever()


def main():
    port = _parse_port(os.getenv("PORT", "10000"))
    interval = parse_poll_interval(os.getenv("MEME_POLL_INTERVAL"))

    # Local .env (sandbox workflow): fill unset-or-empty process values so
    # keys saved via /setup apply without trampling real platform env.
    _loaded = _apply_setup_env_file(_SETUP_PATH)
    if _loaded:
        print(f"[setup] loaded {_loaded} value(s) from local engine/.env")

    print("=" * 65)
    print("   S3NTINEL 24/7 CONTINUOUS MEME HUNTER (RENDER WORKER)")
    print(f"   HTTP Port: {port} | Poll Interval: {interval}s")
    print("=" * 65)

    # 0. Journal durability (before any writer thread starts): Render's
    # disk is ephemeral, so restore rows archived in Neon, then push
    # anything local not yet archived. Best-effort — a Neon outage
    # must never block startup; periodic worker syncs catch up later.
    try:
        from s3ntinel.config import settings as _settings
        from s3ntinel.db.neon import get_neon_client as _get_neon_client
        _neon = _get_neon_client()
        if _neon.is_configured:
            _journal_path = str(_settings.output_dir / "journal.jsonl")
            _restored = _neon.restore_journal_file(_journal_path)
            _pushed = _neon.sync_journal_file(_journal_path)
            if _restored or _pushed:
                print(f"[render] journal durability: restored {_restored} row(s) "
                      f"from Neon, pushed {_pushed}.")
            else:
                print("[render] journal durability: local journal already in sync.")
    except Exception as _journal_err:
        print(f"[render] journal durability skipped: "
              f"{type(_journal_err).__name__}: {_journal_err}")

    # 0b. Engine-state durability (before any writer thread starts):
    # restore the Neon money/position snapshot when it is newer than
    # the local file — deploys must not reset the wallet to starting
    # equity, orphan open positions, or clear the kill switch.
    try:
        from s3ntinel.config import settings as _settings2
        from s3ntinel.execution.state_snapshot import restore_state_snapshot
        _state_path = _settings2.state_dir / "engine_state.json"
        if restore_state_snapshot(_state_path):
            print("[render] engine state restored from Neon snapshot "
                  "(wallet/positions/kill-switch preserved across deploy).")
    except Exception as _state_err:
        print(f"[render] engine state restore skipped: "
              f"{type(_state_err).__name__}: {_state_err}")

    # 1. Start continuous meme hunter in background thread
    worker_thread = threading.Thread(
        target=run_continuous_meme_worker,
        kwargs={"poll_interval_seconds": interval},
        daemon=True,
        name="MemeHunterWorker"
    )
    CombinedHandler.worker_thread = worker_thread
    worker_thread.start()
    print("[render] Background meme hunter daemon started.")

    # 1b. M6 listing-watch shadow thread: only when LISTING_WATCH_ENABLED
    # (default off; spec §8). Detection/mapping/audit logging only —
    # no paper entries until M6.2, and no order path exists at all.
    if parse_listing_enabled(os.getenv("LISTING_WATCH_ENABLED")):
        listing_interval = _parse_listing_poll(os.getenv("LISTING_POLL_INTERVAL"))
        listing_thread = threading.Thread(
            target=run_listing_watch_loop,
            kwargs={"poll_interval_seconds": listing_interval},
            daemon=True,
            name="ListingWatchWorker",
        )
        listing_thread.start()
        print(f"[render] Listing-watch daemon started (poll {listing_interval}s, shadow).")
    else:
        print("[render] Listing-watch daemon disabled (LISTING_WATCH_ENABLED unset).")

    # 1c. Majors tick thread (Render-resident; GitHub cron demoted to a
    # manual fallback — see docs/RENDER_RUNTIME.md). Same run_daemon_tick
    # and engine-side gates as the old cloud runner; disable with
    # MAJORS_TICK_ENABLED=0 only if deliberately falling back.
    CombinedHandler.tick_thread = None
    if majors_tick_enabled(os.getenv("MAJORS_TICK_ENABLED")):
        tick_interval = parse_tick_interval(os.getenv("MAJORS_TICK_INTERVAL_SECONDS"))
        tick_thread = threading.Thread(
            target=start_daemon,
            kwargs={"interval_seconds": tick_interval},
            daemon=True,
            name="MajorsTickWorker",
        )
        CombinedHandler.tick_thread = tick_thread
        tick_thread.start()
        print(f"[render] Majors tick daemon started (interval {tick_interval}s).")
    else:
        print("[render] Majors tick daemon disabled (MAJORS_TICK_ENABLED off).")

    # 1d. Keepalive self-ping: on Render, ping our own public /health
    # every <15 min so the free instance never idle-spins-down (threads
    # would pause with it). No-op locally (no RENDER_EXTERNAL_URL).
    keepalive_url = _resolve_keepalive_url()
    if keepalive_url:
        ka_interval = _parse_keepalive_interval(os.getenv("KEEPALIVE_INTERVAL_MINUTES"))
        threading.Thread(
            target=_self_ping_loop,
            kwargs={"url": keepalive_url, "interval_minutes": ka_interval},
            daemon=True,
            name="KeepAliveWorker",
        ).start()
        print(f"[render] Keepalive self-ping enabled ({keepalive_url} every {ka_interval} min).")
    else:
        print("[render] Keepalive self-ping disabled (RENDER_EXTERNAL_URL unset).")

    # 2. Start HTTP server (health + engine API) on main thread
    start_http_server(port)


if __name__ == "__main__":
    main()
