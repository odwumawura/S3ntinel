"""Two hunts (owner 2026-12-31): Trending tab beside Profit hunt.

The profit hunt (test_hunter_momentum) is SAFE-gated and
momentum-ranked. The trending view is the opposite lens: the
DexScreener hot list in SOURCE order, audited so each row's risk
chip is honest, with NO momentum sort and NO risk/liquidity gates
— CAUTION-and-worse rows show, clearly labelled. One hard line is
shared: confirmed honeypots are excluded in both views.
"""
import json
import threading
import unittest
import urllib.request
from http.server import HTTPServer
from types import SimpleNamespace
from unittest import mock

from s3ntinel import api
from s3ntinel.modes.sniper.hunter import hunt_trending_tokens


def _report(symbol, risk, liq=100_000.0, momentum=0.0, honeypot=False):
    return SimpleNamespace(
        address=f"addr-{symbol}", symbol=symbol, is_honeypot=honeypot,
        risk_score=risk, liquidity_usd=liq, momentum_score=momentum)


class TestTrendingHunterOrder(unittest.TestCase):
    def test_source_order_preserved_gates_not_applied(self):
        reports = {
            "FIRST": _report("FIRST", 45, momentum=-5.0),     # CAUTION-ish
            "SECOND": _report("SECOND", 90, momentum=500.0),  # RISKY, hot
            "HONEY": _report("HONEY", 0, honeypot=True),
            "THIRD": _report("THIRD", 10, liq=500.0, momentum=-99.0),
            "FOURTH": _report("FOURTH", 20, momentum=3.0),
        }
        by_addr = {r.address: r for r in reports.values()}
        by_addr["addr-BOOM"] = RuntimeError("audit blew up")

        def _scan(addr):
            outcome = by_addr[addr]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        with mock.patch(
                "s3ntinel.modes.sniper.hunter.fetch_latest_dex_tokens",
                return_value=[{"address": a, "source": "dex_boosted"}
                              for a in ("addr-FIRST", "addr-SECOND",
                                        "addr-HONEY", "addr-THIRD",
                                        "addr-BOOM", "addr-FOURTH")]), \
             mock.patch(
                "s3ntinel.modes.sniper.hunter.scan_onchain_token",
                side_effect=_scan):
            gems = hunt_trending_tokens()
        # Source order kept (no momentum/risk re-sort); honeypot and
        # audit-failure dropped; high-risk and thin-liquidity KEPT.
        self.assertEqual([g.symbol for g in gems],
                         ["FIRST", "SECOND", "THIRD", "FOURTH"])

    def test_max_results_caps_in_source_order(self):
        reports = {s: _report(s, 10) for s in ("A", "B", "C")}
        by_addr = {r.address: r for r in reports.values()}
        with mock.patch(
                "s3ntinel.modes.sniper.hunter.fetch_latest_dex_tokens",
                return_value=[{"address": a} for a in by_addr]), \
             mock.patch(
                "s3ntinel.modes.sniper.hunter.scan_onchain_token",
                side_effect=lambda addr: by_addr[addr]):
            gems = hunt_trending_tokens(max_results=2)
        self.assertEqual([g.symbol for g in gems], ["A", "B"])


class TestTrendingEndpoint(unittest.TestCase):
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

    def test_endpoint_passes_order_and_risk_levels_through(self):
        def tok(symbol, risk):
            return SimpleNamespace(
                to_dict=lambda: {"symbol": symbol, "risk_level": risk})
        with mock.patch(
                "s3ntinel.modes.sniper.hunter.hunt_trending_tokens",
                return_value=[tok("HOTCAUT", "CAUTION"),
                              tok("SAFEMOVER", "SAFE")]):
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}/api/sniper/trending") as resp:
                body = json.loads(resp.read().decode("utf-8"))
        # NO SAFE filter and NO re-sort on this endpoint (contrast
        # /api/sniper/hunt): CAUTION first, exactly as returned.
        self.assertEqual([t["symbol"] for t in body["trending_tokens"]],
                         ["HOTCAUT", "SAFEMOVER"])


if __name__ == "__main__":
    unittest.main()
