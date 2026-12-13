"""Rebuild full reverse paths from the compact CLI without a second graph read."""

import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from graph import Graph
import protocol
import query
import records as R


class ImpactPaths(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for change in (patch.object(R, "ROOT", tmp.name), patch.object(R, "branch", return_value="")):
            change.start()
            self.addCleanup(change.stop)

    def put(self, ident, fields, body=""):
        kind = R.PREFIX_KIND[ident[0]]
        file = R.path(R.KINDS[kind]["folder"], ident + ".md")
        R.write_text(file, f"---\nid: {ident}\nkind: {kind}\n{fields}\n---\n{body}\n")

    def chain(self):
        self.put("C-1001", "status: assumed")
        for n in range(1002, 1013):
            self.put(f"C-{n}", f"status: checked\nassumes: [C-{n - 1}]")
        return ["C-1001", "--depth", "11"]

    def expand(self, root, text):
        paths = {root: root}
        lines = []
        for line in text.splitlines():
            label, edge, status = line.split(" | ")
            source, relation, parent = edge.split()
            self.assertNotIn(source, paths)
            self.assertIn(parent, paths)
            paths[source] = f"{source} {relation} {paths[parent]}"
            lines.append(f"{label} | {paths[source]} | {status}")
        return lines

    def test_diamond_tie_cycle_and_terminal_links(self):
        self.put("C-5001", "status: assumed\nassumes: [C-5004]")
        self.put("C-5002", "status: checked\nassumes: [C-5001]")
        self.put("C-5003", "status: refuted\nassumes: [C-5001]")
        self.put("C-5004", "status: computed\nassumes: [C-5003, C-5002]")
        self.put("Q-6001", "status: answered\nanswered_by: [C-5004]")
        self.put("C-5005", "status: reported\nreconstructions: [C-5004]")
        self.put("C-5006", "status: open\nassumes: [C-5005]")
        self.put("C-5007", "status: withdrawn", "## Statement\nSee C-5004.")
        self.put("C-5008", "status: open\nassumes: [C-5007]")
        expected = [
            "review | C-5002 assumes C-5001 | checked",
            "review | C-5003 assumes C-5001 | refuted",
            "review | C-5004 assumes C-5002 | computed",
            "review | Q-6001 answered_by C-5004 | answered",
            "no dependency, historical reconstruction only | C-5005 reconstructions C-5004 | reported",
            "mention only | C-5007 mentions C-5004 | withdrawn",
        ]
        self.assertEqual(query.execute("impact", ["C-5001"]).splitlines(), expected[:3])
        text = query.execute("impact", ["C-5001", "--depth", "10"])
        self.assertEqual(text.splitlines(), expected)
        self.assertEqual(self.expand("C-5001", text), Graph().impact("C-5001", 10))

    def test_compact_chain_fits_where_expanded_paths_do_not(self):
        args = self.chain()
        text = query.execute("impact", args)
        expanded = query.execute("impact", [*args, "--paths"])
        self.assertEqual(len(text.splitlines()), 11)
        self.assertEqual(self.expand(args[0], text), expanded.splitlines())
        self.assertEqual(expanded.splitlines(), Graph().impact(args[0], 11))
        self.assertEqual(protocol.call("impact", {"id": args[0], "depth": 11}), text)
        bounded = [*args, "--max-bytes", str(len(text.encode()))]
        self.assertEqual(query.execute("impact", bounded), text)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            query.execute("impact", [*bounded, "--paths"])

    def test_json_and_receipts_retain_full_paths(self):
        args = self.chain()
        full = Graph().impact(args[0], 11)
        result = json.loads(query.execute("impact", [*args, "--json"]))
        self.assertEqual(list(result["passages"]), [f"C-{n}" for n in range(1002, 1013)])
        self.assertEqual(list(result["passages"].values()), full)
        first = query.execute("impact", [*args, "--receipt"])
        self.assertEqual(first.splitlines()[:len(full)], full)
        token = re.search(r"^receipt ([0-9a-f]{20})$", first, re.M)[1]
        self.put("C-1012", "status: withdrawn\nassumes: [C-1011]")
        updated = query.execute("impact", [*args, "--since-receipt", token])
        self.assertIn(full[-1].replace("checked", "withdrawn"), updated.splitlines())
        self.assertNotIn(full[0], updated.splitlines())
