"""Deep premise traversal and the distinction between support and mentions."""

import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from graph import Graph
import query
import records as R


class Depth(unittest.TestCase):
    def test_long_chain_is_leaf_first_and_still_enforces_the_response_limit(self):
        ids = [f"C-{n:04d}" for n in range(1, 1101)]
        graph = SimpleNamespace(records={}, sections={}, edges={}, mentions={}, errors=[],
                                revision="fixture", proof=lambda ident: "")
        for i, ident in enumerate(ids):
            assumptions = ids[i + 1:i + 2]
            fields = {"status": "assumed", "assumes": assumptions}
            graph.records[ident] = {"id": ident, "kind": "claim", "fields": fields}
            graph.sections[ident] = {"statement": f"Premise {i}."}
            graph.edges[ident] = {"assumes": assumptions, "sources": []}
            graph.mentions[ident] = []
        result = json.loads(query.execute("context", [ids[0], "--json"], graph=graph))
        self.assertEqual(list(result["passages"]), [ident + "#statement" for ident in reversed(ids)])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            query.execute("context", [ids[0], "--max-bytes", "300"], graph=graph)


class Premises(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        override = patch.object(R, "ROOT", tmp.name)
        override.start()
        self.addCleanup(override.stop)

    def claim(self, ident, assumes=(), statement="Example."):
        text = (f"---\nid: {ident}\nkind: claim\nstatus: open\nassumes: [{', '.join(assumes)}]\n"
                f"---\n## Statement\n{statement}\n")
        R.write_text(R.path("claims", ident + ".md"), text)

    def test_shared_premise_appears_once_in_declared_branch_order(self):
        self.claim("C-1010", ["C-1030", "C-1020"])
        self.claim("C-1020", ["C-1040"])
        self.claim("C-1030", ["C-1040"])
        self.claim("C-1040")
        result = json.loads(query.execute("context", ["C-1010", "--json"]))
        self.assertEqual(list(result["passages"]), [
            "C-1040#statement", "C-1030#statement", "C-1020#statement", "C-1010#statement"])
        for key in ("C-1030#statement", "C-1020#statement"):
            self.assertIn("assumes C-1040", result["passages"][key])

    def test_circular_assumptions_name_both_records_and_refuse_context(self):
        self.claim("C-1010", ["C-1020"])
        self.claim("C-1020", ["C-1010"])
        self.assertEqual(Graph().errors, [])
        with self.assertRaises(ValueError) as caught:
            query.execute("context", ["C-1010"])
        message = str(caught.exception)
        self.assertIn("cycle", message.lower())
        self.assertIn("C-1010", message)
        self.assertIn("C-1020", message)
        trace = query.execute("trace", ["C-1010"])
        self.assertIn("cycle", trace.lower())

    def test_mutual_mentions_are_not_circular_support(self):
        self.claim("C-1010", statement="See C-1020.")
        self.claim("C-1020", statement="See C-1010.")
        graph = Graph()
        self.assertEqual(graph.errors, [])
        self.assertEqual(graph.mentions["C-1010"], ["C-1020"])
        self.assertEqual(graph.mentions["C-1020"], ["C-1010"])
        result = json.loads(query.execute("context", ["C-1010", "--json"]))
        self.assertEqual(list(result["passages"]), ["C-1010#statement"])
