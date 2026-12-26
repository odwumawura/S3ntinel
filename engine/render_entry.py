import os
import sys
import threading
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone

# Ensure engine path is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from s3ntinel.modes.sniper import worker as meme_worker
from s3ntinel.modes.sniper.worker import parse_poll_interval, run_continuous_meme_worker


def _parse_port(raw: str | None) -> int:
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return 10000


def get_health_payload(worker_thread=None, now: float | None = None) -> tuple[int, dict]:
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
    healthy = thread_alive and fresh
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
    }
    return (200 if healthy else 503), payload


class HealthHandler(BaseHTTPRequestHandler):
    # Set from main() before serve_forever; read by get_health_payload.
    worker_thread = None

    def do_GET(self):
        code, payload = get_health_payload(HealthHandler.worker_thread)
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):
        code, payload = get_health_payload(HealthHandler.worker_thread)
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()

    def log_message(self, format, *args):
        # Quiet logger for ping checks
        pass


def start_http_server(port: int):
    # ThreadingHTTPServer (audit B5): one slow client must not block
    # every subsequent health check.
    server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    server.daemon_threads = True
    print(f"[render] HTTP Health server active on port {port}")
    server.serve_forever()


def main():
    port = _parse_port(os.getenv("PORT", "10000"))
    interval = parse_poll_interval(os.getenv("MEME_POLL_INTERVAL"))

    print("=" * 65)
    print("   S3NTINEL 24/7 CONTINUOUS MEME HUNTER (RENDER WORKER)")
    print(f"   HTTP Port: {port} | Poll Interval: {interval}s")
    print("=" * 65)

    # 1. Start continuous meme hunter in background thread
    worker_thread = threading.Thread(
        target=run_continuous_meme_worker,
        kwargs={"poll_interval_seconds": interval},
        daemon=True,
        name="MemeHunterWorker"
    )
    HealthHandler.worker_thread = worker_thread
    worker_thread.start()
    print("[render] Background meme hunter daemon started.")

    # 2. Start HTTP server on main thread for Render health check
    start_http_server(port)


if __name__ == "__main__":
    main()
