"""Watchlist stars engine-side (owner bugfix 2026-12-31).

Stars lived in browser localStorage: they didn't survive devices,
and a starred item whose source list moved on (listing candidate
aged out of the watcher's recent-8, a scanned-but-untracked meme
token) silently dropped out of the dashboard count. The store must
persist across "devices" (fresh reads), fail soft to the BTC/ETH
defaults, and preserve explicit unstars.
"""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from unittest import mock

from s3ntinel import api as _api
from s3ntinel.execution import watch_prefs as wp


class TestWatchPrefsStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "watch_prefs.json"

    def test_missing_file_seeds_defaults(self):
        self.assertEqual(wp.get_watch_prefs(self.path)["stars"],
                         {"BTCUSDT": True, "ETHUSDT": True})

    def test_corrupt_file_seeds_defaults(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(wp.get_watch_prefs(self.path)["stars"],
                         {"BTCUSDT": True, "ETHUSDT": True})

    def test_star_persists_across_reads(self):
        wp.set_star("SOLUSDT", True, self.path)
        # A fresh read stands in for another device / a refresh.
        stars = wp.get_watch_prefs(self.path)["stars"]
        self.assertTrue(stars["SOLUSDT"])
        self.assertTrue(stars["BTCUSDT"])

    def test_explicit_unstar_of_default_survives(self):
        wp.set_star("BTCUSDT", False, self.path)
        stars = wp.get_watch_prefs(self.path)["stars"]
        self.assertIs(stars["BTCUSDT"], False)
        self.assertTrue(stars["ETHUSDT"])

    def test_false_only_map_is_not_reseeded(self):
        self.path.write_text(json.dumps({"stars": {"X": False}}),
                             encoding="utf-8")
        self.assertEqual(wp.get_watch_prefs(self.path)["stars"], {"X": False})

    def test_candidate_and_token_ids_roundtrip(self):
        wp.set_star("binance:abc123", True, self.path)
        wp.set_star("7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU", True,
                    self.path)
        stars = wp.get_watch_prefs(self.path)["stars"]
        self.assertTrue(stars["binance:abc123"])
        self.assertIn("7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU", stars)

    def test_set_star_returns_full_map(self):
        out = wp.set_star("SOLUSDT", True, self.path)
        self.assertEqual(out["stars"]["SOLUSDT"], True)
        self.assertIn("ETHUSDT", out["stars"])

    def test_validation(self):
        for bad_id in ("", "   ", None, 42, "x" * (wp.MAX_ID_LEN + 1)):
            with self.assertRaises(ValueError):
                wp.set_star(bad_id, True, self.path)
        for bad_val in (None, 1, 0, "true"):
            with self.assertRaises(ValueError):
                wp.set_star("BTCUSDT", bad_val, self.path)

    def test_normalize_drops_junk(self):
        self.path.write_text(json.dumps({"stars": {
            "GOOD": True,
            "INT": 1,
            "STR": "true",
            "": True,
            "y" * (wp.MAX_ID_LEN + 1): True,
        }}), encoding="utf-8")
        self.assertEqual(wp.get_watch_prefs(self.path)["stars"],
                         {"GOOD": True})

    def test_cap_trims_falses_first(self):
        stars = {f"id{i}": (i < 3) for i in range(wp.MAX_ENTRIES + 5)}
        self.path.write_text(json.dumps({"stars": stars}), encoding="utf-8")
        got = wp.get_watch_prefs(self.path)["stars"]
        self.assertEqual(len(got), wp.MAX_ENTRIES)
        self.assertTrue(got["id0"])


class TestWatchPrefsHttp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.prefs_path = Path(self.tmp.name) / "watch_prefs.json"
        patcher = mock.patch.object(_api, "_WATCH_PREFS_PATH",
                                    self.prefs_path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = HTTPServer(("127.0.0.1", 0), _api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()

    def _request(self, path, payload=None, raw=None):
        if payload is not None or raw is not None:
            data = raw if raw is not None else json.dumps(payload).encode()
            req = urllib.request.Request(
                f"http://127.0.0.1:{self.port}{path}", data=data,
                headers={"Content-Type": "application/json"}, method="POST")
        else:
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_get_defaults_then_post_star_visible(self):
        status, body = self._request("/api/watch-prefs")
        self.assertEqual(status, 200)
        self.assertEqual(body["stars"],
                         {"BTCUSDT": True, "ETHUSDT": True})
        status, body = self._request(
            "/api/watch-prefs/star", {"id": "SOLUSDT", "starred": True})
        self.assertEqual(status, 200)
        self.assertTrue(body["stars"]["SOLUSDT"])
        # A separate GET (another device) sees the same star.
        status, body = self._request("/api/watch-prefs")
        self.assertTrue(body["stars"]["SOLUSDT"])

    def test_post_unstar(self):
        status, body = self._request(
            "/api/watch-prefs/star", {"id": "BTCUSDT", "starred": False})
        self.assertEqual(status, 200)
        self.assertIs(body["stars"]["BTCUSDT"], False)

    def test_post_validation(self):
        for payload in ({"id": "BTCUSDT"},                      # missing starred
                        {"starred": True},                      # missing id
                        {"id": "", "starred": True},
                        {"id": "BTCUSDT", "starred": "yes"}):
            status, body = self._request("/api/watch-prefs/star", payload)
            self.assertEqual(status, 400, payload)
            self.assertEqual(body.get("error"), "invalid_star", payload)
        status, body = self._request("/api/watch-prefs/star",
                                     raw=b"{broken")
        self.assertEqual(status, 400)
        self.assertEqual(body.get("error"), "invalid_request")


if __name__ == "__main__":
    unittest.main()
