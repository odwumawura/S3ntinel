"""Typed tool registry (§12 backlog #3).

Catalog contract, validated envelopes (unknown tool, raising
tool, non-finite output), and S0 inventory exposure. Host-run
only: roles receive outputs as facts, never call directly.
"""
import unittest

from s3ntinel.brain.inventory import build_inventory
from s3ntinel.brain.tools import TOOL_REGISTRY, ToolSpec, catalog, run_tool


def _ev(ts, event, data):
    return {"timestamp": ts, "event": event, "data": data}


ENTRIES = [
    _ev("2026-12-30T10:00:00+00:00", "POSITION_OPENED", {
        "symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
        "current_stop": 98.0, "risk_usd": 1.0}),
    _ev("2026-12-30T12:00:00+00:00", "POSITION_CLOSED", {
        "symbol": "ETHUSDT", "side": "LONG", "pnl_usd": 1.5, "pnl_r": 1.5,
        "exit_reason": "trailing_stop"}),
]


class TestToolRegistry(unittest.TestCase):
    def test_catalog_lists_tools_with_inputs(self):
        names = [t["name"] for t in catalog()]
        self.assertEqual(
            names,
            ["journal_stats", "reflection_summary", "case_memory",
             "calibration", "shadow_evaluation"])
        case = [t for t in catalog() if t["name"] == "case_memory"][0]
        self.assertIn("symbol", case["inputs"])

    def test_run_journal_stats(self):
        out = run_tool("journal_stats", ENTRIES)
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["result"]["closed_trades"], 1)

    def test_run_case_memory_with_kwargs(self):
        out = run_tool("case_memory", ENTRIES, symbol="ETHUSDT")
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["result"]["total_matches"], 1)

    def test_unknown_tool_envelope(self):
        out = run_tool("nope_tool", ENTRIES)
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "unknown_tool")

    def test_raising_tool_envelope_never_raises(self):
        out = run_tool("journal_stats", None)
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "tool_failed")

    def test_non_finite_output_rejected(self):
        TOOL_REGISTRY["_test_inf"] = ToolSpec(
            "_test_inf", "test", (), lambda entries, **kw: {"x": float("inf")})
        try:
            out = run_tool("_test_inf", ENTRIES)
        finally:
            TOOL_REGISTRY.pop("_test_inf", None)
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "invalid_output")


class TestInventoryTools(unittest.TestCase):
    def test_inventory_exposes_tool_catalog(self):
        inv = build_inventory()
        names = [t["name"] for t in inv["tools"]]
        self.assertIn("calibration", names)
        self.assertIn("case_memory", names)


if __name__ == "__main__":
    unittest.main()
