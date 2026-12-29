"""Turso HTTP shim tests — validates src/db_remote.py against a MOCK Turso
server (in-process http.server), plus backend-dispatch behavior of
db.get_conn(). No network, no Turso account needed.

Run:  python tests/test_db_remote.py
"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.db_remote import TursoConn, TursoError, make_turso_conn

# ---------------------------------------------------------------- mock server
class MockTurso(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/v2/pipeline":   # the ONLY endpoint the platform exposes
            results = []
            for req in body.get("requests") or []:
                if req.get("type") == "close":
                    results.append({"type": "ok", "response": {"type": "close"}})
                    continue
                stmt = req.get("stmt") or {}
                sql, args = stmt.get("sql", ""), stmt.get("args") or []
                if "BOOM" in sql:
                    results.append(_err("boom: simulated provider error"))
                elif sql.startswith("SELECT"):
                    # echo the first arg so tests can verify encoding round-trips
                    first = args[0]["value"] if args else None
                    results.append(_ok([{"name": "v"}],
                                       [[{"type": "text", "value": str(first)}]]))
                elif sql.startswith("PRAGMA"):
                    results.append(_err("PRAGMA not supported"))  # swallowed upstream
                else:
                    results.append(_ok([], []))
            self._send({"results": results})
        else:
            self._send({"error": "unknown path"})

    def _send(self, obj):
        raw = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def _ok(cols, rows):
    return {"type": "ok", "response": {"result": {"cols": cols, "rows": rows}}}


def _err(msg):
    return {"type": "error", "error": {"message": msg}}


srv = HTTPServer(("127.0.0.1", 0), MockTurso)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{port}"

print("1. connectivity + SELECT with arg round-trip")
conn = make_turso_conn(URL, "stub-token")
row = conn.execute("SELECT ?", ["hello"]).fetchone()
assert row["v"] == "hello", row
print("   ✔ SELECT 1 ok; arg encoded/decoded correctly")

print("1b. libsql:// URL scheme rewritten to https:// (requests can't do libsql)")
c = TursoConn("libsql://mydb-myorg.aws-eu-central-1.turso.io", "tok")
assert c.url == "https://mydb-myorg.aws-eu-central-1.turso.io", c.url
print("   ✔ url normalization ok:", c.url)

print("2. dict-row access + positional access + fetchall + iteration")
conn.execute("INSERT INTO t (a) VALUES (?)", [1])
cur = conn.execute("SELECT * FROM t WHERE a = ?", [7])
rows = cur.fetchall()
assert rows[0]["v"] == "7"
assert rows[0][0] == "7"          # positional (sqlite3.Row compatibility)
it = list(conn.execute("SELECT ?", [1]))
assert len(it) == 1 and it[0]["v"] == "1" and it[0][0] == "1"
print("   ✔ cursor API works (fetchone/fetchall/iter, dict + positional)")

print("3. PRAGMA statements are swallowed (Turso has none)")
conn.execute("PRAGMA journal_mode=WAL")
print("   ✔ no exception")

print("4. executescript splits statements into a pipeline (schema init)")
conn.executescript("""
CREATE TABLE IF NOT EXISTS a (x INTEGER);
CREATE TABLE IF NOT EXISTS b (y TEXT);
CREATE TABLE IF NOT EXISTS c (z REAL);
""")
print("   ✔ pipeline executed")

print("5. provider errors raise TursoError with the message")
import sqlite3 as _sq
assert issubclass(TursoError, _sq.OperationalError)
try:
    conn.execute("SELECT BOOM")   # mock returns an error envelope for BOOM
    assert False, "should have raised"
except _sq.OperationalError as e:   # the SAME handler local sqlite code uses
    assert "boom" in str(e).lower(), e
    print("   ✔ TursoError surfaced as sqlite3.OperationalError (catch-compatible)")

print("6. backend dispatch: no TURSO env → local sqlite; env set → TursoConn")
os.environ.pop("TURSO_DATABASE_URL", None)
os.environ.pop("TURSO_AUTH_TOKEN", None)
import importlib
from src import db as dbmod
importlib.reload(dbmod)
c1 = dbmod.get_conn("data/test_dispatch.db")
assert hasattr(c1, "row_factory"), "local backend should be sqlite3"
c1.close()
os.environ["TURSO_DATABASE_URL"] = URL
os.environ["TURSO_AUTH_TOKEN"] = "stub-token"
importlib.reload(dbmod)
c2 = dbmod.get_conn()
assert type(c2).__name__ == "TursoConn", type(c2)
c2.close()
os.environ.pop("TURSO_DATABASE_URL")
os.environ.pop("TURSO_AUTH_TOKEN")
importlib.reload(dbmod)
print("   ✔ get_conn dispatches correctly by env")

os.remove("data/test_dispatch.db") if os.path.exists("data/test_dispatch.db") else None
print("\nALL TURSO SHIM TESTS PASSED ✔")
