"""Sidecar task queue (§12 backlog #7).

Durable enqueue (idempotent by dedupe key), worker-run execution
with persisted transitions, crash recovery for stuck-running
jobs, daily Strategist scheduling, endpoint envelopes.
"""
import json
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import s3ntinel.api as api
import s3ntinel.brain.tasks as tasks
from s3ntinel.brain.tasks import (
    ensure_daily_strategist,
    enqueue,
    list_jobs,
    run_due_tasks,
)

NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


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


class FakeProvider:
    name = "fake-test"

    def complete_json(self, system, user):
        return {"proposals": [{
            "statement": "ETHUSDT trailing-stop exits outperform",
            "detector": "", "rationale": "1 closed trade so far.",
        }]}


class TestEnqueue(unittest.TestCase):
    def test_unknown_kind_and_bad_payload_refused(self):
        with TemporaryDirectory() as tmp:
            store = Path(tmp) / "tasks.json"
            with self.assertRaises(ValueError):
                enqueue("bogus", store_path=store)
            with self.assertRaises(ValueError):
                enqueue("strategist_mine", payload=["not", "dict"],
                        store_path=store)
            with self.assertRaises(ValueError):
                enqueue("strategist_mine",
                        payload={"blob": "x" * 3000}, store_path=store)
            # Hardening: non-finite floats are not strict JSON and
            # must never reach the store / API responses.
            with self.assertRaises(ValueError):
                enqueue("strategist_mine",
                        payload={"x": float("inf")}, store_path=store)
            with self.assertRaises(ValueError):
                enqueue("strategist_mine",
                        payload={"x": float("nan")}, store_path=store)

    def test_dedupe_returns_existing_active_job(self):
        with TemporaryDirectory() as tmp:
            store = Path(tmp) / "tasks.json"
            first = enqueue("strategist_mine", dedupe_key="daily:2026-12-31",
                            store_path=store)
            second = enqueue("strategist_mine", dedupe_key="daily:2026-12-31",
                             store_path=store)
            self.assertEqual(first["id"], second["id"])
            self.assertEqual(len(list_jobs(store)), 1)

    def test_ensure_daily_once_per_day(self):
        with TemporaryDirectory() as tmp:
            store = Path(tmp) / "tasks.json"
            self.assertIsNotNone(
                ensure_daily_strategist(store, now=NOW))
            self.assertIsNone(ensure_daily_strategist(store, now=NOW))
            self.assertIsNotNone(
                ensure_daily_strategist(store, now=NOW + timedelta(days=1)))


class TestRunDue(unittest.TestCase):
    def test_strategist_job_executes_and_records(self):
        with TemporaryDirectory() as tmp:
            store = Path(tmp) / "tasks.json"
            strat = Path(tmp) / "props.json"
            enqueue("strategist_mine", store_path=store)
            with mock.patch("s3ntinel.execution.journal.ExecutionJournal",
                            lambda: mock.Mock(log=lambda *a, **k: None)):
                ran = run_due_tasks(ENTRIES, FakeProvider(), store_path=store,
                                    strategist_store=strat, now=NOW)
            self.assertEqual(len(ran), 1)
            self.assertEqual(ran[0]["status"], "done")
            self.assertEqual(len(ran[0]["result"]["created_ids"]), 1)
            jobs = list_jobs(store)
            self.assertEqual(jobs[0]["status"], "done")

    def test_executor_failure_marks_job_failed(self):
        with TemporaryDirectory() as tmp:
            store = Path(tmp) / "tasks.json"
            enqueue("strategist_mine", store_path=store)
            original = tasks._EXECUTORS["strategist_mine"]
            tasks._EXECUTORS["strategist_mine"] = (
                lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
            try:
                ran = run_due_tasks(ENTRIES, FakeProvider(), store_path=store)
            finally:
                tasks._EXECUTORS["strategist_mine"] = original
            self.assertEqual(ran[0]["status"], "failed")
            self.assertEqual(ran[0]["error_type"], "RuntimeError")

    def test_stuck_running_resets_and_attempts_cap_fails(self):
        with TemporaryDirectory() as tmp:
            store = Path(tmp) / "tasks.json"
            store.write_text(json.dumps({"version": 1, "jobs": {
                "task-stuck": {
                    "id": "task-stuck", "kind": "daily_digest",
                    "status": "running", "enqueued_at": "2026-12-31T00:00:00+00:00",
                    "started_at": "2026-12-31T00:01:00+00:00",
                    "finished_at": None, "attempts": 0,
                    "dedupe_key": None, "payload": {},
                    "result": None, "error_type": None},
                "task-dead": {
                    "id": "task-dead", "kind": "daily_digest",
                    "status": "running", "enqueued_at": "2026-12-30T00:00:00+00:00",
                    "started_at": "2026-12-30T00:01:00+00:00",
                    "finished_at": None, "attempts": 3,
                    "dedupe_key": None, "payload": {},
                    "result": None, "error_type": None},
            }}), encoding="utf-8")
            logged = []
            with mock.patch(
                    "s3ntinel.brain.digest.journal_daily_digest",
                    return_value={"journaled": True, "date": "2026-12-31"}):
                ran = run_due_tasks(ENTRIES, FakeProvider(), store_path=store,
                                    now=NOW)
            by_id = {j["id"]: j for j in list_jobs(store)}
            self.assertEqual(by_id["task-stuck"]["status"], "done")
            self.assertEqual(by_id["task-dead"]["status"], "failed")
            self.assertEqual(by_id["task-dead"]["error_type"],
                             "AttemptsExceeded")
            self.assertEqual([j["id"] for j in ran], ["task-stuck"])


class _Server:
    def __enter__(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def _post(port, path, payload):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


class TestTaskEndpoints(unittest.TestCase):
    def test_list_and_enqueue(self):
        fake_jobs = [{"id": "task-1", "kind": "strategist_mine",
                      "status": "pending"}]
        with mock.patch("s3ntinel.brain.tasks.list_jobs",
                        return_value=fake_jobs), \
             mock.patch("s3ntinel.brain.tasks.enqueue",
                        return_value=fake_jobs[0]):
            with _Server() as srv:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{srv.port}/api/agentic/tasks",
                        timeout=10) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(body["tasks"], fake_jobs)
                status, body = _post(srv.port, "/api/agentic/tasks",
                                     {"kind": "strategist_mine"})
        self.assertEqual(status, 200)
        self.assertEqual(body["task"]["id"], "task-1")

    def test_enqueue_unknown_kind_409(self):
        with mock.patch("s3ntinel.brain.tasks.enqueue",
                        side_effect=ValueError("unknown_kind")):
            with _Server() as srv:
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    _post(srv.port, "/api/agentic/tasks", {"kind": "bogus"})
        self.assertEqual(ctx.exception.code, 409)


if __name__ == "__main__":
    unittest.main()
