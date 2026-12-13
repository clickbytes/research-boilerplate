"""Discover addresses and check research links on a disposable collection."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check
import graph
import query
import records as R


class Addresses(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        change = patch.object(R, "ROOT", str(self.root))
        change.start()
        self.addCleanup(change.stop)
        self.claim = self.write("claims/C-7142.md", """---
id: C-7142
kind: claim
title: Balancing the entries
status: derived
novelty: reformulation
proof: proofs/x.md
---
## Statement
Equal totals.
## Evidence
[Calculation](../proofs/x.md#sum)
## Working notes {#stable}
""" + "Lengthy notes. " * 100)
        self.proof = self.write("proofs/x.md", "## Sum\nAdd the entries.\n## Units\nCount each item.")

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def append(self, path, text):
        with path.open("a", encoding="utf-8") as file:
            file.write("\n" + text + "\n")

    def test_outline_discloses_addresses_only(self):
        args = ["C-7142", "proofs/x.md"]
        default = query.execute("outline", args)
        self.assertNotIn("@", default)
        text = query.execute("outline", [*args, "--fields"])
        for key in ("#statement", "#evidence", "#sum", "#units", "@status", "proofs/x.md#sum"):
            self.assertIn(key, text)
        self.assertEqual(text.count("#stable"), 1)
        for value in ("#working-notes", "Balancing the entries", "reformulation", "Equal totals.",
                      "Lengthy notes.", "Add the entries.", "Count each item."):
            self.assertNotIn(value, text)
        result = json.loads(query.execute("outline", ["proofs/x.md", "C-7142", "--json"]))
        self.assertEqual(list(result["passages"]), ["proofs/x.md", "C-7142"])
        self.assertIn("proofs/x.md#sum", result["passages"]["C-7142"])
        self.assertIn("#units", result["passages"]["proofs/x.md"])

    def test_outline_rejects_noncanonical_targets(self):
        self.write("build/BRIEF.md", "## Report\nGenerated.")
        self.write("proofs/unused.md", "## Unused\nUnreferenced.")
        for target in ("build/BRIEF.md", "proofs/unused.md", "proofs/../proofs/x.md",
                       "C-7142#statement", "proofs/x.md#sum"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                query.execute("outline", [target])

    def test_bad_record_links_outside_evidence(self):
        self.append(self.claim, "[local](#missing) [record](../questions/C-7142.md#statement) "
                    "[proof](../proofs/x.md#wrong-total)")
        errors = "\n".join(graph.Graph().errors)
        for target in ("#missing", "questions/C-7142.md", "#wrong-total"):
            self.assertIn(target, errors)

    def test_cited_proof_checks_section_and_field_targets(self):
        self.append(self.proof, "[record](../claims/C-7142.md#mistake) and C-7142@bad")
        errors = "\n".join(graph.Graph().errors)
        self.assertIn("#mistake", errors)
        self.assertIn("@bad", errors)

    def test_build_checks_prose_and_ignores_fences_comments_and_external_targets(self):
        self.write("manuscript/draft.md", "See C-7142@oops and proofs/x.md#mistake.")
        self.write("HYPOTHESIS.md", "See [claim](claims/C-7142.md#typo).\n"
                   "<!-- C-1111#draft -->\n~~~\nC-2222@old\n~~~\n"
                   "[source](https://example.org/C-3333#reference)\n")
        state = check.State()
        check.check_ids(state)
        self.assertEqual(state.errors, [])
        check.check_anchors(state)
        messages = "\n".join(state.errors)
        for value in ("manuscript/draft.md", "@oops", "proofs/x.md#mistake", "HYPOTHESIS.md", "#typo"):
            self.assertIn(value, messages)

    def test_proof_file_can_look_like_a_record_identifier(self):
        self.proof.rename(self.proof.with_name("C-1111.md"))
        text = self.claim.read_text(encoding="utf-8").replace("x.md", "C-1111.md")
        self.claim.write_text(text.replace("(../proofs/C-1111.md#sum)", "( ../proofs/C-1111.md#sum )"),
                              encoding="utf-8")
        state = check.State()
        check.check_ids(state)
        check.check_anchors(state)
        self.assertEqual(state.errors, [])
        self.assertIn("proofs/C-1111.md#sum", query.execute("outline", ["C-7142"]))
        self.assertIn("Add the entries.", query.execute("get", ["proofs/C-1111.md#sum"]))

    def test_only_readable_selectors_are_accepted(self):
        self.append(self.claim, "[link]( #missing ) C-7142#statement@bad C-7142#.")
        errors = "\n".join(graph.Graph().errors)
        for value in ("#missing", "#statement@bad", "target C-7142#\n"):
            self.assertIn(value, errors)
        self.assertFalse(graph.is_proof_path("proofs/two words.md"))
        for address in ("C-7142", "proofs/x.md"):
            listing = query.execute("outline", [address, "--fields"])
            for key in listing.split():
                if key.startswith(("#", "@")):
                    self.assertIn(address + key, query.execute("get", [address + key]))

    def test_aliases_local_anchors_and_non_research_links(self):
        self.append(self.claim, "[notes](#stable) [alias](#working-notes)")
        self.append(self.proof, "[details](../claims/C-7142.md#working-notes) [units](#units)")
        for path in (self.claim, self.proof):
            self.append(path, "~~~md\n[example](#missing) C-7142@bad\n~~~\n"
                        "<!-- [draft](#missing) C-7142@bad -->\n"
                        "[external](https://example.org/claims/C-9999.md#absent)")
        self.assertEqual(graph.Graph().errors, [])
