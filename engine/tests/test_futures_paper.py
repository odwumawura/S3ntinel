"""Phase D1 futures: venue abstraction (OKX primary, Bitget
failover), paper simulator (leverage/fees/funding/liquidation),
evidence + journal exclusions, and the HTTP endpoints. No network:
venue transport is faked at the `_fetch_json` seam and snapshots
are injected at the engine/API seams."""
from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from s3ntinel.config import settings
from s3ntinel.execution import futures, venues
from s3ntinel.execution.futures import (
    crossed_liquidation, funding_payment, futures_evidence,
    intervals_elapsed, liquidation_price, open_position, close_position,
    mark_positions, price_pnl, sanitize_leverage, sanitize_margin,
    sanitize_side)
from s3ntinel.execution.journal import (
    ExecutionJournal, merge_journal_summary, summarize_journal)
from s3ntinel.execution.reflection import build_postmortems


T0 = 1_700_000_000.0
H8 = 8 * 3600.0


class TestVenueParsers(unittest.TestCase):
    def test_okx_last(self):
        p = {"data": [{"last": "101234.5"}]}
        self.assertEqual(venues.parse_okx_last(p), 101234.5)
        self.assertIsNone(venues.parse_okx_last({"data": []}))
        self.assertIsNone(venues.parse_okx_last({"data": [{"last": True}]}))
        self.assertIsNone(venues.parse_okx_last("garbage"))
        self.assertIsNone(venues.parse_okx_last(None))

    def test_okx_funding_production_shape(self):
        p = {"data": [{"fundingRate": "0.0001",
                       "nextFundingTime": "1700000000000"}]}
        rate, nxt = venues.parse_okx_funding(p)
        self.assertEqual(rate, 0.0001)
        self.assertTrue(nxt and nxt.startswith("2023-11-14"))
        self.assertEqual(venues.parse_okx_funding(None), (None, None))

    def test_okx_open_interest(self):
        p = {"data": [{"oiUsd": "1234567.8"}]}
        self.assertEqual(venues.parse_okx_open_interest(p), 1234567.8)
        self.assertIsNone(venues.parse_okx_open_interest({"data": [{"oi": "5"}]}))

    def test_bitget_shapes(self):
        self.assertEqual(
            venues.parse_bitget_last({"data": [{"lastPr": "999.5"}]}), 999.5)
        self.assertEqual(
            venues.parse_bitget_funding({"data": {"fundingRate": "0.0002"}}), 0.0002)
        self.assertEqual(venues.parse_bitget_open_interest(
            {"data": [{"openInterestUsd": "42.5"}]}), 42.5)
        self.assertEqual(venues.parse_bitget_open_interest(
            {"data": {"openInterestList": [{"openInterestUsd": "7"}]}}), 7.0)
        self.assertIsNone(venues.parse_bitget_open_interest({"data": []}))
        self.assertIsNone(venues.parse_bitget_open_interest(None))

    def test_normalize_instrument(self):
        self.assertEqual(venues.normalize_instrument("BTCUSDT"), "BTC")
        self.assertEqual(venues.normalize_instrument("BTC-USDT-SWAP"), "BTC")
        self.assertEqual(venues.normalize_instrument(" eth-usdt "), "ETH")
        self.assertEqual(venues.normalize_instrument("BTC"), "BTC")
        self.assertIsNone(venues.normalize_instrument("BTC-USD-SWAP"))
        self.assertIsNone(venues.normalize_instrument("DOGE"))
        self.assertIsNone(venues.normalize_instrument(123))
        self.assertIsNone(venues.normalize_instrument(None))


def _router_okx_good(url):
    if "funding-rate" in url:
        return {"data": [{"fundingRate": "0.0001", "nextFundingTime": "1700006400000"}]}
    if "open-interest" in url:
        return {"data": [{"oiUsd": "5000000"}]}
    if "instId=BTC-USDT-SWAP" in url:
        return {"data": [{"last": "100000"}]}
    if "instId=BTC-USDT" in url:
        return {"data": [{"last": "99900"}]}
    raise AssertionError(f"unexpected url {url}")


class TestSnapshotFailover(unittest.TestCase):
    def test_okx_primary_and_basis(self):
        with mock.patch.object(venues, "_fetch_json", side_effect=_router_okx_good):
            snap = venues.get_snapshot("BTCUSDT")
        self.assertTrue(snap["available"])
        self.assertEqual(snap["price_usd"], 100000.0)
        self.assertEqual(snap["funding_rate"], 0.0001)
        self.assertEqual(snap["open_interest_usd"], 5000000.0)
        self.assertEqual(snap["spot_price_usd"], 99900.0)
        self.assertEqual(round(snap["basis_bps"], 2),
                         round((100000 - 99900) / 99900 * 10000, 2))
        self.assertEqual(snap["sources"]["price"], "okx")
        self.assertEqual(snap["funding_interval_hours"], 8)

    def test_bitget_fills_missing_price(self):
        def router(url):
            if "okx.com" in url and "ticker" in url and "SWAP" in url:
                raise ConnectionError("down")
            if "okx.com" in url:
                return _router_okx_good(url)
            if "api.bitget.com" in url and "ticker" in url:
                return {"data": [{"lastPr": "100050"}]}
            raise AssertionError(url)
        with mock.patch.object(venues, "_fetch_json", side_effect=router):
            snap = venues.get_snapshot("BTC")
        self.assertEqual(snap["price_usd"], 100050.0)
        self.assertEqual(snap["sources"]["price"], "bitget")
        self.assertEqual(snap["funding_rate"], 0.0001)  # okx funding still used

    def test_all_down_fail_soft(self):
        with mock.patch.object(venues, "_fetch_json",
                               side_effect=ConnectionError("down")):
            snap = venues.get_snapshot("ETH")
        self.assertFalse(snap["available"])
        self.assertIsNone(snap["price_usd"])
        self.assertIsNone(snap["basis_bps"])
        self.assertTrue(snap["errors"])

    def test_unknown_instrument(self):
        snap = venues.get_snapshot("DOGE")
        self.assertFalse(snap["available"])
        self.assertIn("unknown_instrument", snap["errors"])


class TestSanitizers(unittest.TestCase):
    def test_leverage_bounds(self):
        self.assertEqual(sanitize_leverage(1), 1.0)
        self.assertEqual(sanitize_leverage(3), 3.0)
        self.assertEqual(sanitize_leverage(2.5), 2.5)
        self.assertIsNone(sanitize_leverage(3.01))
        self.assertIsNone(sanitize_leverage(0))
        self.assertIsNone(sanitize_leverage(-1))
        self.assertIsNone(sanitize_leverage(True))
        self.assertIsNone(sanitize_leverage(float("nan")))
        self.assertIsNone(sanitize_leverage(float("inf")))
        self.assertIsNone(sanitize_leverage("2"))

    def test_margin_bounds(self):
        self.assertEqual(sanitize_margin(1000), 1000.0)
        self.assertEqual(sanitize_margin(0.5), 0.5)
        self.assertIsNone(sanitize_margin(1000.01))
        self.assertIsNone(sanitize_margin(0))
        self.assertIsNone(sanitize_margin(True))
        self.assertIsNone(sanitize_margin(None))

    def test_side(self):
        self.assertEqual(sanitize_side("LONG"), "long")
        self.assertEqual(sanitize_side(" short "), "short")
        self.assertIsNone(sanitize_side("buy"))
        self.assertIsNone(sanitize_side(1))


class TestEngineMath(unittest.TestCase):
    def test_price_pnl(self):
        self.assertEqual(price_pnl(100, 110, "long", 1000), 100.0)
        self.assertEqual(price_pnl(100, 110, "short", 1000), -100.0)
        self.assertEqual(price_pnl(100, 50, "short", 200), 100.0)

    def test_funding_signs(self):
        # positive rate: longs pay, shorts receive
        self.assertEqual(funding_payment("long", 0.001, 1000, 1), -1.0)
        self.assertEqual(funding_payment("short", 0.001, 1000, 1), 1.0)
        # negative rate flips
        self.assertEqual(funding_payment("long", -0.001, 1000, 2), 2.0)
        self.assertEqual(funding_payment("long", 0.001, 1000, 0), 0.0)

    def test_intervals_floor(self):
        self.assertEqual(intervals_elapsed(T0, T0 + H8 - 1), 0)
        self.assertEqual(intervals_elapsed(T0, T0 + H8), 1)
        self.assertEqual(intervals_elapsed(T0, T0 + 2 * H8 + 5), 2)
        self.assertEqual(intervals_elapsed(T0, T0 - 100), 0)

    def test_liquidation_price(self):
        # 1x long: distance 1 - 0.005 -> liq near zero price
        self.assertAlmostEqual(liquidation_price(100, "long", 1), 0.5, places=6)
        # 3x long: 1 - (1/3 - 0.005) = 0.671666...
        self.assertAlmostEqual(liquidation_price(100, "long", 3),
                               100 * (1 - (1 / 3 - 0.005)), places=6)
        self.assertAlmostEqual(liquidation_price(100, "short", 3),
                               100 * (1 + (1 / 3 - 0.005)), places=6)
        self.assertTrue(crossed_liquidation(60, "long", 67.16))
        self.assertFalse(crossed_liquidation(70, "long", 67.16))
        self.assertTrue(crossed_liquidation(140, "short", 132.8))


class TestEngineFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "futures_state.json"
        p = mock.patch.object(futures, "_state_path", lambda: self.path)
        p.start()
        self.addCleanup(p.stop)

    def _open(self, **kw):
        base = dict(instrument="BTC", side="long", leverage=1.0,
                    margin_usd=1000.0, price=100.0, now_ts=T0)
        base.update(kw)
        return open_position(**base)

    def test_open_happy_and_payload(self):
        pos, payload = self._open(leverage=2.0, margin_usd=100.0)
        self.assertEqual(pos["notional_usd"], 200.0)
        self.assertAlmostEqual(pos["entry_fee_usd"], 0.1)  # 200 * 0.05%
        self.assertTrue(payload["futures_paper"])
        self.assertEqual(payload["position_id"], "FUT-1")
        st = futures.get_futures_state()
        self.assertEqual(st["positions"][0]["status"], "OPEN")

    def test_open_guards(self):
        with self.assertRaises(ValueError):
            self._open(leverage=3.5)
        with self.assertRaises(ValueError):
            self._open(margin_usd=2000.0)
        with self.assertRaises(ValueError):
            self._open(side="buy")
        with self.assertRaises(ValueError):
            self._open(price=None)
        self._open()
        with self.assertRaises(ValueError):  # duplicate instrument
            self._open(leverage=1.0)

    def test_max_open_positions(self):
        for i in range(5):
            self._open(instrument=f"INST{i}")
        with self.assertRaises(ValueError):
            self._open(instrument="INST6")

    def test_manual_close_math(self):
        pos, _ = self._open()
        closed, payload = close_position(pos["id"], price=110.0,
                                         funding_rate=0.0, now_ts=T0 + 3600)
        self.assertEqual(closed["status"], "CLOSED")
        self.assertAlmostEqual(closed["price_pnl_usd"], 100.0)
        self.assertAlmostEqual(closed["exit_fee_usd"], 0.5)
        self.assertAlmostEqual(payload["fees_usd"], 1.0)
        self.assertAlmostEqual(payload["net_pnl_usd"], 99.0)
        self.assertTrue(payload["futures_paper"])
        with self.assertRaises(ValueError):  # double close
            close_position(pos["id"], price=110.0, funding_rate=0.0, now_ts=T0 + 3601)

    def test_close_unknown(self):
        with self.assertRaises(ValueError):
            close_position("FUT-99", price=100.0, funding_rate=0.0, now_ts=T0)

    def test_funding_accrual_on_mark(self):
        pos, _ = self._open()  # long, notional 1000
        snaps = {"BTC": {"price_usd": 100.0, "funding_rate": 0.001}}
        events = mark_positions(snaps, now_ts=T0 + H8 + 1)
        self.assertEqual(events, [])
        st = futures.get_futures_state()
        p = st["positions"][0]
        self.assertAlmostEqual(p["funding_usd"], -1.0)  # long pays
        self.assertEqual(p["last_accrual_ts"], T0 + H8)
        # +7h more: no new interval
        mark_positions(snaps, now_ts=T0 + H8 + 7 * 3600)
        self.assertAlmostEqual(futures.get_futures_state()["positions"][0]["funding_usd"], -1.0)
        # close after 2 intervals total: funding lands in net
        closed, payload = close_position(pos["id"], price=100.0,
                                         funding_rate=0.001, now_ts=T0 + 2 * H8 + 10)
        self.assertAlmostEqual(payload["funding_usd"], -2.0)
        self.assertAlmostEqual(payload["net_pnl_usd"], -1.0 - 2.0)  # fees 1.0 + funding -2

    def test_short_receives_funding(self):
        pos, _ = self._open(side="short", margin_usd=100.0)
        closed, payload = close_position(pos["id"], price=100.0,
                                         funding_rate=0.001, now_ts=T0 + 2 * H8)
        self.assertAlmostEqual(payload["funding_usd"], 0.2)  # 0.001*100*2

    def test_liquidation_on_mark(self):
        pos, _ = self._open(leverage=3.0, margin_usd=100.0)
        liq = liquidation_price(100, "long", 3.0)
        snaps = {"BTC": {"price_usd": 60.0, "funding_rate": 0.0}}
        events = mark_positions(snaps, now_ts=T0 + 3600)
        self.assertEqual(len(events), 1)
        ev, payload = events[0]
        self.assertEqual(ev, "FUTURES_CLOSED")
        self.assertTrue(payload["liquidation"])
        self.assertAlmostEqual(payload["close_price"], liq, places=6)
        expect_pnl = (liq - 100) / 100 * 300
        self.assertAlmostEqual(payload["price_pnl_usd"], round(expect_pnl, 4), places=4)
        self.assertAlmostEqual(payload["net_pnl_usd"],
                               round(expect_pnl - 0.3, 4), places=4)  # fees 0.15*2
        st = futures.get_futures_state()
        self.assertEqual(st["positions"][0]["status"], "LIQUIDATED")

    def test_close_crossing_settles_at_liquidation(self):
        pos, _ = self._open(leverage=3.0, margin_usd=100.0)
        closed, payload = close_position(pos["id"], price=10.0,
                                         funding_rate=0.0, now_ts=T0 + 60)
        self.assertEqual(closed["status"], "LIQUIDATED")
        self.assertAlmostEqual(payload["close_price"],
                               liquidation_price(100, "long", 3.0), places=6)

    def test_mark_without_snapshot_untouched(self):
        self._open()
        events = mark_positions({}, now_ts=T0 + 100 * H8)
        self.assertEqual(events, [])
        p = futures.get_futures_state()["positions"][0]
        self.assertEqual(p["status"], "OPEN")
        self.assertEqual(p["funding_usd"], 0.0)

    def test_corrupt_state_normalized(self):
        self.path.write_text(json.dumps({
            "positions": [
                {"id": "FUT-7", "instrument": "BTC", "side": "long",
                 "leverage": 2, "margin_usd": 10, "notional_usd": 20,
                 "entry_price": 5, "status": "BROKEN"},
                {"nonsense": True},
                "garbage",
            ],
            "next_id": True,
        }), encoding="utf-8")
        st = futures.load_state()
        self.assertEqual(len(st["positions"]), 1)
        self.assertEqual(st["positions"][0]["status"], "OPEN")
        # next_id floors above the largest existing suffix (FUT-7 ->
        # 8): len+1 would eventually collide and misdirect closes.
        self.assertEqual(st["next_id"], 8)


class TestEvidenceAndExclusions(unittest.TestCase):
    def _rows(self):
        return [
            {"event": "POSITION_OPENED", "timestamp": "2026-12-31T00:00:00Z",
             "data": {"symbol": "BTC", "entry_price": 100.0, "risk_usd": 10.0}},
            {"event": "POSITION_CLOSED", "timestamp": "2026-12-31T01:00:00Z",
             "data": {"symbol": "BTC", "pnl_usd": 25.0, "pnl_r": 2.5}},
            {"event": "FUTURES_CLOSED", "timestamp": "2026-12-31T02:00:00Z",
             "futures_paper": True,
             "data": {"futures_paper": True, "instrument": "BTC",
                      "net_pnl_usd": -30.0, "price_pnl_usd": -28.0,
                      "fees_usd": 1.0, "funding_usd": -1.0,
                      "liquidation": True, "reason": "liquidation"}},
            {"event": "FUTURES_CLOSED", "timestamp": "2026-12-31T03:00:00Z",
             "futures_paper": True,
             "data": {"futures_paper": True, "instrument": "ETH",
                      "net_pnl_usd": 40.0, "price_pnl_usd": 41.0,
                      "fees_usd": 0.5, "funding_usd": 0.5,
                      "liquidation": False, "reason": "manual_close"}},
            {"event": "FUTURES_CLOSED", "timestamp": "2026-12-31T04:00:00Z",
             "data": {"net_pnl_usd": 999.0}},  # unstamped impostor: excluded
        ]

    def test_evidence_math(self):
        ev = futures_evidence(self._rows())
        self.assertEqual(ev["closed_trades"], 2)
        self.assertEqual(ev["winning_trades"], 1)
        self.assertAlmostEqual(ev["total_net_pnl_usd"], 10.0)
        self.assertAlmostEqual(ev["expectancy_usd"], 5.0)
        self.assertAlmostEqual(ev["total_fees_usd"], 1.5)
        self.assertAlmostEqual(ev["total_funding_usd"], -0.5)
        self.assertEqual(ev["liquidations"], 1)
        self.assertEqual(ev["by_instrument"]["BTC"]["closed"], 1)

    def test_journal_stamp_hoisted(self):
        with TemporaryDirectory() as td:
            j = ExecutionJournal(log_path=Path(td) / "j.jsonl")
            j.log("FUTURES_OPENED", {"futures_paper": True, "x": 1})
            j.log("FUTURES_OPENED", {"x": 2})
            rows = [json.loads(line) for line in
                    (Path(td) / "j.jsonl").read_text().splitlines() if line]
        self.assertTrue(rows[0]["futures_paper"])
        self.assertFalse(rows[1]["futures_paper"])

    def test_spot_surfaces_inert(self):
        rows = self._rows()
        base = [r for r in rows if r["event"] != "FUTURES_CLOSED"]
        self.assertEqual(summarize_journal(rows), summarize_journal(base))
        self.assertEqual(merge_journal_summary({}, rows)["equity_curve"],
                         merge_journal_summary({}, base)["equity_curve"])
        self.assertEqual(len(build_postmortems(rows)), 1)


class TestFuturesApi(unittest.TestCase):
    def setUp(self):
        from s3ntinel import api
        self.api = api
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.state_file = root / "engine_state.json"
        self.futures_file = root / "futures_state.json"
        self.journal_path = root / "journal.jsonl"
        self._orig_state_file = api.STATE_FILE
        self._orig_journal = api.journal
        api.journal = ExecutionJournal(log_path=self.journal_path)
        self.state_file.write_text(json.dumps({
            "kill_switch": False, "wallet_balance": 1000.0,
            "active_position": None, "active_positions": [],
        }), encoding="utf-8")
        env = dict(os.environ)
        env.pop("EXECUTION_MODE", None)
        self.snapshots = {
            "BTC": {"instrument": "BTC", "available": True, "price_usd": 100000.0,
                    "funding_rate": 0.0001, "funding_interval_hours": 8,
                    "next_funding_at": None, "open_interest_usd": 5_000_000.0,
                    "spot_price_usd": 99900.0, "basis_bps": 10.01,
                    "sources": {"price": "okx", "funding": "okx",
                                "open_interest": "okx", "spot": "okx"},
                    "errors": [], "fetched_at": "2026-12-31T00:00:00Z"},
            "ETH": {"instrument": "ETH", "available": True, "price_usd": 3000.0,
                    "funding_rate": -0.0002, "funding_interval_hours": 8,
                    "next_funding_at": None, "open_interest_usd": 900_000.0,
                    "spot_price_usd": 2995.0, "basis_bps": 16.69,
                    "sources": {"price": "okx", "funding": "okx",
                                "open_interest": "okx", "spot": "okx"},
                    "errors": [], "fetched_at": "2026-12-31T00:00:00Z"},
        }
        self._patches = [
            mock.patch("s3ntinel.execution.operating_mode._state_path",
                       return_value=self.state_file),
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch("s3ntinel.execution.futures._state_path",
                       return_value=self.futures_file),
            mock.patch.object(settings, "output_dir", root),
            mock.patch("s3ntinel.execution.venues.get_snapshot",
                       side_effect=lambda inst, **kw: dict(
                           self.snapshots[venues.normalize_instrument(inst) or "BTC"])),
        ]
        for p in self._patches:
            p.start()
        self.addCleanup(self._restore)
        self.server = HTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)

    def _restore(self):
        for p in self._patches:
            p.stop()
        self.api.STATE_FILE = self._orig_state_file
        self.api.journal = self._orig_journal

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def _request(self, method, path, body=None, raw=None):
        if raw is not None:
            data = raw
        elif method == "POST":
            data = json.dumps(body if body is not None else {}).encode()
        else:
            data = None
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", method=method, data=data,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def _journal_rows(self):
        if not self.journal_path.exists():
            return []
        return [json.loads(line) for line in
                self.journal_path.read_text().splitlines() if line.strip()]

    def test_status_shape(self):
        code, body = self._request("GET", "/api/futures/status")
        self.assertEqual(code, 200)
        self.assertTrue(body["available"])
        self.assertEqual(set(body["venues"]), {"BTC", "ETH"})
        self.assertEqual(body["futures"]["guardrails"]["max_leverage"], 3.0)
        self.assertEqual(body["evidence"]["closed_trades"], 0)

    def test_open_close_flow_and_journal(self):
        code, body = self._request("POST", "/api/futures/paper/open", {
            "instrument": "BTCUSDT", "side": "long",
            "leverage": 2, "margin_usd": 100})
        self.assertEqual(code, 200)
        pid = body["position"]["id"]
        rows = self._journal_rows()
        self.assertEqual(rows[-1]["event"], "FUTURES_OPENED")
        self.assertTrue(rows[-1]["futures_paper"])

        code, body = self._request("POST", "/api/futures/paper/close",
                                   {"position_id": pid})
        self.assertEqual(code, 200)
        self.assertEqual(body["position"]["status"], "CLOSED")
        rows = self._journal_rows()
        self.assertEqual(rows[-1]["event"], "FUTURES_CLOSED")
        self.assertTrue(rows[-1]["futures_paper"])

        code, body = self._request("GET", "/api/futures/status")
        self.assertEqual(body["evidence"]["closed_trades"], 1)

        code, _ = self._request("POST", "/api/futures/paper/close",
                                {"position_id": pid})
        self.assertEqual(code, 409)  # double close refused

    def test_open_refusals(self):
        code, body = self._request("POST", "/api/futures/paper/open", {
            "instrument": "DOGE", "side": "long", "margin_usd": 10})
        self.assertEqual(code, 400)
        self.assertEqual(body["error"], "unknown_instrument")

        code, _ = self._request("POST", "/api/futures/paper/open", {
            "instrument": "BTC", "side": "long", "leverage": 5,
            "margin_usd": 10})
        self.assertEqual(code, 409)

        code, _ = self._request("POST", "/api/futures/paper/open",
                                raw=b"{not json")
        self.assertEqual(code, 400)

    def test_venue_down_open_refused(self):
        self.snapshots["BTC"] = dict(self.snapshots["BTC"], price_usd=None,
                                     available=False)
        code, body = self._request("POST", "/api/futures/paper/open", {
            "instrument": "BTC", "side": "long", "margin_usd": 10})
        self.assertEqual(code, 409)
        self.assertEqual(body["error"], "venue_unavailable")

    def test_default_leverage_is_1x(self):
        code, body = self._request("POST", "/api/futures/paper/open", {
            "instrument": "ETH", "side": "short", "margin_usd": 50})
        self.assertEqual(code, 200)
        self.assertEqual(body["position"]["leverage"], 1.0)

    def test_mark_liquidates(self):
        code, body = self._request("POST", "/api/futures/paper/open", {
            "instrument": "BTC", "side": "long", "leverage": 3,
            "margin_usd": 100})
        self.assertEqual(code, 200)
        pid = body["position"]["id"]
        # crash the mark 50% — through the 3x liquidation price
        self.snapshots["BTC"] = dict(self.snapshots["BTC"], price_usd=50000.0)
        code, body = self._request("POST", "/api/futures/paper/mark", {})
        self.assertEqual(code, 200)
        self.assertEqual(body["liquidations"], 1)
        rows = self._journal_rows()
        self.assertEqual(rows[-1]["event"], "FUTURES_CLOSED")
        self.assertTrue(rows[-1]["data"]["liquidation"])
        st = futures.get_futures_state()
        pos = next(p for p in st["positions"] if p["id"] == pid)
        self.assertEqual(pos["status"], "LIQUIDATED")


class TestHardening(unittest.TestCase):
    def test_zero_price_degrades_and_fails_over(self):
        def router(url):
            if "okx.com" in url and "ticker" in url and "SWAP" in url:
                return {"data": [{"last": "0"}]}
            if "okx.com" in url:
                return _router_okx_good(url)
            if "api.bitget.com" in url and "ticker" in url:
                return {"data": [{"lastPr": "100050"}]}
            raise AssertionError(url)
        with mock.patch.object(venues, "_fetch_json", side_effect=router):
            snap = venues.get_snapshot("BTC")
        self.assertEqual(snap["price_usd"], 100050.0)
        self.assertEqual(snap["sources"]["price"], "bitget")
        self.assertTrue(any("implausible" in e for e in snap["errors"]))

    def test_absurd_funding_rejected_boundary_kept(self):
        def router(url):
            if "okx.com" in url and "funding-rate" in url:
                return {"data": [{"fundingRate": "0.5", "nextFundingTime": "1700006400000"}]}
            if "okx.com" in url:
                return _router_okx_good(url)
            if "api.bitget.com" in url and "funding-rate" in url:
                return {"data": {"fundingRate": "0.0002"}}
            raise AssertionError(url)
        with mock.patch.object(venues, "_fetch_json", side_effect=router):
            snap = venues.get_snapshot("BTC")
        self.assertEqual(snap["funding_rate"], 0.0002)
        self.assertEqual(snap["sources"]["funding"], "bitget")

        def router_at_bound(url):
            if "funding-rate" in url:
                return {"data": [{"fundingRate": "0.05", "nextFundingTime": "1700006400000"}]}
            return _router_okx_good(url)
        with mock.patch.object(venues, "_fetch_json", side_effect=router_at_bound):
            snap2 = venues.get_snapshot("BTC")
        self.assertEqual(snap2["funding_rate"], 0.05)
        self.assertEqual(snap2["sources"]["funding"], "okx")

    def test_next_id_never_collides_with_sparse_ids(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "futures_state.json"
            path.write_text(json.dumps({
                "positions": [
                    {"id": "FUT-7", "instrument": "BTC", "side": "long",
                     "leverage": 1, "margin_usd": 10, "notional_usd": 10,
                     "entry_price": 100, "status": "CLOSED",
                     "closed_at": "2026-12-31T00:00:00Z", "net_pnl_usd": 1.0},
                ],
                "next_id": "corrupt",
            }), encoding="utf-8")
            with mock.patch.object(futures, "_state_path", lambda: path):
                st = futures.load_state()
                self.assertEqual(st["next_id"], 8)
                pos, _ = futures.open_position(
                    instrument="ETH", side="short", leverage=1.0,
                    margin_usd=10.0, price=3000.0, now_ts=T0)
                self.assertEqual(pos["id"], "FUT-8")

    def test_corrupt_status_closed_row_stays_closed(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "futures_state.json"
            path.write_text(json.dumps({
                "positions": [
                    {"id": "FUT-1", "instrument": "BTC", "side": "long",
                     "leverage": 1, "margin_usd": 10, "notional_usd": 10,
                     "entry_price": 100, "status": "BROKEN",
                     "closed_at": "2026-12-31T00:00:00Z", "net_pnl_usd": -5.0},
                ],
                "next_id": 2,
            }), encoding="utf-8")
            with mock.patch.object(futures, "_state_path", lambda: path):
                st = futures.load_state()
            self.assertEqual(st["positions"][0]["status"], "CLOSED")

    def test_empty_instrument_refused(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "futures_state.json"
            with mock.patch.object(futures, "_state_path", lambda: path):
                with self.assertRaises(ValueError):
                    futures.open_position(
                        instrument="", side="long", leverage=1.0,
                        margin_usd=10.0, price=100.0, now_ts=T0)
                with self.assertRaises(ValueError):
                    futures.open_position(
                        instrument=None, side="long", leverage=1.0,
                        margin_usd=10.0, price=100.0, now_ts=T0)

    def test_overflow_guards_return_finite(self):
        self.assertEqual(price_pnl(1e-320, 100.0, "long", 3000.0), 0.0)
        self.assertEqual(funding_payment("long", 1e308, 3000.0, 3), 0.0)

    def test_close_payload_carries_venue(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "futures_state.json"
            with mock.patch.object(futures, "_state_path", lambda: path):
                pos, open_payload = futures.open_position(
                    instrument="BTC", side="long", leverage=1.0,
                    margin_usd=10.0, price=100.0, venue="okx", now_ts=T0)
                self.assertEqual(open_payload["venue"], "okx")
                _, close_payload = futures.close_position(
                    pos["id"], price=101.0, funding_rate=0.0,
                    venue="bitget", now_ts=T0 + 60)
                self.assertEqual(close_payload["venue"], "bitget")

    def test_view_flags_liquidation_crossed(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "futures_state.json"
            with mock.patch.object(futures, "_state_path", lambda: path):
                pos, _ = futures.open_position(
                    instrument="BTC", side="long", leverage=3.0,
                    margin_usd=100.0, price=100.0, now_ts=T0)
                crossed = futures.position_view(
                    pos, {"price_usd": 60.0, "funding_rate": 0.0}, now_ts=T0)
                self.assertTrue(crossed["liquidation_crossed"])
                safe = futures.position_view(
                    pos, {"price_usd": 95.0, "funding_rate": 0.0}, now_ts=T0)
                self.assertFalse(safe["liquidation_crossed"])


if __name__ == "__main__":
    unittest.main()
