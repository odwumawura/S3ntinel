"""Smart-failover gate tests (engine/scripts/render_failover_gate.py).

Pure decision logic + alert dedupe + health-fetch parsing, all with
injected fakes — no live network. The gate decides whether the GitHub
fallback workflow ticks or stands down behind Render (docs/RENDER_RUNTIME.md).
"""
import importlib.util
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

_spec = importlib.util.spec_from_file_location(
    "render_failover_gate",
    Path(__file__).resolve().parent.parent / "scripts" / "render_failover_gate.py")
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)


def _payload(age=100, cycles=3, expected=True):
    return {
        "status": "HEALTHY",
        "majors_tick_expected": expected,
        "majors_tick_last_success_age_seconds": age,
        "majors_tick_cycles_completed": cycles,
    }


class TestDecide(unittest.TestCase):
    def test_fresh_stands_down(self):
        self.assertEqual(gate.decide_from_health(_payload()), ("render_fresh", "tick_age_ok"))
        self.assertEqual(gate.decide_from_health(_payload(age=3600))[0], "render_fresh")

    def test_stale_falls_back(self):
        self.assertEqual(gate.decide_from_health(_payload(age=3601)),
                         ("fallback", "tick_stale"))

    def test_absent_tick_falls_back(self):
        self.assertEqual(gate.decide_from_health(_payload(expected=False)),
                         ("fallback", "render_tick_absent"))
        self.assertEqual(gate.decide_from_health({}), ("fallback", "render_tick_absent"))
        self.assertEqual(gate.decide_from_health(None), ("fallback", "render_unreachable"))

    def test_starting_tick_falls_back(self):
        self.assertEqual(gate.decide_from_health(_payload(age=None, cycles=0)),
                         ("fallback", "render_tick_starting"))


class TestPlanAlerts(unittest.TestCase):
    NOW = 1_700_000_000.0

    def test_failover_alert_dedupes_for_6h(self):
        alert1, _, state = gate.plan_alerts({}, "fallback", self.NOW)
        self.assertTrue(alert1)
        alert2, _, state = gate.plan_alerts(state, "fallback", self.NOW + 100)
        self.assertFalse(alert2)
        alert3, _, state = gate.plan_alerts(state, "fallback", self.NOW + 21_600)
        self.assertTrue(alert3)

    def test_recovery_alert_once_on_transition(self):
        _, _, state = gate.plan_alerts({}, "fallback", self.NOW)
        _, recovery, state = gate.plan_alerts(state, "render_fresh", self.NOW + 60)
        self.assertTrue(recovery)
        _, recovery2, _ = gate.plan_alerts(state, "render_fresh", self.NOW + 120)
        self.assertFalse(recovery2)


class _FakeResp:
    def __init__(self, body: bytes):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._body


class TestLoadHealth(unittest.TestCase):
    def test_parses_json_body(self):
        body = json.dumps(_payload()).encode()
        payload = gate.load_health("https://x/health", _open=lambda req, timeout=None: _FakeResp(body))
        self.assertEqual(payload["majors_tick_cycles_completed"], 3)

    def test_http_error_body_still_parses(self):
        body = json.dumps(_payload(age=7200)).encode()
        err = urllib.error.HTTPError("https://x/health", 503, "DEGRADED", {}, io.BytesIO(body))
        def opener(req, timeout=None):
            raise err
        payload = gate.load_health("https://x/health", _open=opener)
        self.assertEqual(payload["majors_tick_last_success_age_seconds"], 7200)

    def test_unreachable_returns_none(self):
        def opener(req, timeout=None):
            raise urllib.error.URLError("blocked")
        self.assertIsNone(gate.load_health("https://x/health", _open=opener))


class TestMainOutputs(unittest.TestCase):
    def test_writes_github_output_and_state(self):
        with tempfile.TemporaryDirectory() as d:
            state_path = Path(d) / "fallback_alert_state.json"
            out_path = Path(d) / "gh_output.txt"
            with mock.patch.object(gate, "STATE_PATH", state_path), \
                 mock.patch.object(gate, "load_health", return_value=_payload()), \
                 mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(out_path)}):
                self.assertEqual(gate.main(), 0)
            outputs = out_path.read_text(encoding="utf-8")
            self.assertIn("decision=render_fresh", outputs)
            self.assertIn("should_alert=false", outputs)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["last_decision"], "render_fresh")


if __name__ == "__main__":
    unittest.main()
