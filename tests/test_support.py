"""Receipt reuse and review of evidence are independent in a context read."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import query
import records as R


class Support(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for change in (patch.object(R, "ROOT", str(self.root)), patch.object(R, "branch", return_value="")):
            change.start()
            self.addCleanup(change.stop)
        self.put("Q-8600", "status: answered\nanswered_by: [C-8602, C-8603]", "## The question\nHow much?")
        self.premise = self.put("C-8601", "status: assumed",
                                "## Statement\nSteady flow.\n## What would end it\nA pause.")
        self.put("C-8604", "status: derived\nassumes: [C-8601]", "## Statement\nEqual hourly volumes.")
        self.put("C-8602", "status: derived\nassumes: [C-8604]\nproof: proofs/rate.md",
                 "## Statement\nDouble after two hours.\n## Evidence\n[Total](../proofs/rate.md#total)")
        self.proof = self.root / "proofs/rate.md"
        self.proof.parent.mkdir()
        self.proof.write_text("## Total\nAdd two volumes.\n## Units\nLitres.\n", encoding="utf-8")
        self.put("C-8603", "status: reported\nsources: [S-8606]\nreconstructions: [C-8605]",
                 "## Statement\nA measured flow.\n## Evidence\nLog entry.")
        self.source = self.put("S-8606", "reading_level: extract", "## Limits\nOne sample.")
        self.related = self.put("C-8605", "status: derived", "## Statement\nA reconstruction.")

    def put(self, ident, fields, body):
        kind = R.PREFIX_KIND[ident[0]]
        file = self.root / R.KINDS[kind]["folder"] / (ident + ".md")
        file.parent.mkdir(exist_ok=True)
        file.write_text(f"---\nid: {ident}\nkind: {kind}\n{fields}\n---\n{body}\n", encoding="utf-8")
        return file

    def edit(self, file, before, after):
        text = file.read_text(encoding="utf-8")
        self.assertIn(before, text)
        file.write_text(text.replace(before, after), encoding="utf-8")

    def read(self, prior=None, *, exact=False):
        command, target = ("get", "C-8602#statement") if exact else ("context", "Q-8600")
        flags = ["--since-receipt", prior["receipt"]] if prior else ["--receipt"]
        return json.loads(query.execute(command, [target, "--json", *flags]))

    def test_premise_change_traverses_the_chain_and_new_receipt_acknowledges_it(self):
        first = self.read()
        self.assertEqual(first["review"], {})
        self.assertEqual(self.read(first)["review"], {})
        self.edit(self.premise, "Steady", "Variable")
        result = self.read(first)
        self.assertEqual(result["review"], {"C-8601": ["C-8602", "C-8604", "Q-8600"]})
        self.assertEqual(list(result["passages"]), ["C-8601#statement"])
        self.assertIn("Variable", result["passages"]["C-8601#statement"])
        self.assertIn("C-8602#statement", result["reused"])
        self.assertEqual(result["invalidated"], [])
        self.assertEqual(self.read(result)["review"], {})

    def test_omitted_premise_section_triggers_review_without_resending_text(self):
        first = self.read()
        self.assertNotIn("C-8601#what-would-end-it", first["passages"])
        self.edit(self.premise, "A pause", "A change of speed")
        result = self.read(first)
        self.assertEqual(result["review"], {"C-8601": ["C-8602", "C-8604", "Q-8600"]})
        self.assertEqual(result["passages"], {})
        self.assertCountEqual(result["reused"], first["passages"])

    def test_only_the_cited_proof_fragment_matters(self):
        first = self.read()
        self.edit(self.proof, "Litres", "Gallons")
        unchanged = self.read(first)
        self.assertEqual(unchanged["review"], {})
        self.edit(self.proof, "Add two volumes", "Multiply by two")
        result = self.read(unchanged)
        self.assertEqual(result["review"], {"proofs/rate.md#total": ["C-8602", "Q-8600"]})
        self.assertIn("C-8602#statement", result["reused"])

    def test_source_limits_propagate_but_reconstruction_links_do_not(self):
        first = self.read()
        self.edit(self.related, "A reconstruction", "An alternative reconstruction")
        unchanged = self.read(first)
        self.assertEqual(unchanged["review"], {})
        self.edit(self.source, "One sample", "Two samples")
        result = self.read(unchanged)
        self.assertEqual(result["review"], {"S-8606": ["C-8603", "Q-8600"]})
        self.assertIn("C-8603#statement", result["reused"])

    def test_heading_rename_and_new_canonical_key_are_not_silent(self):
        first = self.read()
        self.edit(self.proof, "## Total", "## Total {#stable}")
        self.edit(self.proof, "two volumes", "three volumes")
        second = self.read(first)
        expected = {"proofs/rate.md#stable": ["C-8602", "Q-8600"]}
        self.assertEqual(second["review"], expected)
        self.edit(self.proof, "## Total", "## Total with calibration")
        claim = self.root / "claims/C-8602.md"
        self.edit(claim, "rate.md#total", "rate.md#stable")
        third = self.read(second)
        self.edit(self.proof, "with calibration", "without calibration")
        self.assertEqual(self.read(third)["review"], expected)

    def test_text_acknowledgement_is_scoped_to_the_selected_evidence(self):
        text = query.execute("context", ["Q-8600", "--receipt"])
        args = ["Q-8600", "--since-receipt", text.split("receipt ")[-1].strip()]
        self.edit(self.related, "A reconstruction", "An unrelated variation")
        self.assertTrue(query.execute("context", args).startswith("unchanged | reused all "))
        self.edit(self.source, "One sample", "Two samples")
        changed = query.execute("context", args)
        self.assertNotIn("unchanged", changed)
        self.assertIn("review S-8606 -> C-8603, Q-8600", changed)

    def test_exact_get_only_compares_the_requested_text(self):
        first = self.read(exact=True)
        self.edit(self.premise, "Steady", "Variable")
        result = self.read(first, exact=True)
        self.assertFalse(result.get("review"))
        self.assertEqual(result["passages"], {})
        self.assertEqual(result["reused"], ["C-8602#statement"])

    def test_short_text_diff_retains_changed_premise_and_proof_review(self):
        first = query.execute("context", ["Q-8600", "--receipt"])
        token = first.split("receipt ")[-1].strip()
        self.edit(self.premise, "Steady", "Variable")
        updated = query.execute("context", ["Q-8600", "--since-receipt", token])
        self.assertIn("C-8601 assumed | Variable flow.", updated)
        self.assertIn("review C-8601 -> C-8602, C-8604, Q-8600", updated)
        self.assertIn("reused remaining 4", updated)
        self.assertNotIn("unchanged", updated)
        self.edit(self.proof, "Add two volumes", "Multiply by two")
        token = updated.split("receipt ")[-1].split()[0]
        review = query.execute("context", ["Q-8600", "--since-receipt", token])
        self.assertIn("review proofs/rate.md#total -> C-8602, Q-8600", review)
        self.assertIn("reused remaining 5", review)
        self.assertNotIn("unchanged", review)
