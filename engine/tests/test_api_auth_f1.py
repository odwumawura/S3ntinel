"""F1 API authentication + dead /api/report deletion (vision §14-F1).

Handler-level: real ThreadingHTTPServer on loopback (existing _Server
pattern) plus fabricated remote-client handler instances for the
authorization logic itself (a loopback socket cannot impersonate a
remote client).
"""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from email.message import Message
from http.server import ThreadingHTTPServer
from unittest import mock

from s3ntinel import api


def _handler(ip, headers=None):
    h = object.__new__(api.S3ntinelAPIHandler)
    h.client_address = (ip, 54321)
    h.headers = headers or Message()
    return h


class _Server:
    def __enter__(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self.port

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()


def _get(port, path, headers=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers or {})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


TOKEN = "test-secret-token-123"


class TestApiAuthLogic(unittest.TestCase):
    def test_remote_without_configured_token_fails_closed(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            h = _handler("203.0.113.9")
            self.assertFalse(h._is_authorized())

    def test_remote_requires_matching_token(self):
        with mock.patch.dict(os.environ, {"S3NTINEL_API_TOKEN": TOKEN}):
            self.assertFalse(_handler("203.0.113.9")._is_authorized())
            bad = Message(); bad["X-API-Token"] = "wrong"
            self.assertFalse(_handler("203.0.113.9", bad)._is_authorized())
            good = Message(); good["X-API-Token"] = TOKEN
            self.assertTrue(_handler("203.0.113.9", good)._is_authorized())
            bearer = Message(); bearer["Authorization"] = f"Bearer {TOKEN}"
            self.assertTrue(_handler("203.0.113.9", bearer)._is_authorized())
            # Near-miss (prefix) must not pass constant-time compare.
            near = Message(); near["X-API-Token"] = TOKEN + "x"
            self.assertFalse(_handler("203.0.113.9", near)._is_authorized())

    def test_loopback_exempt_only_when_no_token_configured(self):
        # No token (local dev): loopback passes headerless.
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertTrue(_handler("127.0.0.1")._is_authorized())
            self.assertTrue(_handler("::1")._is_authorized())
        # Token configured: loopback must present it too. Regression
        # for the live-verified Render bypass -- behind Render's
        # local proxy every external client arrives as 127.0.0.1, so
        # a loopback exemption with a token set authorized anyone.
        with mock.patch.dict(os.environ, {"S3NTINEL_API_TOKEN": TOKEN}):
            self.assertFalse(_handler("127.0.0.1")._is_authorized())
            good = Message(); good["X-API-Token"] = TOKEN
            self.assertTrue(_handler("127.0.0.1", good)._is_authorized())

    # --- hardening (reproduce-first audit of the F1 diff) ---
    def test_blank_token_fails_closed_everywhere(self):
        # Set-but-blank is misconfiguration, not "unset": it must
        # fail closed even from loopback -- behind Render's proxy
        # loopback == the whole internet, so falling through to the
        # dev path would reopen the bypass fixed above.
        for blank in ("", "   "):
            with mock.patch.dict(os.environ, {"S3NTINEL_API_TOKEN": blank}):
                self.assertFalse(_handler("127.0.0.1")._is_authorized(), repr(blank))
                self.assertFalse(_handler("203.0.113.9")._is_authorized(), repr(blank))
                any_header = Message(); any_header["X-API-Token"] = "anything"
                self.assertFalse(
                    _handler("127.0.0.1", any_header)._is_authorized(), repr(blank))

    def test_nonascii_token_header_denied_not_crash(self):
        # compare_digest(str) raises TypeError on non-ASCII -- an
        # attacker-controlled header must never crash the auth check.
        with mock.patch.dict(os.environ, {"S3NTINEL_API_TOKEN": TOKEN}):
            m = Message(); m["X-API-Token"] = "tökén\xff\xfe"
            self.assertFalse(_handler("203.0.113.9", m)._is_authorized())
            b = Message(); b["Authorization"] = "Bearer tökén"
            self.assertFalse(_handler("203.0.113.9", b)._is_authorized())

    def test_ipv6_mapped_loopback_recognized(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertTrue(_handler("::ffff:127.0.0.1")._is_authorized())
            self.assertFalse(_handler("::ffff:203.0.113.9")._is_authorized())

    def test_empty_x_token_falls_back_to_bearer(self):
        m = Message(); m["X-API-Token"] = "  "
        m["Authorization"] = f"Bearer {TOKEN}"
        self.assertEqual(api._provided_api_token(m), TOKEN)

    def test_provided_token_parsing(self):
        m = Message(); m["Authorization"] = "bearer abc"
        self.assertEqual(api._provided_api_token(m), "abc")
        m2 = Message(); m2["X-API-Token"] = "  abc  "
        self.assertEqual(api._provided_api_token(m2), "abc")
        self.assertEqual(api._provided_api_token(Message()), "")

    def test_env_presence_reports_token_without_value(self):
        with mock.patch.dict(os.environ, {"S3NTINEL_API_TOKEN": TOKEN}):
            presence = api._env_presence()
        self.assertTrue(presence["api_token_configured"])
        self.assertNotIn(TOKEN, json.dumps(presence))


class TestApiAuthIntegration(unittest.TestCase):
    def test_token_required_even_from_loopback_when_configured(self):
        # Regression (live-verified bypass): token configured =>
        # headerless loopback is 401 (the Render-proxy shape);
        # with the header it serves 200.
        with mock.patch.dict(os.environ, {"S3NTINEL_API_TOKEN": TOKEN}), _Server() as port:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                _get(port, "/api/status")
            self.assertEqual(ctx.exception.code, 401)
            status, _body = _get(port, "/api/status",
                                  headers={"X-API-Token": TOKEN})
        self.assertEqual(status, 200)

    def test_blank_token_is_401_even_from_loopback(self):
        with mock.patch.dict(os.environ, {"S3NTINEL_API_TOKEN": "  "}), _Server() as port:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                _get(port, "/api/status")
        self.assertEqual(ctx.exception.code, 401)

    def test_dead_report_endpoint_is_404(self):
        with _Server() as port:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                _get(port, "/api/report")
        self.assertEqual(ctx.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
