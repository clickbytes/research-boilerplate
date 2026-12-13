"""Review both directions on disposable records and resume without losing a passage."""

import json
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import protocol
import query
import records as R


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for change in (patch.object(R, "ROOT", tmp.name), patch.object(R, "branch", return_value="sample")):
            change.start()
            self.addCleanup(change.stop)
        self.put("Q-4100", "status: answered\nanswered_by: [C-4102, C-4103, I-4100]",
                 "## The question\nHow much?\n## Where it stands\nConditional on C-4101.")
        self.put("C-4101", "status: assumed\nsources: [S-4100]\nstatement_check: found in part",
                 "## Statement\nEqual rates.\n## Evidence\nPage 2.\n## What would end it\nA pause.")
        for ident, result in (("C-4102", "Double."), ("C-4103", "Triple.")):
            self.put(ident, "status: derived\nassumes: [C-4101]\nproof: proofs/rates.md",
                     f"## Statement\n{result}\n## Evidence\n[Proof](../proofs/rates.md#sum)\n"
                     "## Alternative explanation\nUneven flow.\n## What would end it\nA different total.")
        self.proof = self.root / "proofs/rates.md"
        self.proof.parent.mkdir()
        self.proof.write_text("## Sum\nAdd the measured rates.\n## Other\nUncited material.", encoding="utf-8")
        self.put("S-4100", "reading_level: extract", "## Limits\nOne café.\n## What was taken from it\nLog.")
        self.put("I-4100", "status: closed\nquestion: Q-4100",
                 "## Prediction, written before the result\nIncreasing.\n## Method\nIntegrate.\n## Result\nC-4101.")
        self.put("Q-4105", "status: open", "## The question\nCheck C-4101.\n## What would close it\nMore data.")
        self.put("C-4104", "status: reported\nreconstructions: [C-4102]", "## Statement\nOriginal account.")

    def put(self, ident, fields, body):
        kind = R.PREFIX_KIND[ident[0]]
        R.write_text(R.path(R.KINDS[kind]["folder"], ident + ".md"),
                     f"---\nid: {ident}\nkind: {kind}\n{fields}\n---\n{body}\n")

    def read(self, *args):
        return json.loads(query.execute("review", [*args, "--json"]))

    def test_shared_support_proof_and_limits(self):
        text = query.execute("review", ["Q-4100"])
        self.assertEqual(text.count("Equal rates."), 1)
        self.assertEqual(text.count("assumes C-4101"), 2)
        self.assertEqual(text.count("Add the measured rates."), 1)
        self.assertNotIn("Uncited material.", text)
        self.assertNotIn("Integrate.", text)
        for term in ("Double.", "Triple.", "found in part", "extract", "One café.", "A pause.",
                     "Uneven flow.", "A different total.", "Conditional on C-4101."):
            self.assertIn(term, text)
        rows = self.read("Q-4100", "--details")["passages"]
        for key in ("I-4100#prediction", "I-4100#method", "I-4100#result", "S-4100#what-was-taken-from-it"):
            self.assertIn(key, rows)

    def test_unanswered_question_preserves_leads(self):
        rows = self.read("Q-4105")["passages"]
        self.assertIn("no recorded answer", rows["Q-4105"])
        self.assertIn("leads", rows["Q-4105"])
        self.assertIn("C-4101#statement", rows)
        self.assertIn("More data.", rows["Q-4105#what-would-close-it"])

    def test_reverse_priorities_settle_before_paging(self):
        rows = self.read("C-4101", "--reverse")["passages"]
        self.assertIn("Q-4100 answered_by C-4102", rows["Q-4100"])
        self.assertIn("also answered_by C-4103", rows["Q-4100"])
        self.assertIn("I-4100 question Q-4100", rows["I-4100"])
        self.assertIn("reconstruction only", rows["C-4104"])
        self.assertIn("mention only", rows["Q-4105"])
        empty = self.read("Q-4105", "--reverse", "--max-bytes", "512")
        self.assertTrue(empty["complete"])
        self.assertEqual(empty["passages"], {})
        self.assertIsNone(empty["continuation"])

    def test_bounded_pages_reassemble_in_order(self):
        for args in (["Q-4100", "--details"], ["C-4101", "--reverse"]):
            full = list(self.read(*args)["passages"].items())
            seen, resume = [], []
            while True:
                text = query.execute("review", [*args, "--json", "--limit", "3", "--max-bytes", "512", *resume])
                self.assertLessEqual(len(text.encode()), 512)
                page = json.loads(text)
                self.assertIn(len(page["passages"]), (1, 2, 3))
                seen.extend(page["passages"].items())
                self.assertEqual(seen, full[:len(seen)])
                if page["complete"]:
                    self.assertIsNone(page["continuation"])
                    self.assertFalse(page["omitted"])
                    break
                self.assertEqual(page["omitted"], {"pending": len(full) - len(seen)})
                self.assertEqual(page["next"], full[len(seen)][0])
                resume = page["continuation"].split()
                self.assertEqual(resume[0], "--resume")
            self.assertEqual(seen, full)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.read("Q-4100", "--max-bytes", "1")

    def test_cursor_binds_record_mode_format_branch_and_files(self):
        resume = self.read("Q-4100", "--limit", "1")["continuation"].split()
        for args in (["Q-4100", "--resume", "invalid"], ["C-4101", *resume], ["Q-4100", "--reverse", *resume],
                     ["Q-4100", "--details", *resume]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.read(*args)
        with self.assertRaises(ValueError):
            query.execute("review", ["Q-4100", *resume])
        with patch.object(R, "branch", return_value="other"), self.assertRaises(ValueError):
            self.read("Q-4100", *resume)
        # An edit outside the selected rows still changes the project revision.
        old = self.proof.read_text(encoding="utf-8")
        self.proof.write_text(old.replace("Uncited material.", "New appendix."), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.read("Q-4100", *resume)

    def test_deep_chain_and_cycle(self):
        graph = SimpleNamespace(records={}, sections={}, proof=lambda ident: "", errors=[], revision="case")
        keys = [f"C-{n:04d}" for n in range(1100, 0, -1)]
        for i, ident in enumerate(keys):
            fields = dict(status="assumed", assumes=keys[i + 1:i + 2])
            graph.records[ident] = dict(id=ident, kind="claim", fields=fields)
            graph.sections[ident] = {"statement": "A premise."}
        data = json.loads(query.execute("review", [keys[0], "--json"], graph=graph))
        statements = [key for key in data["passages"] if key.endswith("#statement")]
        self.assertEqual(statements, [key + "#statement" for key in reversed(keys)])
        graph.records[keys[-1]]["fields"]["assumes"] = [keys[0]]
        with self.assertRaisesRegex(ValueError, "cycle"):
            query.execute("review", [keys[0], "--limit", "1"], graph=graph)
        self.put("C-4200", "status: open\nassumes: [C-4201]", "## Statement\nFirst.")
        self.put("C-4201", "status: open\nassumes: [C-4200]", "## Statement\nSecond.")
        warning = query.execute("review", ["C-4200", "--reverse"])
        for term in ("cycle", "C-4200", "C-4201"):
            self.assertIn(term, warning)

    def test_protocol_is_read_only_and_resumes_the_same_page(self):
        def snapshot():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

        before = snapshot()
        for mode in ("reverse", "details"):
            args = ["C-4101", "--" + mode, "--limit", "1"]
            options = {"id": "C-4101", mode: True, "limit": 1}
            page = protocol.call("review", options)
            self.assertEqual(page, query.execute("review", args))
            token = re.search(r"--resume (\S+)", page)[1]
            self.assertEqual(protocol.call("review", dict(options, resume=token)),
                             query.execute("review", [*args, "--resume", token]))
        for bad in ({"receipt": True}, {"reverse": True, "details": True}, {"resume": "--receipt"}):
            with self.assertRaises(ValueError):
                protocol.call("review", dict(bad, id="Q-4100"))
        self.assertEqual(snapshot(), before)
