"""UI-4 endpoints: panic-exit (multi-position market close) and the
learning-lab governance actions (toggle/analyze/adopt/reject/reset).

Handler tests spin the real ThreadingHTTPServer on an ephemeral port
(pattern from test_ui1/test_ui2) with state files redirected to tmp,
the journal faked, and market candles stubbed. No live network.
"""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import s3ntinel.api as api
from s3ntinel.config import settings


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


class _FakeJournal:
    def __init__(self):
        self.events = []

    def log(self, event, data=None):
        self.events.append((event, data or {}))

    def kinds(self):
        return [e for e, _ in self.events]


class _ILoc:
    def __init__(self, rows):
        self._rows = rows

    def __getitem__(self, i):
        return self._rows[i]


class _Df:
    def __init__(self, close):
        self.iloc = _ILoc([{"close": close}])


def _fake_candles(prices):
    def _get(symbol=None, timeframe=None, limit=None, **_kw):
        value = prices[symbol]
        if isinstance(value, Exception):
            raise value
        return _Df(value)
    return _get


def _expected(entry, close, side_sign, size):
    slip = settings.slippage_pct / 100.0
    exit_p = close * (1.0 - slip) if side_sign > 0 else close * (1.0 + slip)
    if side_sign > 0:
        gross = (exit_p - entry) / entry * size
    else:
        gross = (entry - exit_p) / entry * size
    net = gross - size * (settings.fee_pct / 100.0) * 2.0
    return net, exit_p


class _Server:
    def __init__(self, tmp: Path, seed: dict):
        self.tmp = tmp
        self.seed = seed
        self.journal = _FakeJournal()

    def __enter__(self):
        (self.tmp / "state").mkdir(parents=True, exist_ok=True)
        (self.tmp / "out").mkdir(parents=True, exist_ok=True)
        self.state_path = self.tmp / "state" / "engine_state.json"
        self.state_path.write_text(json.dumps(self.seed), encoding="utf-8")
        self._patches = [
            mock.patch.object(api, "STATE_FILE", self.state_path),
            mock.patch.object(api, "journal", self.journal),
            mock.patch.object(settings, "state_dir", self.tmp / "state"),
            mock.patch.object(settings, "output_dir", self.tmp / "out"),
        ]
        for patcher in self._patches:
            patcher.start()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        for patcher in self._patches:
            patcher.stop()

    def final_state(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))


def _pos(symbol, side, entry, size, risk=1.0):
    return {"symbol": symbol, "side": side, "entry_price": entry,
            "size_usd": size, "risk_usd": risk, "current_stop": entry * 0.98}


class TestPanicExit(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_closes_all_positions_at_market(self):
        seed = {"kill_switch": False, "wallet_balance": 100.0,
                "active_positions": [_pos("BTCUSDT", "LONG", 100.0, 50.0, 2.0),
                                     _pos("ETHUSDT", "SHORT", 200.0, 40.0, 1.0)],
                "active_position": None, "pending_signal": {"symbol": "SOLUSDT"}}
        prices = {"BTCUSDT": 110.0, "ETHUSDT": 180.0}
        with _Server(self.tmp, seed) as srv, \
                mock.patch("s3ntinel.core.market_data.get_market_candles", _fake_candles(prices)):
            status, body = _call(srv.port, "POST", "/api/panic-exit", {})
            final = srv.final_state()
            events = srv.journal.events
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "success")
        self.assertEqual({c["symbol"] for c in body["closed"]}, {"BTCUSDT", "ETHUSDT"})
        self.assertEqual(body["failed"], [])
        self.assertTrue(body["kill_switch"])
        net_btc, exit_btc = _expected(100.0, 110.0, 1, 50.0)
        net_eth, exit_eth = _expected(200.0, 180.0, -1, 40.0)
        wallet = round(round(100.0 + net_btc, 2) + net_eth, 2)
        self.assertEqual(final["wallet_balance"], wallet)
        self.assertEqual(final["active_positions"], [])
        self.assertIsNone(final["active_position"])
        self.assertIsNone(final["pending_signal"])
        self.assertTrue(final["kill_switch"])
        closed_btc = next(c for c in body["closed"] if c["symbol"] == "BTCUSDT")
        self.assertEqual(closed_btc["exit_price"], round(exit_btc, 2))
        self.assertEqual(closed_btc["pnl_usd"], round(net_btc, 2))
        closes = [d for e, d in events if e == "POSITION_CLOSED"]
        self.assertEqual(len(closes), 2)
        self.assertTrue(all(d["exit_reason"] == "panic_exit" for d in closes))
        emerg = [d for e, d in events if e == "EMERGENCY_KILL_SWITCH"]
        self.assertEqual(len(emerg), 1)
        self.assertEqual(emerg[0]["closed_count"], 2)
        self.assertEqual(emerg[0]["failed"], [])

    def test_unpriced_position_survives_visibly(self):
        seed = {"kill_switch": False, "wallet_balance": 100.0,
                "active_positions": [_pos("BTCUSDT", "LONG", 100.0, 50.0),
                                     _pos("ETHUSDT", "LONG", 200.0, 40.0)],
                "active_position": None, "pending_signal": None}
        prices = {"BTCUSDT": 105.0, "ETHUSDT": RuntimeError("feed down")}
        with _Server(self.tmp, seed) as srv, \
                mock.patch("s3ntinel.core.market_data.get_market_candles", _fake_candles(prices)):
            status, body = _call(srv.port, "POST", "/api/panic-exit", {})
            final = srv.final_state()
        self.assertEqual(status, 200)
        self.assertEqual([c["symbol"] for c in body["closed"]], ["BTCUSDT"])
        self.assertEqual(body["failed"], ["ETHUSDT"])
        self.assertIn("remain open", body["message"])
        self.assertEqual([p["symbol"] for p in final["active_positions"]], ["ETHUSDT"])
        self.assertEqual(final["active_position"]["symbol"], "ETHUSDT")
        self.assertTrue(final["kill_switch"])

    def test_no_positions_still_stops(self):
        seed = {"kill_switch": False, "wallet_balance": 100.0,
                "active_positions": [], "active_position": None, "pending_signal": None}
        with _Server(self.tmp, seed) as srv:
            status, body = _call(srv.port, "POST", "/api/panic-exit", {})
            final = srv.final_state()
        self.assertEqual(status, 200)
        self.assertEqual(body["closed"], [])
        self.assertEqual(body["failed"], [])
        self.assertIn("0 position(s)", body["message"])
        self.assertTrue(final["kill_switch"])

    def test_legacy_active_position_closed(self):
        seed = {"kill_switch": False, "wallet_balance": 100.0,
                "active_positions": [],
                "active_position": _pos("SOLUSDT", "LONG", 50.0, 25.0),
                "pending_signal": None}
        prices = {"SOLUSDT": 55.0}
        with _Server(self.tmp, seed) as srv, \
                mock.patch("s3ntinel.core.market_data.get_market_candles", _fake_candles(prices)):
            status, body = _call(srv.port, "POST", "/api/panic-exit", {})
            final = srv.final_state()
        self.assertEqual(status, 200)
        self.assertEqual([c["symbol"] for c in body["closed"]], ["SOLUSDT"])
        self.assertEqual(final["active_positions"], [])
        self.assertIsNone(final["active_position"])


class TestLearningActions(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.seed = {"kill_switch": False, "wallet_balance": 100.0,
                     "active_positions": [], "active_position": None,
                     "pending_signal": None}

    def tearDown(self):
        self._tmp.cleanup()

    def _write_losing_trades(self):
        rows = [{"event": "POSITION_CLOSED",
                 "data": {"symbol": "ETHUSDT", "pnl_r": -1.0, "vol_spike": 1.1}}
                for _ in range(2)]
        (self.tmp / "out").mkdir(parents=True, exist_ok=True)
        (self.tmp / "out" / "journal.jsonl").write_text(
            "\n".join(json.dumps(r) for r in rows), encoding="utf-8")

    def test_toggle_persists(self):
        with _Server(self.tmp, self.seed) as srv:
            status, body = _call(srv.port, "POST", "/api/brain/learning/toggle", {"enabled": True})
            self.assertEqual(status, 200)
            self.assertTrue(body["learning_enabled"])
            status, state = _call(srv.port, "GET", "/api/brain/learning")
            self.assertEqual(status, 200)
            self.assertTrue(state["learning_enabled"])

    def test_analyze_empty_then_detects_pattern(self):
        with _Server(self.tmp, self.seed) as srv:
            status, body = _call(srv.port, "POST", "/api/brain/learning/analyze", {})
            self.assertEqual(status, 200)
            self.assertEqual(body["insights"], [])
            self._write_losing_trades()
            status, body = _call(srv.port, "POST", "/api/brain/learning/analyze", {})
            self.assertEqual(status, 200)
            ids = {i["insight_id"]: i for i in body["insights"]}
            self.assertIn("INSIGHT-VOL-01", ids)
            self.assertEqual(ids["INSIGHT-VOL-01"]["status"], "PROPOSED")

    def test_adopt_reject_flow_and_prompt(self):
        self._write_losing_trades()
        with _Server(self.tmp, self.seed) as srv:
            _call(srv.port, "POST", "/api/brain/learning/analyze", {})
            status, body = _call(srv.port, "POST", "/api/brain/learning/adopt",
                                 {"insight_id": "INSIGHT-VOL-01"})
            self.assertTrue(body["adopted"])
            status, body = _call(srv.port, "POST", "/api/brain/learning/adopt",
                                 {"insight_id": "NOPE-404"})
            self.assertFalse(body["adopted"])
            _call(srv.port, "POST", "/api/brain/learning/toggle", {"enabled": True})
            _status, state = _call(srv.port, "GET", "/api/brain/learning")
            by_id = {i["insight_id"]: i for i in state["insights"]}
            self.assertEqual(by_id["INSIGHT-VOL-01"]["status"], "ADOPTED")
            self.assertIn("VETO", state["prompt_addon"])
            status, body = _call(srv.port, "POST", "/api/brain/learning/reject",
                                 {"insight_id": "INSIGHT-VOL-01"})
            self.assertTrue(body["rejected"])
            _status, state = _call(srv.port, "GET", "/api/brain/learning")
            by_id = {i["insight_id"]: i for i in state["insights"]}
            self.assertEqual(by_id["INSIGHT-VOL-01"]["status"], "REJECTED")

    def test_reset_restores_baseline(self):
        self._write_losing_trades()
        with _Server(self.tmp, self.seed) as srv:
            _call(srv.port, "POST", "/api/brain/learning/analyze", {})
            _call(srv.port, "POST", "/api/brain/learning/toggle", {"enabled": True})
            status, _body = _call(srv.port, "POST", "/api/brain/learning/reset", {})
            self.assertEqual(status, 200)
            _status, state = _call(srv.port, "GET", "/api/brain/learning")
            self.assertEqual(state["insights"], [])
            self.assertFalse(state["learning_enabled"])


if __name__ == "__main__":
    unittest.main()
