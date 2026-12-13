"""A trace locates evidence without quoting it or upgrading a mention to support."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import protocol
import query
import records as R


class Trace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        change = patch.object(R, "ROOT", str(self.root))
        change.start()
        self.addCleanup(change.stop)
        self.put("Q-7101", "status: answered\nanswered_by: [C-3111, C-3112]", "## The question\nHow many?")
        self.put("Q-7102", "status: open\nanswered_by: []", "## Where it stands\nCompare C-3111.")
        self.put("C-3111", "status: derived\nassumes: [C-3110]\nproof: proofs/série.md\n"
                 "evidence: [tests/test_series.py::test_total]",
                 "## Statement\n" + "Lengthy argument. " * 100 + "\n## Evidence\n"
                 "[Derivation](../proofs/série.md#total)")
        self.put("C-3112", "status: refuted\nassumes: [C-3110]", "## Statement\nAnother outcome.")
        self.put("C-3110", "status: reported\nsources: [S-6100]\nstatement_check: found in part\n"
                 "reconstructions: [C-3113]", "## Statement\nMeasured samples.")
        self.put("C-3113", "status: checked", "## Statement\nA reconstruction.")
        self.put("S-6100", "reading_level: extract", "## Limits\nOnly one page was read.")
        (self.root / "proofs").mkdir()
        (self.root / "proofs/série.md").write_text("## Total\nSum these terms.", encoding="utf-8")

    def put(self, ident, fields, body):
        kind = R.PREFIX_KIND[ident[0]]
        file = self.root / R.KINDS[kind]["folder"] / (ident + ".md")
        file.parent.mkdir(exist_ok=True)
        file.write_text(f"---\nid: {ident}\nkind: {kind}\n{fields}\n---\n{body}\n", encoding="utf-8")

    def trace(self, *args):
        return json.loads(query.execute("trace", [*args, "--json"]))

    def test_breadth_first_support_and_shared_premise(self):
        result = self.trace("Q-7101", "--depth", "3")
        rows = result["passages"]
        self.assertEqual(list(rows), ["Q-7101", "C-3111", "C-3112", "C-3110", "S-6100"])
        for ident, line in rows.items():
            self.assertTrue(line.startswith(ident))
            self.assertEqual(len(line.splitlines()), 1)
        for term in ("answered", "answered_by", "C-3111", "C-3112"):
            self.assertIn(term, rows["Q-7101"])
        for ident in ("C-3111", "C-3112"):
            self.assertIn("assumes", rows[ident])
            self.assertIn("C-3110", rows[ident])
        for term in ("derived", "proofs/série.md#total", "tests/test_series.py::test_total"):
            self.assertIn(term, rows["C-3111"])
        self.assertIn("refuted", rows["C-3112"])
        for term in ("reported", "found in part", "S-6100"):
            self.assertIn(term, rows["C-3110"])
        self.assertIn("extract", rows["S-6100"])
        for prose in ("Lengthy argument", "Sum these terms", "Only one page"):
            self.assertNotIn(prose, str(rows))
        self.assertFalse(result["omitted"])
        self.assertIsNone(result["continuation"])

    def test_depth_counts_only_unexpanded_support(self):
        limited = self.trace("Q-7101")
        self.assertEqual(limited, self.trace("Q-7101", "--depth", "2"))
        self.assertEqual(list(limited["passages"]), ["Q-7101", "C-3111", "C-3112", "C-3110"])
        self.assertEqual(sum(limited["omitted"].values()), 1)
        self.assertEqual(limited["continuation"], "--depth 3")
        self.assertIn("--depth 3", query.execute("trace", ["Q-7101"]))

    def test_non_supporting_links_stop_traversal(self):
        for ident, label, target in (("Q-7102", "mention only", "C-3111"),
                                     ("C-3110", "reconstruction only", "C-3113")):
            result = self.trace(ident, "--depth", "1")
            self.assertIn(label, result["passages"][ident])
            self.assertIn(target, result["passages"][ident])
            self.assertNotIn(target, result["passages"])
            self.assertFalse(result["omitted"])
            self.assertIsNone(result["continuation"])
        self.assertIn("no recorded answer", query.execute("trace", ["Q-7102"]))

    def test_byte_limit_and_protocol_parity(self):
        args = ["Q-7101", "--depth", "3"]
        full = query.execute("trace", args)
        self.assertEqual(protocol.call("trace", {"id": "Q-7101", "depth": 3}), full)
        size = len(full.encode())
        self.assertGreater(size, len(full))
        self.assertEqual(query.execute("trace", [*args, "--max-bytes", str(size)]), full)
        with self.assertRaises(ValueError):
            query.execute("trace", [*args, "--max-bytes", str(size - 1)])
        with self.assertRaises(ValueError):
            protocol.call("trace", {"id": "Q-7101", "depth": 0})

    def test_bad_comparison_is_reported_without_hiding_source_limits_or_stopping_mcp(self):
        self.put("C-3110", "status: reported\nsources: [S-6100]\nstatement_check: [found]", "## Statement\nBad.")
        self.put("S-6100", "reading_level: extract\nstatus: archived", "## Limits\nAn extract.")

        def call(ident):
            message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": "trace", "arguments": {"id": ident}}}
            return protocol.dispatch(message)["result"]

        self.assertTrue(call("C-3110")["isError"])
        self.put("C-3110", "status: reported\nsources: [S-6100]\nstatement_check: found", "## Statement\nFixed.")
        self.assertIn("S-6100 extract", call("S-6100")["content"][0]["text"])
