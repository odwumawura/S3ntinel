from __future__ import annotations
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from s3ntinel.config import settings
from s3ntinel.core.collectors import collect_all_evidence
from s3ntinel.core.radar import classify_regime, compute_signals, find_contradictions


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

                payload = {
                    "status": "online",
                    "signals": sig,
                    "regime": regime,
                    "contradictions": contradictions,
                    "evidence": [e.to_dict() for e in evidence],
                }
                self._set_headers(200)
                self.wfile.write(json.dumps(payload).encode("utf-8"))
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

        elif self.path == "/api/report":
            report_path = settings.output_dir / "report.md"
            content = ""
            if report_path.exists():
                content = report_path.read_text(encoding="utf-8")
            self._set_headers(200)
            self.wfile.write(json.dumps({"report": content}).encode("utf-8"))

        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Not found"}).encode("utf-8"))


def start_api_server(host: str = "0.0.0.0", port: int = 8000):
    server = HTTPServer((host, port), S3ntinelAPIHandler)
    print(f"[api] S3ntinel REST API live on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    start_api_server()
