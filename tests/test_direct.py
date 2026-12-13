"""Direct record lookups must agree with the full graph without scanning it."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from graph import Graph
import query
import records as R


class Direct(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for change in (patch.object(R, "ROOT", str(self.root)), patch.object(R, "branch", return_value="")):
            change.start()
            self.addCleanup(change.stop)
        self.put("C-5011", "status: assumed", "## Statement\nEqual weights.")
        self.claim = self.put("C-5012", "status: derived\nassumes: [C-5011]\nproof: proofs/mean.md",
                              "## Statement {#short}\nMoyenne égale ☀.\n## Evidence\n"
                              "[Proof](../proofs/mean.md#mean)")
        self.proof = self.root / "proofs/mean.md"
        self.proof.parent.mkdir()
        self.proof.write_text("## Mean\nDivide the sum.", encoding="utf-8")
        self.put("S-6011", "reading_level: extract", "## Limits\nOne sample.")
        self.put("C-5013", "status: reported\nsources: [S-6011]", "## Statement\nAn observation.")
        self.put("T-7011", "status: open", "## The item\nCheck entries.")

    def put(self, ident, fields, body):
        kind = R.PREFIX_KIND[ident[0]]
        file = self.root / R.KINDS[kind]["folder"] / (ident + ".md")
        file.parent.mkdir(exist_ok=True)
        file.write_text(f"---\nid: {ident}\nkind: {kind}\n{fields}\n---\n{body}\n", encoding="utf-8")
        return file

    def test_exact_parity_and_each_distinct_file_read_once(self):
        claim = "claims/C-5012.md"
        for command, args, expected in (
                ("get", ["C-5012#short", "S-6011", "C-5012@status"], [claim, "sources/S-6011.md"]),
                ("get", ["C-5013#statement"], ["claims/C-5013.md"]),
                ("context", ["C-5012#statement"], [claim]),
                ("context", ["C-5012@assumes"], [claim]),
                ("outline", ["C-5012", "--fields"], [claim, "proofs/mean.md"])):
            with self.subTest(command=command, args=args):
                oracle = query.execute(command, args, graph=Graph())
                with patch.object(R, "read_text", wraps=R.read_text) as read:
                    self.assertEqual(query.execute(command, args), oracle)
                files = [Path(c.args[0]).relative_to(self.root).as_posix() for c in read.call_args_list]
                self.assertCountEqual(files, expected)

    def test_body_byte_boundary_and_fresh_reads(self):
        args = ["C-5012#short", "--body"]
        body = "Moyenne égale ☀.\n"
        size = len(body.encode())
        self.assertEqual(query.execute("get", [*args, "--max-bytes", str(size)]), body)
        with self.assertRaises(ValueError):
            query.execute("get", [*args, "--max-bytes", str(size - 1)])
        self.claim.write_text(self.claim.read_text(encoding="utf-8").replace(body, "Updated.\n"), encoding="utf-8")
        self.assertEqual(query.execute("get", args), "Updated.\n")

    def test_revision_and_receipt_cover_unrelated_edits(self):
        args = ["C-5012#short"]
        receipt = query.execute("get", [*args, "--receipt"])
        revision = Graph().revision
        self.put("T-7011", "status: open", "## The item\nRepeat checks.")
        full = Graph()
        self.assertNotEqual(full.revision, revision)
        self.assertEqual(json.loads(query.execute("get", [*args, "--json"]))["revision"], full.revision)
        updated = query.execute("get", [*args, "--receipt"])
        self.assertEqual(updated, query.execute("get", [*args, "--receipt"], graph=full))
        self.assertNotEqual(receipt, updated)
        self.assertIn("Equal weights.", query.execute("context", ["C-5012"]))

    def test_only_indexed_proofs_and_unambiguous_records(self):
        self.proof.with_name("unused.md").write_text("## Mean\nUnrelated.", encoding="utf-8")
        for address in ("proofs/unused.md#mean", "proofs/../proofs/mean.md#mean", "../claims/C-5012.md"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                query.execute("get", [address])
        self.proof.unlink()
        with self.assertRaises(ValueError):
            query.execute("outline", ["C-5012"])
        self.put("C-5012", "status: open", "## Statement\nOne.\n## Statement\nTwo.")
        with self.assertRaises(ValueError):
            query.execute("get", ["C-5012#statement"])

    def test_unsafe_record_symlink_is_rejected_before_reading(self):
        target = self.claim.rename(self.root / "other.md")
        try:
            self.claim.symlink_to(target)
        except OSError as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        with patch.object(R, "read_text", wraps=R.read_text) as read:
            with self.assertRaises(ValueError):
                query.execute("get", ["C-5012#statement"])
            read.assert_not_called()

    def test_wrong_folder_cannot_shadow_the_canonical_record(self):
        shadow = self.root / "questions/C-5012.md"
        shadow.parent.mkdir()
        shadow.write_text("Misplaced file.", encoding="utf-8")
        graph = Graph()
        self.assertIn("questions/C-5012.md", "\n".join(graph.errors))
        args = ["C-5012#statement"]
        self.assertEqual(query.execute("get", args), query.execute("get", args, graph=graph))

    def test_invalid_requests_fail_before_opening_a_record(self):
        for command, args in (
                ("get", ["C-5012", "../claims/C-5012.md"]),
                ("get", ["C-5012@status", "--body"]),
                ("get", ["C-5012#statement", "--json", "--body"]),
                ("get", ["proofs/../proofs/mean.md#mean", "--json"]),
                ("outline", ["C-5012#statement"]),
                ("context", ["C-5012#statement@bad"])):
            with self.subTest(command=command, args=args), patch.object(R, "read_text") as read:
                with self.assertRaises(ValueError):
                    query.execute(command, args)
                read.assert_not_called()
