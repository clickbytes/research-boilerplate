"""Offline acceptance checks for the lab-research evidence workflow."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".agents/skills/lab-research/scripts"))
import evidence  # noqa: E402


class EvidenceWorkflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name) / "study"
        self.project.mkdir()
        shutil.copytree(ROOT / "tools", self.project / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(ROOT / "research.py", self.project)
        (self.project / "CHANGELOG.md").write_text("## Unreleased\n")
        (self.project / "HYPOTHESIS.md").write_text("## Statement\nSynthetic study.\n")

        (self.project / "pyproject.toml").write_text('version = "0.1.0"\n')
        (self.project / "CITATION.cff").write_text("repository-code: https://github.com/example/study\n")
        for folder in ("questions", "claims", "tasks", "decisions", "iterations", "sources"):
            (self.project / folder).mkdir()

    def cli(self, *args):
        return subprocess.run([sys.executable, "-X", "utf8", "research.py", *args],
                              cwd=self.project, capture_output=True, text=True, encoding="utf-8")

    def put(self, folder, ident, fields, body):
        path = self.project / folder / (ident + ".md")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\nid: {ident}\nkind: {folder[:-1]}\n{fields}\n---\n{body}\n", encoding="utf-8")

    def test_discriminating_prediction_requires_valid_control(self):
        # A = 2x and B = x+1 agree at x=1. Repeating that point cannot
        # separate them. Freeze both predictions at x=3 before observing y.
        predictions = (6, 4)
        tolerance = 0.01
        for control, observed, expected in ((2, 6, "supports"), (2, 4, "refutes"),
                                            (2, 5, "inconclusive"), (0, 6, "failed")):
            a, b = (abs(observed - y) <= tolerance for y in predictions)
            self.assertEqual(evidence.evaluate_outcome(
                inputs_present=True, controls_valid=abs(control - 2) <= tolerance,
                discriminates=a != b, prediction_favored=a), expected)

    def test_find_trace_and_context_surface_prediction_and_provenance(self):
        self.put("claims", "C-9301", "title: Shared calibration\ntype: observation\nstatus: checked\n"
                 "novelty: known\nstatement_check: not compared\nintroduced: 0.1.0\n"
                 "sources: []\nassumes: []\nevidence: [data/shared.csv@rev-a]",
                 "## Statement\nCalibration equals 2 meters.\n## Evidence\nShared measurement.")
        self.put("claims", "C-9302", "title: Consumer transfer\ntype: conjecture\nstatus: open\n"
                 "novelty: unknown\nstatement_check: not compared\nintroduced: 0.1.0\n"
                 "sources: []\nassumes: [C-9301]\nevidence: [data/shared.csv@rev-b]",
                 "## Statement\nTransferred calibration equals 2 seconds.\n## Evidence\nUnit and revision mismatch.")
        self.put("claims", "C-9303", "title: Second consumer\ntype: observation\nstatus: checked\n"
                 "novelty: known\nstatement_check: found\nintroduced: 0.1.0\n"
                 "sources: []\nassumes: [C-9301]\nevidence: [data/shared.csv@rev-a]",
                 "## Statement\nSecond consumer shares the measurement.\n## Evidence\nSame owner, count once.")
        for args, expected in ((('find', 'Shared calibration'), 'C-9301'),
                               (('trace', 'C-9302', '--depth', '2'), 'C-9301'),
                               (('context', 'C-9302', '--details'), 'C-9302'),
                               (('impact', 'C-9301', '--depth', '2'), 'C-9302')):
            result = self.cli(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(expected, result.stdout)
        # Two consumers point to one underlying evidence item: preserve the owner and flag both
        # incompatible revision and unit; do not infer support for the consumer.
        owner = (self.project / "claims/C-9301.md").read_text(encoding="utf-8")
        consumer = (self.project / "claims/C-9302.md").read_text(encoding="utf-8")
        second = (self.project / "claims/C-9303.md").read_text(encoding="utf-8")
        self.assertIn("data/shared.csv@rev-a", owner)
        self.assertIn("data/shared.csv@rev-b", consumer)
        self.assertIn("2 meters", owner)
        self.assertIn("2 seconds", consumer)
        self.assertIn("status: open", consumer)
        self.assertIn("data/shared.csv@rev-a", second)

        transfer = {"owner": {"id": "C-9301", "revision": "rev-a", "evidence_root": "data/shared.csv",
                              "quantity": "calibration", "unit": "meters", "regime": "lab"},
                    "consumers": [
                        {"id": "C-9302", "revision": "rev-b", "evidence_root": "data/shared.csv",
                         "quantity": "calibration", "unit": "seconds", "regime": "lab"},
                        {"id": "C-9303", "revision": "rev-a", "evidence_root": "data/shared.csv",
                         "quantity": "calibration", "unit": "meters", "regime": "lab"}]}
        checked = evidence.evaluate_transfer(transfer["owner"], transfer["consumers"])
        self.assertEqual(checked["evidence_source_count"], 1)
        self.assertEqual(checked["transfers"][0]["disposition"], "quarantine")
        self.assertEqual(set(checked["transfers"][0]["issues"]),
                         {"revision_mismatch", "incompatible_quantity_or_unit"})
        self.assertEqual(checked["transfers"][1]["disposition"], "comparable")
        # Also exercise the helper as a standalone offline command.
        run = subprocess.run([sys.executable, str(ROOT / ".agents/skills/lab-research/scripts/evidence.py"),
                              "transfer"], input=json.dumps(transfer), capture_output=True,
                             text=True, encoding="utf-8")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), checked)

    def test_trial_outcomes_do_not_auto_promote_exported_claims(self):
        outcomes = ("supports", "refutes", "inconclusive", "failed", "not-run")
        classified = [
            evidence.evaluate_outcome(inputs_present=True, controls_valid=True,
                                      discriminates=True, prediction_favored=True),
            evidence.evaluate_outcome(inputs_present=True, controls_valid=True,
                                      discriminates=True, prediction_favored=False),
            evidence.evaluate_outcome(inputs_present=True, controls_valid=True, discriminates=False),
            evidence.evaluate_outcome(inputs_present=True, controls_valid=False, discriminates=False),
            evidence.evaluate_outcome(inputs_present=False, controls_valid=False, discriminates=False),
        ]
        self.assertEqual(tuple(classified), outcomes)
        for index, outcome in enumerate(outcomes, 9401):
            self.put("iterations", f"I-{index}",
                     f"title: Trial {outcome}\nstatus: closed\nquestion: Q-0001\nversion: 0.1\n"
                     "opened: 2026-01-01\nclosed: 2026-01-02",
                     "## Question\nSynthetic trial.\n## Prediction, written before the result\n"
                     "Prediction remains unchanged.\n## Method\nFrozen control.\n## Result\n"
                     f"Outcome: {outcome}; input rev-a; code rev-b; command: synthetic-check.")
        self.put("claims", "C-9401", "title: Preliminary result\ntype: conjecture\nstatus: open\n"
                 "novelty: unknown\nstatement_check: not compared\nintroduced: 0.1.0\n"
                 "sources: []\nassumes: []\nevidence: [iterations/I-9401.md]",
                 "## Statement\nA synthetic proposition.\n## What would end it\nA counterexample.")
        # Exercise the actual offline exporter in the disposable project.
        result = subprocess.run([sys.executable, "tools/findings.py"], cwd=self.project,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        exported = json.loads(result.stdout)
        claim = next(row for row in exported["claims"] if row["id"] == "C-9401")
        self.assertEqual(claim["status"], "open")
        self.assertEqual(exported["counts"]["claims"]["open"], 1)
        for outcome in outcomes:
            self.assertIn(outcome, " ".join(p.read_text(encoding="utf-8") for p in
                                             (self.project / "iterations").glob("I-94*.md")))
        self.assertEqual(len([c["id"] for c in exported["claims"] if c["id"] == "C-9401"]), 1)


if __name__ == "__main__":
    unittest.main()
