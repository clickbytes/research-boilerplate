"""Bounded work pages, fixed receipt selections and mandatory evidence."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import query
import records as R


def ids(page):
    return [key for key in page["passages"] if R.ID_RE.fullmatch(key)]


class Pages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for change in (patch.object(R, "ROOT", str(self.root)), patch.object(R, "branch", return_value="")):
            change.start()
            self.addCleanup(change.stop)
        for n in range(12):
            need = "author" if n % 3 == 0 else "data"
            self.put(f"T-{n:04d}", f"status: open\nsort: work\nneeds: [{need}]")
        for n in range(4):
            self.put(f"Q-{n:04d}", "status: proposed\nneeds: [data]")
        self.put("I-0001", "status: running\nquestion: Q-0001")

    def put(self, ident, fields, body=""):
        kind = R.PREFIX_KIND[ident[0]]
        file = self.root / R.KINDS[kind]["folder"] / (ident + ".md")
        file.parent.mkdir(exist_ok=True)
        title = "Measure café samples ☕ " * 4 + ident[-4:]
        file.write_text(f"---\nid: {ident}\nkind: {kind}\ntitle: {title}\n{fields}\n---\n{body}\n",
                        encoding="utf-8")

    def test_limit_and_offset_count_records_across_states(self):
        for state, total in (("", 16), ("blocked", 4), ("active", 1), ("actionable", 11)):
            with self.subTest(state=state):
                args = ["--json"] + (["--state", state] if state else [])
                full = ids(json.loads(query.execute("work", args)))
                self.assertEqual(len(full), total)
                for pos in range(0, total, 3):
                    page = json.loads(query.execute("work", [*args, "--limit", "3", "--offset", str(pos)]))
                    self.assertEqual(ids(page), full[pos:pos + 3])
                    self.assertEqual(page["continuation"], f"--offset {pos + 3}" if pos + 3 < total else None)

    def test_bounded_pages_preserve_complete_rows_until_exhausted(self):
        full = json.loads(query.execute("work", ["--json"]))
        cap = len(query.execute("work", ["--json", "--limit", "3"]).encode())
        seen, offset = [], []
        while True:
            text = query.execute("work", ["--json", "--max-bytes", str(cap), *offset])
            self.assertTrue(text.endswith("\n"))
            self.assertLessEqual(len(text.encode()), cap)
            page = json.loads(text)
            self.assertTrue(ids(page))
            for key in ids(page):
                self.assertNotIn(key, seen)
                self.assertEqual(page["passages"][key], full["passages"][key])
                seen.append(key)
            if not page["continuation"]:
                break
            self.assertEqual(page["continuation"], f"--offset {len(seen)}")
            offset = page["continuation"].split()
        self.assertEqual(seen, ids(full))

    def test_first_row_must_fit_including_utf8_and_final_lf(self):
        args = ["--state", "active", "--json"]
        full = query.execute("work", args)
        size = len(full.encode())
        self.assertGreater(size, len(full))
        self.assertEqual(query.execute("work", [*args, "--max-bytes", str(size)]), full)
        with self.assertRaises(ValueError):
            query.execute("work", [*args, "--max-bytes", str(size - 1)])

    def test_receipt_reuses_only_the_page_that_fit(self):
        with self.assertRaises(ValueError):
            query.execute("work", ["--receipt", "--json", "--max-bytes", "1"])
        self.assertFalse(list((self.root / ".researchgraph/receipts").glob("*.json")))
        cap = len(query.execute("work", ["--json", "--limit", "4"]).encode())
        args = ["--max-bytes", str(cap), "--json"]
        first = json.loads(query.execute("work", [*args, "--receipt"]))
        self.assertTrue(ids(first))
        self.assertLess(len(ids(first)), 16)
        self.assertEqual(first["continuation"], f"--offset {len(ids(first))}")
        same = json.loads(query.execute("work", [*args, "--since-receipt", first["receipt"]]))
        self.assertEqual(same["passages"], {})
        self.assertCountEqual(same["reused"], first["passages"].keys())
        self.assertEqual(same["continuation"], first["continuation"])

    def test_text_reuse_checks_the_tail_even_if_every_visible_row_matches(self):
        args = ["measure", "--limit", "3"]
        first = query.execute("find", [*args, "--receipt"])
        self.assertIn("more 14 --offset 3", first)
        repeat = [*args, "--since-receipt", first.split("receipt ")[-1].strip()]
        same = query.execute("find", repeat)
        self.assertTrue(same.startswith("unchanged | reused all 3\n"))
        self.assertNotIn("Q-0000", same)
        self.put("T-9999", "status: open\nsort: work\nneeds: [data]")
        changed = query.execute("find", repeat)
        self.assertNotIn("unchanged", changed)
        self.assertIn("more 15 --offset 3", changed)
        self.assertNotIn("Measure café", changed)
        again = query.execute("find", [*args, "--since-receipt", changed.split("receipt ")[-1].split()[0]])
        self.assertTrue(again.startswith("unchanged | reused all 3\n"))

    def test_acknowledgement_fits_the_same_limit_as_two_empty_fields(self):
        self.put("C-0001", "status: open\na:\nb:")
        args = ["C-0001@a", "C-0001@b", "--max-bytes", "53"]
        first = query.execute("get", [*args, "--receipt"])
        self.assertEqual(len(first.encode()), 53)
        token = first.split("receipt ")[-1].strip()
        follow = query.execute("get", [*args, "--since-receipt", token])
        self.assertLessEqual(len(follow.encode()), 53)
        self.assertEqual(follow, f"reused all 2\nreceipt {token}\n")

    def test_text_reuse_preserves_reordered_and_invalidated_addresses(self):
        args = ["--state", "actionable"]
        first = query.execute("work", [*args, "--receipt"])
        repeat = [*args, "--since-receipt", first.split("receipt ")[-1].strip()]
        order = self.root / "HYPOTHESIS.md"
        order.write_text("## What remains\nQ-0003\nQ-0000\n", encoding="utf-8")
        moved = query.execute("work", repeat)
        self.assertNotIn("unchanged", moved)
        self.assertNotIn("reused remaining", moved)
        self.assertLess(moved.index("Q-0003"), moved.index("Q-0000"))
        self.put("T-0001", "status: done\nsort: work\nneeds: [data]")
        changed = query.execute("work", repeat)
        self.assertIn("invalidated T-0001", changed)
        self.assertIn("order ", changed)
        self.assertNotIn("reused remaining", changed)

    def test_reordering_and_editing_a_question_preserves_new_page_order(self):
        order = self.root / "HYPOTHESIS.md"
        order.write_text("## What remains\nQ-0000\nQ-0002\nQ-0003\n", encoding="utf-8")
        flags = ["--json"]
        first = json.loads(query.execute("work", [*flags, "--receipt"]))
        order.write_text("## What remains\nQ-0000\nQ-0003\nQ-0002\n", encoding="utf-8")
        path = self.root / "questions/Q-0002.md"
        path.write_text(path.read_text(encoding="utf-8").replace("café", "water"), encoding="utf-8")
        diff = json.loads(query.execute("work", [*flags, "--since-receipt", first["receipt"]]))
        fresh = json.loads(query.execute("work", flags))
        combined = {**first["passages"], **diff["passages"]}
        self.assertEqual([(k, combined[k]) for k in diff["order"]], list(fresh["passages"].items()))

    def test_even_a_single_item_follow_up_must_fit_as_a_fresh_page(self):
        args = ["--limit", "1", "--json"]
        size = len(query.execute("work", [*args, "--receipt"]).encode())
        args += ["--max-bytes", str(size)]
        first = json.loads(query.execute("work", [*args, "--receipt"]))
        record = ids(first)[0]
        path = self.root / R.KINDS[R.PREFIX_KIND[record[0]]]["folder"] / (record + ".md")
        path.write_text(path.read_text(encoding="utf-8").replace("title: ", "title: X"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "fresh read"):
            query.execute("work", [*args, "--since-receipt", first["receipt"]])

    def test_new_mandatory_evidence_cannot_be_dropped_to_fit_a_diff(self):
        body = "## Statement\nEqual rates."
        self.put("C-0012", "status: reported", body)
        args = ["C-0012", "--json"]
        cap = len(query.execute("context", [*args, "--receipt"]).encode())
        args += ["--max-bytes", str(cap)]
        first = json.loads(query.execute("context", [*args, "--receipt"]))
        receipts = self.root / ".researchgraph/receipts"
        before = set(receipts.iterdir())
        self.put("C-0012", "status: reported", body + "\n## Alternative explanation\n" + "Drift. " * cap)
        with self.assertRaises(ValueError):
            query.execute("context", [*args, "--since-receipt", first["receipt"]])
        self.assertEqual(set(receipts.iterdir()), before)

    def test_receipt_allows_whole_optional_sections_to_be_omitted(self):
        self.put("Q-0100", "status: answered\nanswered_by: [C-0101]")
        self.put("C-0101", "status: derived", "## Statement\nTotal.\n## What would end it\n" + "Error " * 200)
        flags = ["Q-0100", "--details", "--json", "--max-bytes", "900"]
        first = json.loads(query.execute("context", [*flags, "--receipt"]))
        self.assertIn("C-0101#statement", first["passages"])
        self.assertEqual(first["omitted"], {"budget": 1})
        self.assertEqual(first["continuation"], "C-0101#what-would-end-it")
        follow = json.loads(query.execute("context", [*flags, "--since-receipt", first["receipt"]]))
        self.assertEqual(first["continuation"], follow["continuation"])
        self.assertNotIn("C-0101#what-would-end-it", follow["reused"])
        self.assertFalse(follow["passages"])
