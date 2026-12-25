import os
import sys
import threading
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timezone

# Ensure engine path is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from s3ntinel.modes.sniper.worker import run_continuous_meme_worker


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        payload = {
            "status": "HEALTHY",
            "service": "s3ntinel-render-worker",
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "poll_interval_seconds": int(os.getenv("MEME_POLL_INTERVAL", "25")),
            "worker_active": True,
        }
        self.wfile.write(json.dumps(payload).encode("utf-8"))

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, format, *args):
        # Quiet logger for ping checks
        pass


def start_http_server(port: int):
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    print(f"[render] HTTP Health server active on port {port}")
    server.serve_forever()


def main():
    port = int(os.getenv("PORT", "10000"))
    interval = int(os.getenv("MEME_POLL_INTERVAL", "25"))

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
    worker_thread.start()
    print("[render] Background meme hunter daemon started.")

    # 2. Start HTTP server on main thread for Render health check
    start_http_server(port)


if __name__ == "__main__":
    main()
