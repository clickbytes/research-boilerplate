"""Address resolution and reverse traversal on disposable Markdown collections."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import graph
import records as R


class GraphTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "project"
        self.root.mkdir()
        override = patch.object(R, "ROOT", str(self.root))
        override.start()
        self.addCleanup(override.stop)

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def record(self, ident, fields="", body=""):
        kind = R.PREFIX_KIND[ident[0]]
        rel = "%s/%s.md" % (R.KINDS[kind]["folder"], ident)
        text = "---\nid: %s\nkind: %s\n%s\n---\n%s\n" % (ident, kind, fields, body)
        return self.write(rel, text)

    def test_exact_record_field_section_and_reading_level(self):
        self.record("S-3021", "reading_level: extract", "## Limits\nOnly one page.")
        file = self.record("C-1010", "status: reported\nsources: [S-3021]",
                           "## Argument\nOne line.\n\n  Indented text.\n## Evidence\n<!-- note -->")
        index = graph.Graph()
        self.assertEqual(index.errors, [])
        self.assertEqual(index.get("C-1010"), file.read_text(encoding="utf-8").removesuffix("\n"))
        self.assertEqual(index.get("C-1010@status"), "C-1010@status | reported")
        self.assertEqual(index.get("C-1010@sources"), "C-1010@sources | [S-3021]")
        self.assertEqual(index.get("C-1010#argument"),
                         "C-1010#argument | reported | S-3021\nOne line.\n\n  Indented text.")
        self.assertTrue(index.get("C-1010#evidence").endswith("\n(empty)"))
        self.assertIn("extract", index.get("S-3021#limits"))
        for address in ("C-1010#", "C-1010@absent", "C-1010#absent", "S-3021@status",
                        "T-9999", "C-1010#argument@status", "claims/C-1010.md"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                index.get(address)

    def test_registry_preserves_old_slugs_and_explicit_aliases(self):
        self.record("I-3011", body="## Prediction, written before the result\nFirst.")
        self.record("C-1010", body="## Statement {#short}\nLine.\n## Renamed heading {#prior}\nLast.")
        index = graph.Graph()
        self.assertEqual(index.errors, [])
        self.assertEqual(index.sections["C-1010"], {"statement": "Line.", "prior": "Last."})
        for key in ("statement", "short"):
            self.assertTrue(index.get("C-1010#" + key).endswith("\nLine."))
        self.assertEqual(R.section(index.records["C-1010"]["body"], "Statement"), "Line.")
        for key in ("prior", "renamed-heading"):
            self.assertTrue(index.get("C-1010#" + key).endswith("\nLast."))
        for key in ("prediction", "prediction-written-before-the-result"):
            self.assertTrue(index.get("I-3011#" + key).endswith("\nFirst."))
        self.assertTrue(set(graph.SECTION_KEYS).issuperset(
            name for spec in R.KINDS.values() for name in spec["sections"]))

    def test_fenced_examples_are_verbatim_and_not_addressable(self):
        for fence in ("````", "~~~"):
            with self.subTest(fence=fence):
                example = fence + "md\n## Example\n```\n## Statement\n" + fence
                self.record("C-1010", body="## Statement\n" + example + "\n## Evidence\nEnd.")
                index = graph.Graph()
                self.assertEqual(index.sections["C-1010"], {"statement": example, "evidence": "End."})
                self.assertEqual(R.section(index.records["C-1010"]["body"], "Statement"), example)
                with self.assertRaises(ValueError):
                    index.get("C-1010#example")

    def test_duplicate_fields_and_alias_collisions_are_rejected(self):
        self.record("C-1010", "status: assumed\nstatus: derived")
        self.record("C-1020", body="## Part A!\nOne\n## Part-A\nTwo")
        self.record("C-1030", body="## Part {#fixed}\nOne\n## Other {#fixed}\nTwo")
        index = graph.Graph()
        self.assertEqual(len(index.errors), 3)
        for address in ("C-1010@status", "C-1020#part-a", "C-1030#fixed"):
            with self.subTest(address=address), self.assertRaisesRegex(ValueError, "ambiguous"):
                index.get(address)

    def test_shared_proof_is_loaded_once_and_changes_the_revision(self):
        file = self.write("proofs/argument.md", "## Opening {#first}\nOne.\n## Next\nTwo.")
        self.record("C-1010", "proof: proofs/argument.md",
                    "## Evidence\n[Link](../proofs/argument.md#opening)")
        self.record("C-1020", "proof: proofs/argument.md")
        self.write("proofs/other.md", "## Extra\nUnreferenced.")
        self.write("build/BRIEF.md", "Generated.")
        self.write("benchmarks/answers.md", "Excluded.")
        with patch.object(R, "read_text", wraps=R.read_text) as read:
            index = graph.Graph()
            self.assertEqual(index.errors, [])
            self.assertEqual(index.proof("C-1010"), "proofs/argument.md#first")
            self.assertEqual(index.proof("C-1020"), "proofs/argument.md")
            self.assertEqual(index.get(index.proof("C-1010")), "proofs/argument.md#first\nOne.")
            self.assertEqual(read.call_count, 3)
        self.write("benchmarks/answers.md", "Changed.")
        self.assertEqual(graph.Graph().revision, index.revision)
        file.write_text("## Opening {#first}\nEdited.", encoding="utf-8")
        self.assertNotEqual(graph.Graph().revision, index.revision)
        self.assertIn("One.", index.get("proofs/argument.md#opening"))
        for address in ("proofs/other.md#extra", "proofs/argument.md", "build/BRIEF.md",
                        "proofs/../proofs/argument.md#first", "../proofs/argument.md#first"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                index.get(address)

    def test_broken_ambiguous_and_unsafe_proofs(self):
        self.write("proofs/p.md", "## Left\nA.\n## Right\nB.")
        self.write("proofs/dup.md", "## Left\nA.\n## Left\nB.")
        for path, links in [
                ("proofs/p.md", "[Link](../proofs/p.md#missing)"),
                ("proofs/p.md", "[Link](../proofs/q.md#left)"),
                ("proofs/p.md", "[A](../proofs/p.md#left) [B](../proofs/p.md#right)"),
                ("proofs/missing.md", ""), ("proofs/dup.md", ""), ("proofs/../build/p.md", ""),
                ("benchmarks/p.md", ""), ("tests/p.md", ""), ("docs/p.md", "")]:
            with self.subTest(path=path, links=links):
                self.record("C-1010", "proof: " + path, "## Evidence\n" + links)
                index = graph.Graph()
                self.assertTrue(index.errors)
                with self.assertRaises(ValueError):
                    index.proof("C-1010")

    def test_symlinks_cannot_read_other_files(self):
        source = self.write("build/p.md", "## Entry\nPrivate.")
        self.record("C-1010", "proof: proofs/p.md")
        (self.root / "proofs").mkdir()
        try:
            (self.root / "proofs/p.md").symlink_to(source)
            (self.root / "claims/C-1020.md").symlink_to(source)
        except OSError as exc:
            self.skipTest("symlinks unavailable: %s" % exc)
        with patch.object(R, "read_text", wraps=R.read_text) as read:
            index = graph.Graph()
            self.assertEqual(read.call_count, 1)
        self.assertEqual(len(index.errors), 2)
        for address in ("proofs/p.md#entry", "C-1020"):
            with self.assertRaises(ValueError):
                index.get(address)

    def test_reverse_paths_are_shortest_and_stop_at_mentions_and_reconstructions(self):
        self.record("C-1010", "status: assumed\nassumes: [C-1020]")
        self.record("C-1020", "assumes: [C-1010]")
        self.record("C-1030", "assumes: [C-1010, C-1020]")
        self.record("Q-2010", "answered_by: [C-1020, C-1030]", "## The question\nSee C-1010.")
        self.record("C-1040", "status: reported\nreconstructions: [C-1020]")
        self.record("D-3010", body="## Decision\nLook at C-1010 and C-1010.")
        self.record("C-1050", "assumes: [C-1040]")
        self.record("D-3020", body="## Context\nSee D-3010.")
        index = graph.Graph()
        self.assertEqual(index.errors, [])
        self.assertEqual(index.mentions["D-3010"], ["C-1010"])
        self.assertEqual(index.edges["D-3010"]["supersedes"], [])
        self.assertEqual(index.impact("C-1010", 0), [])
        self.assertEqual(sum("review" in line for line in index.impact("C-1010", 1)), 2)
        lines = index.impact("C-1010", 100)
        self.assertEqual(len(lines), 5)
        self.assertTrue(any("C-1030 assumes C-1010" in line for line in lines))
        self.assertTrue(any("Q-2010 answered_by C-1020 assumes C-1010" in line for line in lines))
        self.assertTrue(any("reconstruction only" in line and "C-1040" in line for line in lines))
        self.assertTrue(any("mention only" in line and "D-3010" in line for line in lines))
        self.assertEqual(index.get("C-1040@status"), "C-1040@status | reported")
        with self.assertRaises(ValueError):
            index.impact("C-1010", -1)

    def test_broken_typed_edges_mirrors_and_selectors(self):
        self.record("Q-2010", "blocks: [Q-2020]")
        self.record("Q-2020", body="## The question\nSee Q-2010#absent.")
        self.record("C-1010", "assumes: [C-1020]\nsources: [Q-2010]")
        index = graph.Graph()
        messages = "\n".join(index.errors)
        for label in ("Q-2010@blocks", "Q-2010#absent", "C-1010@assumes", "C-1010@sources"):
            self.assertIn(label, messages)
        self.assertEqual(index.inverse["C-1020"], [("assumes", "C-1010")])
        with self.assertRaises(ValueError):
            index.impact("C-1020")
        self.assertIn("C-1010 assumes C-1020", index.impact("C-1020", deleted=True)[0])

    def test_paired_fields_do_not_create_spurious_reverse_dependencies(self):
        self.record("Q-2010", "blocks: [Q-2020]")
        self.record("Q-2020", "blocked_by: [Q-2010]")
        self.record("D-3010", "superseded_by: D-3020")
        self.record("D-3020", "supersedes: [D-3010]")
        index = graph.Graph()
        self.assertEqual(index.errors, [])
        self.assertIn("Q-2020 blocked_by Q-2010", index.impact("Q-2010")[0])
        self.assertIn("D-3020 supersedes D-3010", index.impact("D-3010")[0])
        self.assertEqual(index.impact("D-3020"), [])
        self.assertEqual(index.impact("Q-2020"), [])
