"""Agentic S0 (fused-brain inventory + role contracts) tests.

Behaviour-neutral sidecar: the inventory must cover the whole §12
roster, keep execution deterministic and the Risk Officer code,
fingerprint prompts stably, and the citation validator must void
claims whose numbers don't match their source records.
"""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from s3ntinel import api
from s3ntinel.brain.inventory import (
    ROLE_CONTRACTS, build_inventory, prompt_fingerprint, validate_citations,
)

ROSTER = {"scout", "researcher", "reviewer", "risk_officer", "strategist",
          "reflector", "reporter", "operator", "executor"}


class TestRoleContracts(unittest.TestCase):
    def test_roster_complete(self):
        self.assertEqual({r["role"] for r in ROLE_CONTRACTS}, ROSTER)

    def test_each_contract_states_io_permissions_and_failure(self):
        for r in ROLE_CONTRACTS:
            for key in ("purpose", "inputs", "outputs", "permissions",
                        "forbidden", "failure_mode"):
                self.assertTrue(r.get(key), f"{r['role']}.{key} missing")
            self.assertIn(r["kind"], ("deterministic", "llm", "code"))

    def test_risk_officer_and_executor_are_never_llm(self):
        by_role = {r["role"]: r for r in ROLE_CONTRACTS}
        self.assertEqual(by_role["risk_officer"]["kind"], "code")
        self.assertEqual(by_role["executor"]["kind"], "deterministic")
        self.assertIn("execute", " ".join(by_role["executor"]["permissions"]))
        for role in ("researcher", "reviewer", "strategist", "reflector",
                     "reporter", "operator"):
            self.assertEqual(by_role[role]["kind"], "llm", role)

    def test_reviewer_never_sees_researcher_reasoning(self):
        reviewer = next(r for r in ROLE_CONTRACTS if r["role"] == "reviewer")
        joined = " ".join(reviewer["inputs"] + reviewer["forbidden"]).lower()
        self.assertIn("never the researcher's reasoning", joined)


class TestInventory(unittest.TestCase):
    def test_fused_brain_map_covers_live_facts(self):
        inv = build_inventory()
        fused = inv["fused_brain"]
        self.assertEqual(fused["fused_roles"], ["researcher", "reviewer"])
        self.assertIn("contradictions", fused["inputs"])
        self.assertIn("APPROVE", fused["output_schema"]["decision"])
        self.assertIn("fail closed", fused["failure_mode"])
        modules = {c["module"] for c in fused["call_sites"]}
        self.assertEqual(modules, {"s3ntinel/daemon.py",
                                   "s3ntinel/execution/paper.py",
                                   "s3ntinel/api.py"})
        self.assertTrue(fused["known_gaps_vs_contracts"])

    def test_inventory_is_json_serializable(self):
        json.dumps(build_inventory())  # must not raise

    def test_prompt_fingerprints_present_and_stable(self):
        fp = build_inventory()["prompt_fingerprints"]["analyst_system_prompt"]
        self.assertEqual(len(fp), 64)  # sha256 hex
        self.assertEqual(fp, build_inventory()["prompt_fingerprints"]["analyst_system_prompt"])
        self.assertNotEqual(prompt_fingerprint("a"), prompt_fingerprint("b"))


class TestCitationValidator(unittest.TestCase):
    def test_matching_claims_pass(self):
        ev = {"e1": 12.5, "e2": {"value": 3}}
        ok, errors = validate_citations(
            [{"evidence_id": "e1", "value": 12.5},
             {"evidence_id": "e2", "value": 3}], ev)
        self.assertTrue(ok, errors)

    def test_invented_number_voids_claim(self):
        ok, errors = validate_citations(
            [{"evidence_id": "e1", "value": 999.0}], {"e1": 12.5})
        self.assertFalse(ok)
        self.assertTrue(any("!=" in e for e in errors))

    def test_unknown_id_and_bad_shapes_are_errors_not_exceptions(self):
        ok, errors = validate_citations(
            [{"evidence_id": "nope", "value": 1},
             "junk",
             {"evidence_id": "e1", "value": "x"}], {"e1": 1.0})
        self.assertFalse(ok)
        self.assertEqual(len(errors), 3)
        ok, _ = validate_citations("not-a-list", {})
        self.assertFalse(ok)
        ok, _ = validate_citations([], "not-a-mapping")
        self.assertFalse(ok)

    def test_non_finite_values_void_claims(self):
        # NaN comparisons are always False, so a naive tolerance
        # check waves them through; both sides must be finite.
        for bad in (float("nan"), float("inf"), float("-inf")):
            ok, errors = validate_citations(
                [{"evidence_id": "e1", "value": bad}], {"e1": 12.5})
            self.assertFalse(ok, bad)
            self.assertTrue(any("not finite" in e for e in errors), bad)
            ok, errors = validate_citations(
                [{"evidence_id": "e1", "value": 12.5}], {"e1": bad})
            self.assertFalse(ok, bad)
            self.assertTrue(any("not finite" in e for e in errors), bad)

    def test_returned_inventory_cannot_corrupt_contracts(self):
        inv = build_inventory()
        inv["roles"][0]["inputs"].append("INJECTED")
        inv["fused_brain"]["call_sites"].append({"module": "evil.py"})
        fresh = build_inventory()
        self.assertNotIn("INJECTED", fresh["roles"][0]["inputs"])
        self.assertNotIn("evil.py",
                         {c["module"] for c in fresh["fused_brain"]["call_sites"]})

    def test_zero_evidence_requires_exact_zero(self):
        ok, _ = validate_citations([{"evidence_id": "z", "value": 0.0}], {"z": 0})
        self.assertTrue(ok)
        ok, errors = validate_citations([{"evidence_id": "z", "value": 0.5}], {"z": 0})
        self.assertFalse(ok)


class TestEndpoint(unittest.TestCase):
    def test_inventory_endpoint_envelope(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), api.S3ntinelAPIHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/agentic/inventory", timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        finally:
            server.shutdown()
            server.server_close()
        self.assertTrue(body["available"])
        inv = body["inventory"]
        self.assertEqual(inv["slice"], "S0")
        self.assertEqual({r["role"] for r in inv["roles"]}, ROSTER)


if __name__ == "__main__":
    unittest.main()
