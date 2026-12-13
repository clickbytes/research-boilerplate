"""Deterministic synthetic tests for exploration output."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import explore
import graph
import records as R


def claim(ident, title, *, assumes="", extra="", evidence=""):
    return ("---\n" f"id: {ident}\nkind: claim\ntitle: {title}\ntype: conjecture\n"
            "status: open\nnovelty: unknown\nstatement_check: not compared\nintroduced: 0.1.0\n"
            "sources: []\nassumes: " + ("[" + assumes + "]" if assumes else "[]") +
            "\nevidence: []\n---\n## Statement\nSynthetic statement.\n## Evidence\n" + evidence +
            "\n## Alternative explanation\nSynthetic limit.\n## What would end it\nA discriminating result.\n" + extra)


class ExploreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for folder in ("claims", "questions", "decisions", "tasks", "sources", "iterations"):
            (self.root / folder).mkdir()
        (self.root / "claims/C-0001.md").write_text(claim("C-0001", "Shared base"), encoding="utf-8")
        (self.root / "claims/C-0002.md").write_text(claim("C-0002", "User one", assumes="C-0001", extra="## Against the source\n[contrary evidence](C-0003)"), encoding="utf-8")
        (self.root / "claims/C-0003.md").write_text(claim("C-0003", "User two", assumes="C-0001"), encoding="utf-8")
        self.root_ref = patch.object(R, "ROOT", str(self.root)); self.root_ref.start()
        self.addCleanup(self.root_ref.stop); self.addCleanup(self.tmp.cleanup)

    def test_graph_schema_shared_assumptions_and_exports(self):
        data = explore.graph_data(graph.Graph())
        self.assertEqual(data["schema"], explore.SCHEMA)
        self.assertEqual(data["shared_assumptions"], [{"assumption": "C-0001", "used_by": ["C-0002", "C-0003"]}])
        for fmt in ("json", "graphml", "jsonld", "mermaid"):
            output = explore.export(data, fmt)
            self.assertTrue(output)
            self.assertIn("C-0001", output)

    def test_contradictions_are_explicit_candidates_and_gaps_are_labeled(self):
        index = graph.Graph()
        candidates = explore.contradiction_candidates(index)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["candidate"], "C-0003")
        self.assertIn("no truth status inferred", candidates[0]["interpretation"])
        rows = explore.gaps(index)
        self.assertTrue(any(x["id"] == "C-0002" and x["gap"] == "status open" for x in rows))
        self.assertTrue(any("not compared" in x["gap"] for x in rows))

    def test_impact_stays_structured(self):
        result = explore.impact(graph.Graph(), "C-0001", recursive=True)
        self.assertTrue(result["recursive"])
        self.assertEqual(result["root"], "C-0001")
        self.assertEqual(len(result["items"]), 2)

    def test_revision_delta_compares_support_even_with_unchanged_statement(self):
        def fake_git(*args):
            if args[0] == "rev-parse":
                return args[-1].split("^")[0]
            if args[0] == "diff":
                return "M\tclaims/C-0002.md"
            if args[0] == "ls-tree":
                return "claims/C-0002.md"
            self.assertEqual(args[0], "show")
            return claim("C-0002", "Same", assumes="C-0001" if args[1].startswith("old:") else "C-0003")

        with patch.object(explore, "_git", side_effect=fake_git):
            result = explore.diff_revisions("old", "new")
            self.assertEqual(result["dependencies"]["added"][0]["target"], "C-0003")
            self.assertEqual(result["dependencies"]["removed"][0]["target"], "C-0001")
            with self.assertRaises(ValueError):
                explore.diff_revisions("--output=anything", "HEAD")


if __name__ == "__main__":
    unittest.main()
