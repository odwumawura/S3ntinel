"""Render-resident majors tick + keepalive tests (docs/RENDER_RUNTIME.md).

No live network: tick/ping/sleep are injected fakes; health-gating uses
fake thread/status objects. The loop bodies themselves are the real
start_daemon/_self_ping_loop code paths.
"""
import unittest
from unittest import mock

import render_entry
from s3ntinel import daemon as daemon_mod
from s3ntinel.daemon import (
    get_tick_status,
    majors_tick_enabled,
    parse_tick_interval,
    start_daemon,
)


def _reset_tick_status():
    daemon_mod._TICK_STATUS.update({
        "started_at": None, "interval_seconds": None, "last_tick_at": None,
        "last_success_at": None, "cycles_completed": 0,
        "consecutive_errors": 0, "last_error_type": None,
    })


class TestTickParsers(unittest.TestCase):
    def test_interval_default_and_clamp(self):
        self.assertEqual(parse_tick_interval(None), 1800)
        self.assertEqual(parse_tick_interval("garbage"), 1800)
        self.assertEqual(parse_tick_interval("30"), 60)
        self.assertEqual(parse_tick_interval("99999"), 3600)
        self.assertEqual(parse_tick_interval("900"), 900)

    def test_enabled_default_on_explicit_off_only(self):
        self.assertTrue(majors_tick_enabled(None))
        self.assertTrue(majors_tick_enabled("1"))
        self.assertTrue(majors_tick_enabled("anything"))
        for off in ("0", "false", "no", "off", " OFF "):
            self.assertFalse(majors_tick_enabled(off), off)


class TestStartDaemonLoop(unittest.TestCase):
    def setUp(self):
        _reset_tick_status()

    def test_cycles_and_status(self):
        calls = []
        sleeps = []
        start_daemon(interval_seconds=42, max_cycles=3,
                     _tick_fn=lambda auto_exec=False: calls.append(auto_exec),
                     _sleep_fn=lambda s: sleeps.append(s))
        self.assertEqual(calls, [False, False, False])  # engine authority decides
        self.assertEqual(sleeps, [42, 42])  # no sleep after final cycle
        st = get_tick_status()
        self.assertEqual(st["cycles_completed"], 3)
        self.assertEqual(st["interval_seconds"], 42)
        self.assertIsNotNone(st["last_success_at"])
        self.assertEqual(st["consecutive_errors"], 0)

    def test_errors_counted_loop_survives(self):
        def boom(auto_exec=False):
            raise RuntimeError("feed down")
        start_daemon(interval_seconds=1, max_cycles=2, _tick_fn=boom,
                     _sleep_fn=lambda s: None)
        st = get_tick_status()
        self.assertEqual(st["cycles_completed"], 2)
        self.assertEqual(st["consecutive_errors"], 2)
        self.assertEqual(st["last_error_type"], "RuntimeError")
        self.assertIsNone(st["last_success_at"])


class TestKeepAliveHelpers(unittest.TestCase):
    def test_interval_clamped_under_spin_down(self):
        self.assertEqual(render_entry._parse_keepalive_interval(None), 10)
        self.assertEqual(render_entry._parse_keepalive_interval("0"), 1)
        self.assertEqual(render_entry._parse_keepalive_interval("99"), 14)

    def test_url_resolution(self):
        env = {"RENDER_EXTERNAL_URL": "https://svc.onrender.com/"}
        self.assertEqual(render_entry._resolve_keepalive_url(env),
                         "https://svc.onrender.com/health")
        self.assertIsNone(render_entry._resolve_keepalive_url({}))

    def test_self_ping_loop_cycles(self):
        sleeps, pings = [], []
        render_entry._self_ping_loop(
            "https://svc.test/health", 10,
            _sleep=lambda s: sleeps.append(s),
            _ping=lambda u: pings.append(u), max_cycles=3)
        self.assertEqual(sleeps, [600, 600, 600])
        self.assertEqual(pings, ["https://svc.test/health"] * 3)


class _FakeThread:
    def __init__(self, alive=True):
        self._alive = alive

    def is_alive(self):
        return self._alive


class TestHealthTickGating(unittest.TestCase):
    NOW = 1_700_000_000.0

    def _payload(self, tick_thread, tick_status):
        meme_status = {"last_success_at": self.NOW, "started_at": self.NOW - 10,
                       "cycles_completed": 5, "last_error": None}
        with mock.patch.object(render_entry.meme_worker, "get_worker_status",
                               return_value=meme_status), \
             mock.patch.object(render_entry, "get_tick_status",
                               return_value=tick_status):
            return render_entry.get_health_payload(
                _FakeThread(True), now=self.NOW, tick_thread=tick_thread)

    def _tick(self, **kw):
        base = {"started_at": self.NOW - 100, "interval_seconds": 1800,
                "last_success_at": self.NOW - 10, "cycles_completed": 3,
                "consecutive_errors": 0, "last_error_type": None}
        base.update(kw)
        return base

    def test_no_tick_thread_keeps_legacy_health(self):
        code, payload = self._payload(None, self._tick(
            started_at=self.NOW - 99999, last_success_at=self.NOW - 99999))
        self.assertEqual(code, 200)
        self.assertFalse(payload["majors_tick_expected"])

    def test_fresh_tick_thread_healthy(self):
        code, payload = self._payload(_FakeThread(True), self._tick())
        self.assertEqual(code, 200)
        self.assertEqual(payload["majors_tick_cycles_completed"], 3)
        self.assertTrue(payload["majors_tick_thread_alive"])

    def test_stale_tick_degrades_health(self):
        code, _ = self._payload(_FakeThread(True), self._tick(
            started_at=self.NOW - 99999, last_success_at=self.NOW - 7200))
        self.assertEqual(code, 503)

    def test_dead_tick_thread_degrades_health(self):
        code, _ = self._payload(_FakeThread(False), self._tick())
        self.assertEqual(code, 503)


if __name__ == "__main__":
    unittest.main()
