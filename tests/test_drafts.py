"""Malformed draft metadata should leave other reads and the last valid edit intact."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check
import cli
import generate
import protocol
import query
import records as R


class Drafts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        override = patch.object(R, "ROOT", str(self.root))
        override.start()
        self.addCleanup(override.stop)
        self.put("Q-0100", 'title: "[draft]"\nstatus: open\nneeds: [data]\nblocks: []\nblocked_by: []\n'
                 'answered_by: []\nintroduced: 0.1.0\ncustom_notes: [one, two]')

    def put(self, ident, fields):
        kind = R.PREFIX_KIND[ident[0]]
        rel = f"{R.KINDS[kind]['folder']}/{ident}.md"
        R.write_text(R.path(rel), f"---\nid: {ident}\nkind: {kind}\n{fields}\n---\n")
        return rel

    def test_list_in_scalar_field_names_record_and_field(self):
        for ident, key, value in (("C-0101", "title", "[draft]"), ("C-0101", "proof", "[proofs/bad.md]"),
                                  ("C-0101", "figure", "[diagram]"), ("I-0101", "question", "[Q-0100]")):
            with self.subTest(key=key):
                fields = f"{key}: {value}"
                if key == "figure":
                    self.put("C-0102", "title: Reconstruction")
                    fields += "\nreconstructions: [C-0102]"
                rel = self.put(ident, fields)
                state = check.State()
                check.check_fields(state)
                check.check_evidence(state)
                self.assertTrue(any(f"[fields] {rel}" in line and key in line for line in state.errors),
                                state.errors)
                for command, args in (("find", ["draft"]), ("validate", [])):
                    with self.assertRaises(ValueError) as caught:
                        query.execute(command, args)
                    self.assertIn(ident, str(caught.exception))
                    self.assertIn(key, str(caught.exception))
                (self.root / rel).unlink()

    def test_quoted_brackets_and_custom_lists_are_valid(self):
        state = check.State()
        check.check_fields(state)
        self.assertEqual(state.errors, [])
        self.assertEqual(query.execute("get", ["Q-0100@title"]), "Q-0100@title | [draft]\n")
        self.assertEqual(query.execute("get", ["Q-0100@custom_notes"]), "Q-0100@custom_notes | [one, two]\n")
        self.assertIn("Q-0100", query.execute("find", ["draft"]))

    def test_protocol_recovers_after_a_malformed_draft(self):
        self.put("C-0101", "title: [draft]")

        def call(number, name, args):
            return protocol.dispatch({"jsonrpc": "2.0", "id": number, "method": "tools/call",
                                      "params": {"name": name, "arguments": args}})["result"]

        failure = call(1, "find", {"query": "draft"})
        self.assertTrue(failure["isError"])
        message = failure["content"][0]["text"]
        self.assertIn("C-0101", message)
        self.assertIn("title", message)
        self.assertNotIn("Traceback", message)
        result = call(2, "get", {"addresses": ["Q-0100@title"]})
        self.assertFalse(result["isError"])
        self.assertIn("[draft]", result["content"][0]["text"])

    def test_rejected_proof_edit_restores_record_and_generated_views(self):
        copy = self.root / "copy"
        ignore = shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache", ".researchgraph")
        shutil.copytree(ROOT, copy, ignore=ignore)

        def cli(*args):
            return subprocess.run([sys.executable, "-X", "utf8", "research.py", *args], cwd=copy,
                                  env=dict(os.environ, RESEARCH_BRANCH=""), capture_output=True, encoding="utf-8")

        made = cli("new", "claim", "Draft check")
        self.assertEqual(made.returncode, 0, made.stdout + made.stderr)
        rel = re.search(r"^made (\S+)", made.stdout, re.M)[1]
        file = copy / rel
        text = file.read_text(encoding="utf-8")
        for name in ("Statement", "What would end it"):
            text = text.replace(f"## {name}\n", f"## {name}\n\nExample.\n")
        file.write_text(text, encoding="utf-8", newline="\n")
        valid = cli("set", file.stem, "status", "open")
        self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
        file.write_bytes(file.read_text(encoding="utf-8").replace("\n", "\r\n").encode("utf-8"))
        files = [file, *(copy / "build").glob("*"), copy / "README.md", copy / "claims/README.md",
                 copy / "VERSIONS.md", copy / "TODO.md", copy / "OPEN_QUESTIONS.md"]
        before = {path: path.read_bytes() for path in files if path.is_file()}
        rejected = cli("set", file.stem, "proof", "[x]")
        self.assertNotEqual(rejected.returncode, 0)
        output = rejected.stdout + rejected.stderr
        self.assertNotIn("Traceback", output)
        self.assertIn(rel, output)
        self.assertIn("proof", output)
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_failure_during_regeneration_restores_source_and_views(self):
        record = self.root / "questions/Q-0100.md"
        initial = record.read_bytes().replace(b"\n", b"\r\n")
        record.write_bytes(initial)
        view = self.root / "existing.md"
        view.write_bytes(b"old\r\n")
        failing = self.root / "last.md"
        failing.write_bytes(b"last\n")
        write = R.write_text

        def faulty(path, text):
            write(path, text)
            if Path(path).samefile(failing):
                raise OSError("test failure")

        changes = {"created.md": "first", "existing.md": "new", "last.md": "partial"}
        with patch.object(check, "run", return_value=check.State()), \
                patch.object(generate, "outputs", return_value=changes), \
                patch.object(R, "write_text", side_effect=faulty):
            with self.assertRaisesRegex(OSError, "test failure"):
                cli.cmd_set(["Q-0100", "status", "closed"])
        self.assertEqual(record.read_bytes(), initial)
        self.assertEqual(view.read_bytes(), b"old\r\n")
        self.assertEqual(failing.read_bytes(), b"last\n")
        self.assertFalse((self.root / "created.md").exists())

    def test_exclusive_creation_and_identifier_limit_preserve_the_ledger(self):
        ledger = self.root / "IDS.txt"
        ledger.write_bytes(b"Q-9999\n")
        with self.assertRaisesRegex(SystemExit, "four-digit"):
            cli.cmd_new(["question", "Unavailable"])
        existing = "questions/Q-0100.md"
        before = (self.root / existing).read_bytes()
        with self.assertRaises(FileExistsError):
            R.write_batch({existing: "duplicate", "IDS.txt": "changed"}, create=existing)
        self.assertEqual(ledger.read_bytes(), b"Q-9999\n")
        self.assertEqual((self.root / existing).read_bytes(), before)

    def test_interruption_restores_ledger_and_releases_writer_lock(self):
        ledger = self.root / "IDS.txt"
        ledger.write_bytes(b"Q-0100\r\n")
        with self.assertRaises(KeyboardInterrupt), R.writer_lock():
            with self.assertRaisesRegex(OSError, "writer lock"):
                cli.cmd_new(["task", "Concurrent"])
            with patch.object(R, "write_text", side_effect=KeyboardInterrupt):
                R.write_batch({"new.md": "draft", "IDS.txt": "new ledger"}, create="new.md")
        with R.writer_lock():
            self.assertFalse((self.root / "new.md").exists())
            self.assertEqual(ledger.read_bytes(), b"Q-0100\r\n")
