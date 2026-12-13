"""Incremental reads over a disposable project. No dependency on the example."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import delta  # noqa: E402
from graph import Graph  # noqa: E402
import records as R  # noqa: E402


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        checkout = patch.object(R, "ROOT", str(self.root))
        checkout.start()
        self.addCleanup(checkout.stop)
        self.cache = self.root / ".researchgraph" / "receipts"
        self.premise = self.root / "claims/C-0341.md"
        self.premise.parent.mkdir()
        self.original = ("---\nid: C-0341\nkind: claim\ntitle: Input\nstatus: assumed\n"
                         "type: assumption\n---\n## Statement\n\nThe rate is fixed.\n")
        self.premise.write_text(self.original, encoding="utf-8")


class Receipts(Project):
    def test_preview_is_exact_and_writes_nothing(self):
        graph = Graph()
        passages = {"C-0341@title": "Input"}
        preview = delta.compare(graph, "one", passages, save=False)
        self.assertFalse(self.cache.parent.exists())
        self.assertEqual(preview, delta.compare(graph, "one", passages))
        token = preview[0]
        changed = delta.compare(graph, "one", {}, token, save=False)
        self.assertFalse((self.cache / (changed[0] + ".json")).exists())
        self.assertEqual(changed, delta.compare(graph, "one", {}, token))

    def test_only_changed_passages_return_and_missing_addresses_expire(self):
        graph = Graph()
        self.assertFalse(self.cache.exists())
        first = {"C-0341#statement": "The rate is fixed.", "C-0341@title": "Input", "Q-0521": "Question"}
        token, changed, reused, expired = delta.compare(graph, "query", first)
        self.assertEqual((changed, reused, expired), (first, [], []))
        self.assertNotIn("The rate", (self.cache / (token + ".json")).read_text(encoding="utf-8"))
        self.assertEqual(delta.compare(graph, "query", first, token), (token, {}, list(first), []))
        self.premise.write_text(self.original.replace("fixed", "variable"), encoding="utf-8")
        second = {"C-0341#statement": "The rate is variable.", "C-0341@title": "Input", "S-0070": "Source"}
        token2, changed, reused, expired = delta.compare(Graph(), "query", second, token)
        self.assertNotEqual(token, token2)
        self.assertEqual(changed, {"C-0341#statement": "The rate is variable.", "S-0070": "Source"})
        self.assertEqual(reused, ["C-0341@title"])
        self.assertEqual(expired, ["Q-0521"])

    def test_missing_corrupt_foreign_and_out_of_scope_receipts_require_a_fresh_read(self):
        graph = Graph()
        token = delta.compare(graph, "one", {"C-0341": "Input"})[0]
        for scope, previous in [("two", token), ("one", "../other"), ("one", "0" * 20)]:
            with self.subTest(previous=previous), self.assertRaisesRegex(ValueError, "fresh read"):
                delta.compare(graph, scope, {}, previous)
        other = self.root / "other"
        shutil.copytree(self.cache, other / ".researchgraph/receipts")
        with patch.object(R, "ROOT", str(other)), self.assertRaisesRegex(ValueError, "fresh read"):
            delta.compare(Graph(), "one", {}, token)
        file = self.cache / (token + ".json")
        file.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "fresh read"):
            delta.compare(graph, "one", {}, token)
        file.unlink()
        with self.assertRaisesRegex(ValueError, "fresh read"):
            delta.compare(graph, "one", {}, token)

    def test_redirected_cache_cannot_write_outside_project(self):
        with tempfile.TemporaryDirectory() as external:
            try:
                self.cache.parent.symlink_to(external, target_is_directory=True)
            except OSError as exc:
                self.skipTest(str(exc))
            with self.assertRaises(ValueError):
                delta.compare(Graph(), "one", {})
            self.assertEqual(list(Path(external).iterdir()), [])


@unittest.skipUnless(shutil.which("git"), "requires local Git")
class Changes(Project):
    def git(self, *args):
        subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false",
                        "-c", "core.hooksPath=.no-hooks", "-c", "user.name=test",
                        "-c", "user.email=test@example.invalid", *args],
                       cwd=self.root, capture_output=True, check=True)

    def setUp(self):
        super().setUp()
        clean = patch.dict(os.environ, {k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                           clear=True)
        clean.start()
        self.addCleanup(clean.stop)
        self.proof = self.root / "proofs/rate.md"
        self.proof.parent.mkdir()
        self.proof.write_text("# Rate\n\n## Units\n\nMeasure per hour.\n\n## Total\n\nMultiply.\n",
                              encoding="utf-8")
        self.result = self.premise.with_name("C-0342.md")
        self.result.write_text("---\nid: C-0342\nkind: claim\ntitle: Total\nstatus: derived\ntype: theorem\n"
                               "assumes: [C-0341]\nproof: proofs/rate.md\n---\n## Statement\n\nA total.\n"
                               "\n## Evidence\n\n[Calculation](../proofs/rate.md#total)\n", encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def test_staged_unstaged_untracked_and_deleted_records(self):
        self.assertEqual(delta.changes(Graph()), [])
        self.assertFalse(self.cache.exists())
        edited = self.original.replace("assumed", "withdrawn")
        self.premise.write_text(edited, encoding="utf-8")
        self.git("add", "claims/C-0341.md")
        self.premise.write_text(edited.replace("fixed", "variable"), encoding="utf-8")
        lines = delta.changes(Graph())
        self.assertIn("changed C-0341@status", lines)
        self.assertIn("changed C-0341#statement", lines)
        self.assertIn("C-0342", "\n".join(lines))
        self.premise.unlink()
        self.premise.with_name("C-0760.md").write_text(self.original.replace("0341", "0760"), encoding="utf-8")
        lines = delta.changes(Graph())
        self.assertIn("deleted C-0341", lines)
        self.assertIn("added C-0760", lines)
        self.assertIn("review | C-0342 assumes C-0341", "\n".join(lines))

    def test_deleted_result_keeps_historical_links_separate(self):
        source = self.premise.with_name("C-0510.md")
        source.write_text("---\nid: C-0510\nkind: claim\nstatus: reported\ntype: observation\n"
                          "reconstructions: [C-0342]\n---\n## Statement\n\nAn account.\n",
                          encoding="utf-8")
        self.result.unlink()
        lines = "\n".join(delta.changes(Graph()))
        self.assertIn("reconstruction only | C-0510 reconstructions C-0342", lines)
        self.assertNotIn("review | C-0510", lines)

    def test_bad_metadata_is_never_reported_as_deletion(self):
        self.premise.write_text(self.original.replace("title: Input", "title: [Input]"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "C-0341.*title"):
            delta.changes(Graph())

    def test_changed_proof_section_rename_and_branch_switch(self):
        self.git("switch", "-qc", "alternate")
        token = delta.compare(Graph(), "read", {"C-0341": "alternate"})[0]
        self.proof.write_text(self.proof.read_text(encoding="utf-8").replace("Multiply", "Add"),
                              encoding="utf-8")
        edits = delta.changes(Graph())
        self.assertIn("changed proofs/rate.md#total", edits)
        self.assertIn("review C-0342 | proof proofs/rate.md#total", edits)
        self.assertNotIn("#units", "\n".join(edits))
        self.proof.rename(self.proof.with_name("new.md"))
        self.result.write_text(self.result.read_text(encoding="utf-8").replace("rate.md", "new.md"),
                               encoding="utf-8")
        lines = delta.changes(Graph())
        self.assertIn("deleted proofs/rate.md", lines)
        self.assertIn("added proofs/new.md", lines)
        self.assertIn("changed C-0342@proof", lines)
        self.git("add", ".")
        self.git("commit", "-qm", "rename")
        self.assertEqual(delta.changes(Graph(), "HEAD~1"), lines)
        self.assertEqual(delta.changes(Graph()), [])
        self.git("switch", "-q", "main")
        with self.assertRaisesRegex(ValueError, "fresh read"):
            delta.compare(Graph(), "read", {"C-0341": "main"}, token)
        self.assertEqual(delta.changes(Graph()), [])
        self.assertIn("deleted proofs/new.md", delta.changes(Graph(), "alternate"))

    @patch.dict(os.environ, GITHUB_REF_NAME="main", GITHUB_HEAD_REF="topic")
    def test_detached_revisions_do_not_share_receipts(self):
        self.git("commit", "--allow-empty", "-qm", "same files")
        self.git("switch", "--detach", "HEAD")
        token = delta.compare(Graph(), "read", {"C-0341": "text"})[0]
        self.git("switch", "--detach", "HEAD~1")
        with self.assertRaisesRegex(ValueError, "fresh read"):
            delta.compare(Graph(), "read", {"C-0341": "text"}, token)

    def test_invalid_ref_or_path_cannot_be_a_revision(self):
        graph = Graph()
        for value in ("--help", "../main", "HEAD:claims/C-0341.md", "HEAD..main", "nonexistent"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                delta.changes(graph, value)
