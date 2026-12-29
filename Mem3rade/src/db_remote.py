"""Turso / libSQL client — a sqlite3-compatible shim over Turso's HTTP API.

Why: Vercel serverless has no persistent disk, so the paper DB lives in
Turso (free tier, SQLite-compatible). Instead of a compiled libsql wheel,
this shim speaks Turso's Hrana-over-HTTP v2 with plain `requests` — no new
dependencies, fully testable offline.

Implements exactly the subset the bot uses:
    conn.execute(sql, params) -> cursor (fetchone/fetchall/iteration)
    conn.executescript(script)          (statements split on ';')
    conn.commit()                       (no-op: HTTP autocommits)
    conn.execute("PRAGMA …")            (swallowed — no-op on Turso)

Rows come back as plain dicts, so row["col"] indexing works everywhere.
"""
from __future__ import annotations

import base64
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

import requests

from .log import logger


def _encode_arg(v: Any) -> Dict:
    # Hrana v2 JSON: integer values are STRINGS (precision safety), floats
    # are JSON numbers (docs.turso.tech/sdk/http/reference)
    if v is None:
        return {"type": "null", "value": None}
    if isinstance(v, bool):
        return {"type": "integer", "value": str(int(v))}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": float(v)}
    if isinstance(v, bytes):
        return {"type": "blob", "value": base64.b64encode(v).decode()}
    return {"type": "text", "value": str(v)}


def _decode_cell(cell: Optional[Dict]) -> Any:
    if cell is None or cell.get("type") == "null":
        return None
    t, v = cell.get("type"), cell.get("value")
    if t == "integer":
        return int(v)
    if t == "float":
        return float(v)
    if t == "boolean":
        return bool(v)
    if t == "blob":
        return base64.b64decode(v or "")
    return v   # text and anything opaque


class TursoError(sqlite3.OperationalError):
    """Subclasses sqlite3.OperationalError so that ALL existing handlers of
    sqlite errors (e.g. the `_init` migration loop that swallows
    'duplicate column') work transparently on the Turso backend."""


class TursoRow(dict):
    """A result row: dict access r["col"] AND positional access r[0]
    (sqlite3.Row compatibility — src/stats.py and friends use both)."""

    def __init__(self, cols: List[str], values: List[Any]):
        super().__init__(zip(cols, values))
        self._values = tuple(values)

    def __getitem__(self, k):
        if isinstance(k, int):
            return self._values[k]
        return super().__getitem__(k)

    def keys(self):
        return super().keys()


class TursoCursor:
    def __init__(self, cols: List[str], rows: List[List[Any]]):
        self._cols = cols
        self._rows = [TursoRow(cols, r) for r in rows]
        self._i = 0

    def fetchone(self) -> Optional[Dict]:
        if self._i < len(self._rows):
            r = self._rows[self._i]
            self._i += 1
            return r
        return None

    def fetchall(self) -> List[Dict]:
        out = self._rows[self._i:]
        self._i = len(self._rows)
        return out

    def __iter__(self):
        return iter(self._rows)


class TursoConn:
    """sqlite3-compatible facade for one Turso database."""

    def __init__(self, url: str, auth_token: str, timeout: int = 20):
        url = url.strip()
        # Turso hands out libsql:// URLs; its Hrana-over-HTTP endpoint is the
        # https:// form of the same host (requests cannot speak libsql://)
        if url.startswith("libsql://"):
            url = "https://" + url[len("libsql://"):]
        elif url.startswith("wss://"):
            url = "https://" + url[len("wss://"):]
        self.url = url.rstrip("/")
        self.auth_token = auth_token
        self.timeout = timeout
        self.session = requests.Session()
        self.row_factory = None   # accepted for compatibility; rows are dicts

    # ---------------------------------------------------------- #
    def _post(self, path: str, body: Dict) -> Dict:
        r = self.session.post(
            f"{self.url}{path}", json=body,
            headers={"Authorization": f"Bearer {self.auth_token}"},
            timeout=self.timeout)
        if r.status_code != 200:
            raise TursoError(f"HTTP {r.status_code}: {r.text[:150]}")
        return r.json()

    def _parse_result(self, result: Dict) -> Tuple[List[str], List[List[Any]]]:
        res = result.get("response") or {}
        if result.get("type") == "error":
            err = result.get("error") or {}
            raise TursoError(str(err.get("message") or err)[:200])
        rr = res.get("result") or {}
        cols = [c.get("name", "") for c in rr.get("cols") or []]
        rows = [[_decode_cell(c) for c in row] for row in rr.get("rows") or []]
        return cols, rows

    # ---------------------------------------------------------- #
    def execute(self, sql: str, params: Optional[List[Any]] = None) -> TursoCursor:
        if sql.strip().upper().startswith("PRAGMA"):
            return TursoCursor([], [])          # not supported remotely: no-op
        stmt: Dict[str, Any] = {"sql": sql}
        if params:
            stmt["args"] = [_encode_arg(p) for p in params]
        # the platform exposes ONLY /v2/pipeline (single statements included);
        # self-contained request: execute + close (no baton continuity needed)
        body: Dict[str, Any] = {"requests": [
            {"type": "execute", "stmt": stmt},
            {"type": "close"},
        ]}
        try:
            data = self._post("/v2/pipeline", body)
        except TursoError:
            raise
        except Exception as e:
            raise TursoError(f"request failed: {e}") from e
        first = (data.get("results") or [{}])[0]
        if first.get("type") != "ok":
            err = first.get("error") or {}
            raise TursoError(str(err.get("message") or err)[:200])
        cols, rows = self._parse_result(first)
        return TursoCursor(cols, rows)

    def executescript(self, script: str) -> None:
        stmts = [s.strip() for s in script.split(";") if s.strip()]
        stmts = [s for s in stmts if not s.upper().startswith("PRAGMA")]
        if not stmts:
            return
        requests_body = {"requests": [
            {"type": "execute", "stmt": {"sql": s}} for s in stmts
        ] + [{"type": "close"}]}
        data = self._post("/v2/pipeline", requests_body)
        for res in data.get("results") or []:
            if res.get("type") != "ok":
                # CREATE TABLE IF NOT EXISTS races can fail benignly; surface others
                err = res.get("error") or {}
                msg = str(err.get("message") or err)[:150]
                if "already exists" in msg.lower():
                    continue
                raise TursoError(msg)

    def commit(self) -> None:      # HTTP autocommits; kept for API compatibility
        return None

    def cursor(self) -> "TursoConn":
        # our code always uses conn.execute directly; return self for compat
        return self

    def close(self) -> None:
        self.session.close()


def make_turso_conn(url: str, token: str, timeout: int = 20) -> TursoConn:
    """Factory + connectivity sanity check (SELECT 1). Raises TursoError."""
    conn = TursoConn(url, token, timeout=timeout)
    c = conn.execute("SELECT 1")
    if c.fetchone() is None:
        raise TursoError("SELECT 1 returned no rows")
    return conn
