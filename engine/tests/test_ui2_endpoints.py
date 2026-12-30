"""UI-2 endpoints: kill-switch, price alerts, derived notifications, chat.

Handler tests spin the real ThreadingHTTPServer on an ephemeral port
(pattern from test_ui1_endpoints) with state files redirected to tmp.
Pure store/builder logic is tested directly. No live network.
"""
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import s3ntinel.api as api
from s3ntinel.execution.notifications import (
    NotificationReadStore, build_notifications)
from s3ntinel.execution.price_alerts import PriceAlertStore


def _call(port, method, path, body=None):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", method=method,
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


class _Server:
    def __init__(self, tmp: Path):
        self.tmp = tmp

    def __enter__(self):
        self._patches = [
            mock.patch.object(api, "STATE_FILE", self.tmp / "engine_state.json"),
            mock.patch.object(api, "_ALERTS_PATH", self.tmp / "price_alerts.json"),
            mock.patch.object(api, "_NOTIF_READS_PATH", self.tmp / "notification_reads.json"),
        ]
        for patcher in self._patches:
            patcher.start()
        (self.tmp / "engine_state.json").write_text(json.dumps({
            "kill_switch": False, "wallet_balance": 100.0,
            "active_positions": [], "pending_signal": {"symbol": "ETHUSDT"},
        }), encoding="utf-8")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self.port

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        for patcher in self._patches:
            patcher.stop()


class TestKillSwitch(unittest.TestCase):
    def test_engage_clears_pending_and_disengage_restores(self):
        with tempfile.TemporaryDirectory() as d, _Server(Path(d)) as port:
            status, body = _call(port, "POST", "/api/kill-switch", {"enabled": True})
            self.assertEqual(status, 200)
            self.assertTrue(body["kill_switch"])
            self.assertIsNone(body["state"]["pending_signal"])
            self.assertTrue(body["state"]["kill_switch"])

            status, body = _call(port, "POST", "/api/kill-switch", {"enabled": False})
            self.assertEqual(status, 200)
            self.assertFalse(body["state"]["kill_switch"])

    def test_requires_bool(self):
        with tempfile.TemporaryDirectory() as d, _Server(Path(d)) as port:
            for bad in ({}, {"enabled": "yes"}, {"enabled": 1}):
                status, body = _call(port, "POST", "/api/kill-switch", bad)
                self.assertEqual(status, 400, bad)
                self.assertEqual(body["error"], "invalid_request")


class TestAlertsHttp(unittest.TestCase):
    def test_crud_roundtrip(self):
        with tempfile.TemporaryDirectory() as d, _Server(Path(d)) as port:
            status, body = _call(port, "POST", "/api/alerts",
                                 {"symbol": "ETHUSDT", "condition": "above", "threshold": 3600})
            self.assertEqual(status, 200)
            alert_id = body["alert"]["id"]

            status, body = _call(port, "GET", "/api/alerts")
            self.assertEqual([a["id"] for a in body["alerts"]], [alert_id])

            status, body = _call(port, "DELETE", f"/api/alerts?id={alert_id}")
            self.assertEqual(status, 200)
            self.assertTrue(body["deleted"])

            status, body = _call(port, "GET", "/api/alerts")
            self.assertEqual(body["alerts"], [])

    def test_validation_and_missing_id(self):
        with tempfile.TemporaryDirectory() as d, _Server(Path(d)) as port:
            status, body = _call(port, "POST", "/api/alerts",
                                 {"symbol": "DOGEUSDT", "condition": "above", "threshold": 1})
            self.assertEqual(status, 400)
            status, _body = _call(port, "DELETE", "/api/alerts")
            self.assertEqual(status, 400)


class TestPriceAlertStore(unittest.TestCase):
    def test_check_fires_once_above_and_below(self):
        with tempfile.TemporaryDirectory() as d:
            store = PriceAlertStore(Path(d) / "a.json")
            store.create("ETHUSDT", "above", 3600)
            store.create("BTCUSDT", "below", 90000)
            store.create("SOLUSDT", "above", 300)  # never breached here

            fired = store.check({"ETHUSDT": 3650.0, "BTCUSDT": 88000.0, "SOLUSDT": 210.0})
            self.assertEqual({a["symbol"] for a in fired}, {"ETHUSDT", "BTCUSDT"})
            eth = next(a for a in fired if a["symbol"] == "ETHUSDT")
            self.assertEqual(eth["fired_price"], 3650.0)

            # Second check: already fired -> no refire.
            self.assertEqual(store.check({"ETHUSDT": 3700.0, "BTCUSDT": 87000.0}), [])
            statuses = {a["symbol"]: a["status"] for a in store.list_alerts()}
            self.assertEqual(statuses["SOLUSDT"], "active")

    def test_create_validation(self):
        with tempfile.TemporaryDirectory() as d:
            store = PriceAlertStore(Path(d) / "a.json")
            with self.assertRaises(ValueError):
                store.create("ETHUSDT", "sideways", 10)
            with self.assertRaises(ValueError):
                store.create("ETHUSDT", "above", -5)
            with self.assertRaises(ValueError):
                store.create("ETHUSDT", "above", "soon")


class TestNotifications(unittest.TestCase):
    ENTRIES = [
        {"timestamp": "2026-12-29T01:00:00+00:00", "event": "SIGNAL_PREPARED",
         "data": {"symbol": "ETHUSDT", "side": "LONG", "price": 3442.5,
                  "stop_loss": 3381.2, "risk_usd": 1.0}},
        {"timestamp": "2026-12-29T02:00:00+00:00", "event": "POSITION_CLOSED",
         "data": {"symbol": "ETHUSDT", "pnl_usd": 2.5}},
        {"timestamp": "2026-12-29T03:00:00+00:00", "event": "BRAIN_REVIEW",
         "data": {"symbol": "BTCUSDT"}},
        {"timestamp": "2026-12-29T04:00:00+00:00", "event": "PRICE_ALERT_FIRED",
         "data": {"symbol": "SOLUSDT", "condition": "above", "threshold": 220.0,
                  "fired_price": 224.1}},
    ]

    def test_build_maps_filters_and_orders(self):
        items = build_notifications(self.ENTRIES, set(), limit=30)
        self.assertEqual(len(items), 3)  # BRAIN_REVIEW not noteworthy
        self.assertEqual(items[0]["kind"], "PRICE_ALERT_FIRED")  # newest first
        self.assertEqual(items[0]["page"], "watchlist")
        self.assertIn("SOLUSDT", items[0]["title"])
        closed = next(n for n in items if n["kind"] == "POSITION_CLOSED")
        self.assertIn("+$2.50", closed["body"])
        signal = next(n for n in items if n["kind"] == "SIGNAL_PREPARED")
        self.assertEqual(signal["page"], "home")
        self.assertTrue(all(not n["read"] for n in items))

    def test_read_store_roundtrip_and_handler(self):
        with tempfile.TemporaryDirectory() as d:
            store = NotificationReadStore(Path(d) / "reads.json")
            items = build_notifications(self.ENTRIES, set(), limit=30)
            store.mark([items[0]["id"]])
            reread = build_notifications(self.ENTRIES, store.load(), limit=30)
            self.assertTrue(reread[0]["read"])
            self.assertFalse(reread[1]["read"])

    def test_handler_unread_and_mark_all(self):
        with tempfile.TemporaryDirectory() as d, _Server(Path(d)) as port:
            with mock.patch("s3ntinel.modes.sniper.gate.read_journal_entries",
                            return_value=(self.ENTRIES, 0)):
                status, body = _call(port, "GET", "/api/notifications")
                self.assertEqual(status, 200)
                self.assertEqual(body["unread_count"], 3)

                status, body = _call(port, "POST", "/api/notifications/read", {"all": True})
                self.assertEqual(status, 200)
                self.assertEqual(body["unread_count"], 0)

                status, body = _call(port, "POST", "/api/notifications/read", {"ids": "nope"})
                self.assertEqual(status, 400)


class _FakeProvider:
    def __init__(self):
        self.calls = []

    def complete_json(self, system, user):
        self.calls.append((system, user))
        return {"reply": "All calm — balance is in the snapshot."}


class TestChatEndpoint(unittest.TestCase):
    def setUp(self):
        api._CHAT_LAST_AT = 0.0

    def test_unconfigured_without_key(self):
        with tempfile.TemporaryDirectory() as d, _Server(Path(d)) as port:
            with mock.patch.dict(os.environ, {"LLM_API_KEY": ""}):
                status, body = _call(port, "POST", "/api/chat", {"message": "hello"})
            self.assertEqual(status, 503)
            self.assertEqual(body["error"], "llm_not_configured")

    def test_configured_reply_and_context_allowlist(self):
        fake = _FakeProvider()
        with tempfile.TemporaryDirectory() as d, _Server(Path(d)) as port:
            with mock.patch.dict(os.environ, {"LLM_API_KEY": "test-key"}), \
                    mock.patch("s3ntinel.brain.provider.get_llm_provider", return_value=fake):
                status, body = _call(port, "POST", "/api/chat",
                                     {"message": "how is my balance?", "detail": "detailed"})
            self.assertEqual(status, 200)
            self.assertEqual(body["reply"], "All calm — balance is in the snapshot.")
            system, user = fake.calls[0]
            self.assertIn("never invent", system)
            payload = json.loads(user)
            self.assertEqual(payload["user_message"], "how is my balance?")
            self.assertIn("wallet_balance_usd", payload["engine_state"])
            # No secrets in the snapshot.
            self.assertNotIn("test-key", user)
            self.assertNotIn("api_key", user.lower())

    def test_throttle_and_validation(self):
        fake = _FakeProvider()
        with tempfile.TemporaryDirectory() as d, _Server(Path(d)) as port:
            with mock.patch.dict(os.environ, {"LLM_API_KEY": "test-key"}), \
                    mock.patch("s3ntinel.brain.provider.get_llm_provider", return_value=fake):
                status, _ = _call(port, "POST", "/api/chat", {"message": "x"})  # too short? no: len 1 ok
                self.assertEqual(status, 200)
                status, body = _call(port, "POST", "/api/chat", {"message": "again"})
                self.assertEqual(status, 429)
                self.assertEqual(body["error"], "rate_limited")
            api._CHAT_LAST_AT = 0.0
            status, body = _call(port, "POST", "/api/chat", {"message": "y" * 501})
            self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
