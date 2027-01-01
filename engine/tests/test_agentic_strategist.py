"""Strategist miner (§12 backlog #4).

LLM proposes hypotheses over host-assembled facts; numbers
pinned, detectors coerced to the known registry, duplicates
dropped, Mock/kill-switch abstain, owner adopts/rejects only.
"""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import s3ntinel.api as api
from s3ntinel.brain.provider import MockProvider
from s3ntinel.brain.strategist import (
    list_proposals,
    mine_proposals,
    transition_proposal,
)


def _ev(ts, event, data):
    return {"timestamp": ts, "event": event, "data": data}


ENTRIES = [
    _ev("2026-12-30T10:00:00+00:00", "POSITION_OPENED", {
        "symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
        "current_stop": 98.0, "risk_usd": 1.0}),
    _ev("2026-12-30T12:00:00+00:00", "POSITION_CLOSED", {
        "symbol": "ETHUSDT", "side": "LONG", "pnl_usd": 1.5, "pnl_r": 1.5,
        "exit_reason": "trailing_stop"}),
    _ev("2026-12-31T10:00:00+00:00", "POSITION_OPENED", {
        "symbol": "ETHUSDT", "side": "LONG", "entry_price": 100.0,
        "current_stop": 98.0, "risk_usd": 1.0}),
    _ev("2026-12-31T12:00:00+00:00", "POSITION_CLOSED", {
        "symbol": "ETHUSDT", "side": "LONG", "pnl_usd": -1.0, "pnl_r": -1.0,
        "exit_reason": "stop_loss"}),
]


class FakeProvider:
    name = "fake-test"

    def __init__(self, payload=None, exc=None):
        self.payload = payload
        self.exc = exc

    def complete_json(self, system, user):
        if self.exc is not None:
            raise self.exc
        return self.payload


VALID = {"proposals": [{
    "statement": "ETHUSDT trailing-stop exits outperform stop-loss exits",
    "detector": "momentum",
    "rationale": "Across 2 closed trades the trailing exit was the winner.",
}]}


class TestMineProposals(unittest.TestCase):
    def test_valid_proposal_stored_with_detector_coercion(self):
        with TemporaryDirectory() as tmp, \
             mock.patch("s3ntinel.execution.journal.ExecutionJournal",
                        lambda: mock.Mock(log=lambda *a, **k: None)):
            out = mine_proposals(ENTRIES, FakeProvider(VALID),
                                 store_path=Path(tmp) / "props.json")
            stored = list_proposals(Path(tmp) / "props.json")
        self.assertTrue(out["available"], out)
        self.assertEqual(len(out["proposals_created"]), 1)
        self.assertEqual(len(stored), 1)
        # "momentum" is not a runnable detector -> coerced to "".
        self.assertEqual(stored[0]["detector"], "")
        self.assertEqual(stored[0]["status"], "proposed")

    def test_invented_number_proposal_dropped(self):
        payload = {"proposals": [{
            "statement": "Expectancy R of 9.99 proves ETHUSDT longs print",
            "detector": "", "rationale": "huge edge",
        }]}
        with TemporaryDirectory() as tmp:
            out = mine_proposals(ENTRIES, FakeProvider(payload),
                                 store_path=Path(tmp) / "props.json")
            self.assertEqual(out["proposals_created"], [])
            self.assertEqual(out["dropped_invalid"], 1)
            self.assertEqual(list_proposals(Path(tmp) / "props.json"), [])

    def test_duplicate_statement_dropped(self):
        payload = {"proposals": [VALID["proposals"][0], VALID["proposals"][0]]}
        with TemporaryDirectory() as tmp, \
             mock.patch("s3ntinel.execution.journal.ExecutionJournal",
                        lambda: mock.Mock(log=lambda *a, **k: None)):
            out = mine_proposals(ENTRIES, FakeProvider(payload),
                                 store_path=Path(tmp) / "props.json")
        self.assertEqual(len(out["proposals_created"]), 1)
        self.assertEqual(out["dropped_duplicate"], 1)

    def test_mock_and_kill_switch_abstain(self):
        with TemporaryDirectory() as tmp:
            store = Path(tmp) / "props.json"
            out = mine_proposals(ENTRIES, MockProvider(), store_path=store)
            self.assertFalse(out["available"])
            self.assertEqual(out["reason"], "no_llm_provider")
            with mock.patch.dict(os.environ,
                                 {"S3NTINEL_DISABLE_ROLES": "strategist"}):
                out = mine_proposals(ENTRIES, FakeProvider(VALID),
                                     store_path=store)
            self.assertEqual(out["reason"], "role_disabled")
            self.assertEqual(list_proposals(store), [])

    def test_empty_journal_abstains(self):
        out = mine_proposals([], FakeProvider(VALID))
        self.assertEqual(out["reason"], "no_journal_evidence")

    def test_provider_error_never_raises(self):
        out = mine_proposals(ENTRIES, FakeProvider(exc=RuntimeError("down")))
        self.assertFalse(out["available"])
        self.assertEqual(out["error_type"], "RuntimeError")


class TestTransition(unittest.TestCase):
    def _seed(self, tmp):
        store = Path(tmp) / "props.json"
        with mock.patch("s3ntinel.execution.journal.ExecutionJournal",
                        lambda: mock.Mock(log=lambda *a, **k: None)):
            mine_proposals(ENTRIES, FakeProvider(VALID), store_path=store)
        return store, list_proposals(store)[0]["id"]

    def test_adopt_creates_hypothesis_stamped(self):
        with TemporaryDirectory() as tmp:
            store, pid = self._seed(tmp)
            with mock.patch(
                    "s3ntinel.execution.research.create_hypothesis",
                    return_value={"id": "hyp-042"}) as create, \
                 mock.patch("s3ntinel.execution.journal.ExecutionJournal",
                            lambda: mock.Mock(log=lambda *a, **k: None)):
                result = transition_proposal(pid, "adopt", store_path=store)
            self.assertEqual(result["status"], "adopted")
            self.assertEqual(result["hypothesis_id"], "hyp-042")
            _stmt, _det, actor = (create.call_args.args[0], create.call_args.args[1],
                                  create.call_args.kwargs.get("actor"))
            self.assertTrue(actor.startswith("strategist:"))

    def test_reject_and_double_decision_refused(self):
        with TemporaryDirectory() as tmp:
            store, pid = self._seed(tmp)
            with mock.patch("s3ntinel.execution.journal.ExecutionJournal",
                            lambda: mock.Mock(log=lambda *a, **k: None)):
                result = transition_proposal(pid, "reject", store_path=store)
                self.assertEqual(result["status"], "rejected")
                with self.assertRaises(ValueError):
                    transition_proposal(pid, "adopt", store_path=store)
                with self.assertRaises(ValueError):
                    transition_proposal("prop-nope", "adopt", store_path=store)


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


class TestStrategistEndpoints(unittest.TestCase):
    def test_list_and_transition_endpoints(self):
        fake = [{"id": "prop-x", "statement": "s", "status": "proposed"}]
        with mock.patch("s3ntinel.brain.strategist.list_proposals",
                        return_value=fake), \
             mock.patch("s3ntinel.brain.strategist.transition_proposal",
                        return_value={"id": "prop-x", "status": "adopted"}):
            with _Server() as srv:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{srv.port}/api/agentic/strategist/proposals",
                        timeout=10) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body["available"])
                self.assertEqual(body["proposals"], fake)
                status, body = _post(
                    srv.port, "/api/agentic/strategist/transition",
                    {"id": "prop-x", "action": "adopt"})
        self.assertEqual(status, 200)
        self.assertEqual(body["proposal"]["status"], "adopted")

    def test_transition_refusal_is_409(self):
        with mock.patch("s3ntinel.brain.strategist.transition_proposal",
                        side_effect=ValueError("already_decided")):
            with _Server() as srv:
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    _post(srv.port, "/api/agentic/strategist/transition",
                          {"id": "prop-x", "action": "adopt"})
        self.assertEqual(ctx.exception.code, 409)


if __name__ == "__main__":
    unittest.main()
