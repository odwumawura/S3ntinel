"""Hunt shows only proper (SAFE) coins (owner request 2026-12-31).

The dashboard hunt list mixed SAFE with CAUTION tokens. The engine
endpoint now filters to SAFE before responding (so the dashboard
top-5 is never diluted); the dashboard re-filters for its backup
source. Telegram radar uses the hunter module directly and keeps
its own behaviour.
"""
import json
import threading
import unittest
import urllib.request
from http.server import HTTPServer
from types import SimpleNamespace
from unittest import mock

from s3ntinel import api


def _tok(symbol, risk):
    return SimpleNamespace(
        risk_level=risk,
        to_dict=lambda: {"symbol": symbol, "risk_level": risk})


class TestHuntSafeFilter(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()

    def _get_hunt(self, fake_tokens):
        with mock.patch(
                "s3ntinel.modes.sniper.hunter.hunt_safe_memecoins",
                return_value=fake_tokens):
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}/api/sniper/hunt") as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_only_safe_returned(self):
        status, body = self._get_hunt([
            _tok("SAFEONE", "SAFE"), _tok("CAUT", "CAUTION"),
            _tok("SAFETWO", "SAFE"), _tok("RUG", "CRITICAL_RUG"),
            _tok("LOWCASE", "safe"), _tok("NONE", None),
        ])
        self.assertEqual(status, 200)
        symbols = [t["symbol"] for t in body["hunted_tokens"]]
        self.assertEqual(symbols, ["SAFEONE", "SAFETWO", "LOWCASE"])

    def test_no_safe_returns_empty_not_error(self):
        status, body = self._get_hunt([_tok("CAUT", "CAUTION")])
        self.assertEqual(status, 200)
        self.assertEqual(body["hunted_tokens"], [])


if __name__ == "__main__":
    unittest.main()
