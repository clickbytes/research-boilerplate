"""Synthetic offline tests for verification reports and path safety."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from tools import verification


def record(rid, kind, fields, sections):
    front = "\n".join("%s: %s" % (k, v) for k, v in fields.items())
    body = "\n\n".join("## %s\n\n%s" % pair for pair in sections.items())
    return "---\n%s\n---\n\n%s\n" % (front, body)


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for folder in ("claims", "iterations", "sources", "tests", "build"):
            (self.root / folder).mkdir()
        (self.root / "build" / "paper.md").write_text("# Paper\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def claim(self, rid, assumes="[]", evidence="[]", status="computed"):
        fields = {"id": rid, "kind": "claim", "title": rid, "type": "computation",
                  "status": status, "novelty": "known", "statement_check": "not compared",
                  "introduced": "0.1.0", "sources": "[]", "assumes": assumes, "evidence": evidence}
        sections = {"Statement": "A synthetic statement.", "Evidence": "synthetic",
                    "Alternative explanation": "none", "What would end it": "A failing check.",
                    "Against the source": ""}
        (self.root / "claims" / (rid + ".md")).write_text(record(rid, "claim", fields, sections), encoding="utf-8")

    def paper(self, *ids):
        rows = ["# Paper", "", "## 2. Claims and their evidence", "",
                "| Id | Claim | Type | Status | Novelty | Against its source |",
                "| --- | --- | --- | --- | --- | --- |"]
        claims, _ = verification._records(self.root)
        for rid in ids:
            fields = claims[rid]["fields"]
            rows.append("| [%s](../claims/%s.md) | %s | %s | %s | %s | %s |" % (
                rid, rid, fields["title"], fields["type"], fields["status"],
                fields["novelty"], fields["statement_check"]))
        (self.root / "build" / "paper.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

    def test_clean_audit_passes_without_git(self):
        self.claim("C-0001")
        self.paper("C-0001")
        report = verification.audit(self.root, history=False)
        self.assertTrue(report["ok"], report)

    def test_missing_and_refuted_premise_and_cycle_are_reported(self):
        self.claim("C-0001", assumes="[C-0002]")
        self.claim("C-0002", assumes="[C-0001]", status="refuted")
        self.paper("C-0001", "C-0002")
        report = verification.audit(self.root, history=False)
        codes = [x["code"] for x in report["issues"]]
        self.assertIn("unsupported_premise", codes)
        self.assertIn("premise_cycle", codes)

    def test_missing_evidence_and_unfalsifiable_claim_fail(self):
        self.claim("C-0001", evidence="[tests/test_missing.py::test_absent]")
        path = self.root / "claims" / "C-0001.md"
        path.write_text(path.read_text(encoding="utf-8").replace("A failing check.", ""), encoding="utf-8")
        self.paper("C-0001")
        codes = [x["code"] for x in verification.audit(self.root, history=False)["issues"]]
        self.assertIn("missing_evidence", codes)
        self.assertIn("missing_falsifier", codes)

    def test_citation_setting_can_disable_citation_checks(self):
        self.claim("C-0001")
        path = self.root / "claims" / "C-0001.md"
        path.write_text(path.read_text(encoding="utf-8").replace("sources: []", "sources: [S-9999]"), encoding="utf-8")
        (self.root / "research.toml").write_text("[verification]\ncheck_citations = false\n", encoding="utf-8")
        self.paper("C-0001")
        codes = [x["code"] for x in verification.audit(self.root, history=False)["issues"]]
        self.assertNotIn("missing_citation_source", codes)
        self.assertNotIn("missing_bibliography_key", codes)

    def test_evidence_paths_reject_parent_traversal(self):
        with self.assertRaises(ValueError):
            verification._safe(self.root, "../escape")

    def test_output_hash_mismatch_fails_trusted_reproduction(self):
        (self.root / "in.txt").write_text("input", encoding="utf-8")
        spec = {"schema": "research-reproduction/1", "commands": [
            {"name": "synthetic", "trusted": True, "command": ["python", "-c", "print('ok')"],
             "inputs": ["in.txt"], "outputs": ["missing.out"], "output_sha256": {}}
        ]}
        (self.root / "reproduction.json").write_text(json.dumps(spec), encoding="utf-8")
        report = verification.reproduce(self.root)
        self.assertFalse(report["ok"])
        self.assertEqual(report["commands"][0]["missing_outputs"], ["missing.out"])

    def test_baseline_output_hash_detects_changed_reproduction(self):
        (self.root / "output.txt").write_text("checked-in result", encoding="utf-8")
        spec = {"schema": "research-reproduction/1", "commands": [
            {"trusted": True, "command": ["python", "-c", "open('output.txt','w').write('different')"],
             "outputs": ["output.txt"]}
        ]}
        (self.root / "reproduction.json").write_text(json.dumps(spec), encoding="utf-8")
        report = verification.reproduce(self.root)
        self.assertFalse(report["ok"])
        self.assertEqual(report["commands"][0]["output_mismatches"], ["output.txt"])

    def test_prediction_history_uses_first_result_and_later_revisions(self):
        def iteration(prediction, result):
            body = "## Prediction, written before the result\n\n%s\n\n## Result\n\n%s\n" % (prediction, result)
            return {"id": "I-0001", "path": "iterations/I-0001.md", "body": body}

        snapshots = {
            "one": iteration("predict", ""),
            "two": iteration("predict", "observed"),
            "three": iteration("revised", "observed"),
        }

        def run(args, **kwargs):
            if args[:2] == ["git", "log"]:
                return subprocess.CompletedProcess(args, 0, "one\ntwo\nthree\n", "")
            commit = args[2].split(":", 1)[0]
            return subprocess.CompletedProcess(args, 0,
                "---\nkind: iteration\n---\n\n" + snapshots[commit]["body"], "")

        current = iteration("revised", "observed")
        with mock.patch.object(verification.subprocess, "run", side_effect=run):
            findings = verification._prediction_history(self.root, current, True)
        self.assertEqual(findings[0]["code"], "prediction_edited_after_result")
        self.assertEqual(findings[0]["edit_commit"], "three")

    def test_first_real_iteration_can_reuse_the_removed_sample_path(self):
        def body(value):
            return "## Prediction, written before the result\n\n" + value + "\n\n## Result\n\nobserved\n"

        current = {"id": "I-0001", "path": "iterations/I-0001.md", "body": body("real")}
        history = ["sample\nreal\n", "---\nexample: yes\n---\n\n" + body("sample"),
                   "---\nkind: iteration\n---\n\n" + body("real")]
        for value, expected in (("real", False), ("changed", True)):
            current["body"] = body(value)
            with mock.patch.object(verification.subprocess, "run", side_effect=[
                    subprocess.CompletedProcess([], 0, text, "") for text in history]):
                self.assertEqual(bool(verification._prediction_history(self.root, current, True)), expected)

    def test_prediction_worktree_edit_after_single_result_commit_is_detected(self):
        historical = "---\nkind: iteration\n---\n\n## Prediction, written before the result\n\noriginal\n\n## Result\n\nresult\n"
        current = {"id": "I-0001", "path": "iterations/I-0001.md",
                   "body": "## Prediction, written before the result\n\nchanged\n\n## Result\n\nresult\n"}

        def run(args, **kwargs):
            if args[:2] == ["git", "log"]:
                return subprocess.CompletedProcess(args, 0, "only-commit\n", "")
            return subprocess.CompletedProcess(args, 0, historical, "")

        with mock.patch.object(verification.subprocess, "run", side_effect=run):
            findings = verification._prediction_history(self.root, current, True)
        self.assertEqual(findings[0]["edit_commit"], "working-tree")


if __name__ == "__main__":
    unittest.main()
