"""Synthetic offline tests for local delegation routing and accounting."""
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import delegation as D


class DelegationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.records = {"T-0001": {"id": "T-0001", "kind": "task",
                                  "fields": {"title": "Synthetic task", "sort": "work",
                                             "status": "open", "needs": ["data"]}}}
        self.agentflow = types.SimpleNamespace(run=lambda argv: {"task": argv[1], "brief": "synthetic"})

    def tearDown(self):
        self.temp.cleanup()

    def run_assignment(self):
        with patch.object(D.R, "ROOT", self.root), patch.object(D.R, "load_all", return_value=self.records), patch.dict(sys.modules,
                {"agentflow": self.agentflow}):
            return D.run(["delegate", "T-0001"], root=self.root)

    def retry(self, item):
        with patch.object(D.R, "ROOT", self.root), patch.object(D.R, "load_all", return_value=self.records), patch.dict(
                sys.modules, {"agentflow": self.agentflow}):
            return D.run(["delegate", "retry", item["id"]], root=self.root)

    def test_retry_rechecks_current_authority_before_reserving(self):
        item = self.run_assignment()["assignment"]
        D.record_attempt(item["id"], status="failed", root=self.root)
        fields = self.records["T-0001"]["fields"]
        for change in ({"sort": "decide"}, {"needs": ["author"]}, {"status": "done"},
                       {"blocked_by": ["Q-0002"]}, {"title": "Publish the paper"}):
            with self.subTest(change=change), patch.dict(fields, change), self.assertRaises(ValueError):
                self.retry(item)
        self.records["I-0002"] = {"kind": "iteration", "fields": {"status": "running"}}
        with self.assertRaisesRegex(ValueError, "iteration changed"):
            self.retry(item)
        self.assertEqual(D.summary(root=self.root)["active_assignments"], 0)

    def test_failed_control_retires_redundant_packet(self):
        baseline = self.run_assignment()
        self.records["T-0002"] = dict(self.records["T-0001"], id="T-0002")
        with patch.object(D.R, "ROOT", self.root), patch.object(D.R, "load_all", return_value=self.records), patch.dict(
                sys.modules, {"agentflow": self.agentflow}):
            redundant = D.run(["delegate", "T-0002"], root=self.root)["assignment"]
        failed = D.record_attempt(baseline["assignment"]["id"], status="failed",
                                  error="baseline mismatch", actual_cost_usd=0.01, root=self.root)
        self.assertEqual(failed["assignment"]["attempts"][-1]["error"], "baseline mismatch")
        result = D.run(["delegate", "settle", json.dumps(dict(
            assignment_id=redundant["id"], status="cancelled", actual_cost_usd=0,
            error="control failed before launch"))], root=self.root)
        self.assertEqual(result["resources"]["active_assignments"], 0)
        self.assertEqual(result["resources"]["used"]["cost_usd"], 0.01)
        self.assertEqual(result["assignment"]["status"], "cancelled")
        with self.assertRaises(ValueError):
            self.retry(redundant)

    def test_assignment_reserves_budget_and_distinct_reviewer(self):
        result = self.run_assignment()
        self.assertEqual(result["status"], "assigned")
        self.assertEqual(result["assignment"]["model"], "small")
        self.assertNotEqual(result["assignment"]["model"], result["assignment"]["reviewer_model"])
        self.assertEqual(D.summary(root=self.root)["active_assignments"], 1)

    def test_attempt_persists_actual_accounting_and_failure(self):
        item = self.run_assignment()["assignment"]
        D.record_attempt(item["id"], status="failed", input_tokens=12, output_tokens=0,
                         actual_cost_usd=0.01, error="offline", root=self.root)
        state = json.loads((self.root / D.STATE).read_text(encoding="utf-8"))
        self.assertEqual(state["assignments"][0]["attempts"][0]["error"], "offline")
        self.assertEqual(D.summary(root=self.root)["used"]["cost_usd"], 0.01)

    def test_sensitive_author_task_escalates_without_reservation(self):
        self.records["T-0001"]["fields"]["sort"] = "decide"
        result = self.run_assignment()
        self.assertEqual(result["status"], "escalated")
        self.assertEqual(D.summary(root=self.root)["active_assignments"], 0)

    def test_failed_attempt_retains_reservation_and_escalates(self):
        item = self.run_assignment()["assignment"]
        with self.assertRaises(ValueError):
            self.run_assignment()
        usage = D.run(["delegate", "settle", json.dumps({"assignment_id": item["id"], "status": "failed"})],
                      root=self.root)
        self.assertEqual(usage["resources"]["used"]["cost_usd"], item["reserved_cost_usd"])
        second = self.retry(item)["assignment"]
        self.assertEqual(second["tier"], "medium")
        self.assertNotEqual(second["model"], second["reviewer_model"])

    def test_iteration_cost_is_checked_before_another_reservation(self):
        self.records["I-0001"] = {"id": "I-0001", "kind": "iteration", "fields": {"status": "running"}}
        item = self.run_assignment()["assignment"]
        self.assertEqual(item["iteration"], "I-0001")
        D.record_attempt(item["id"], status="completed", actual_cost_usd=2, root=self.root)
        with self.assertRaisesRegex(ValueError, "budget"):
            self.run_assignment()

    def test_panel_receipt_import_deduplicates(self):
        receipt = {"schema": "researchgraph-panel-receipt/1", "created_at": "stamp", "attempts": [
            {"status": "completed", "input_tokens": 9, "output_tokens": 4, "cost": 0.03, "text": "ok"}]}
        self.assertEqual(D.consume_panel_receipt(receipt, root=self.root)["imported_attempts"], 1)
        with self.assertRaises(ValueError):
            D.consume_panel_receipt(receipt, root=self.root)


if __name__ == "__main__":
    unittest.main()
