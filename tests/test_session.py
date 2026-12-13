"""Verify the cold start and the generated reports against the same disposable records."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import generate
import query
import records as R
import workqueue


class Session(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        change = patch.object(R, "ROOT", str(self.root))
        change.start()
        self.addCleanup(change.stop)

    def put(self, ident, fields):
        kind = R.PREFIX_KIND[ident[0]]
        file = self.root / R.KINDS[kind]["folder"] / (ident + ".md")
        file.parent.mkdir(exist_ok=True)
        file.write_text(f"---\nid: {ident}\nkind: {kind}\ntitle: Item {ident}\n{fields}\n---\n", encoding="utf-8")

    def project(self):
        (self.root / "pyproject.toml").write_text('version = "0.3.0"\n', encoding="utf-8")
        (self.root / "CHANGELOG.md").write_text("## 0.2.0 (2025-01-03)\n", encoding="utf-8")
        (self.root / "HYPOTHESIS.md").write_text(
            "## What remains\n1. Q-0003. Later consider Q-0001.\n2. Q-0005 through Q-0007.\n",
            encoding="utf-8")

    def test_priority_ignores_mentions_and_expands_ranges(self):
        order = workqueue.programme_order(
            "## Intro\nQ-0008.\n## What remains\n1. Q-0003 with Q-0001.\n"
            "2. Q-0005 through Q-0007. See Q-0009.\n- [Q-0004](link)\nQ-0003.\n## End\nQ-0008.\n")
        self.assertEqual(list(order), ["Q-0003", "Q-0005", "Q-0006", "Q-0007", "Q-0004"])

    def test_start_keeps_active_blockers_and_reversals_with_focus(self):
        self.put("Q-0001", "status: open\nneeds: [author, data]")
        self.put("I-0001", "status: running\nquestion: Q-0001")
        self.put("T-0001", "status: superseded\nsort: decide")
        self.put("C-0001", "status: withdrawn")
        self.put("D-0001", "status: superseded\nsuperseded_by: D-0002")
        self.put("D-0002", "status: accepted\nsupersedes: [D-0001]")
        self.put("Q-0002", "status: proposed\nneeds: [data]")
        out = query.execute("start", ["--focus", "absent"])
        for value in ("branch unknown", "version unknown", "I-0001 running Q-0001 blocked by author",
                      "C-0001 withdrawn", "D-0001 superseded by D-0002", "next none in focus",
                      "1 actionable, 0 blocked in queue, 1 active", "1 outside focus"):
            self.assertIn(value, out)
        self.assertNotIn("T-0001", out)
        self.assertIn("No claims remain standing", generate.standing_block(generate._by_kind()))
        self.assertIn("active · I-0001, author", generate.table_questions(generate._by_kind(), ""))
        self.assertIn("I-0001, author", query.execute("work", ["--state", "active"]))

    def test_work_and_views_agree_on_dependencies_and_author_input(self):
        self.project()
        self.put("T-0001", "status: open\nsort: decide\nneeds: [data]")
        self.put("T-0002", "status: open\nsort: work\nneeds: [data, author]")
        self.put("Q-0001", "status: open\nneeds: [data]\nblocks: [Q-0003]")
        self.put("Q-0003", "status: open\nneeds: [data]\nblocked_by: [Q-0001]")
        self.put("Q-0004", "status: answered\nblocks: [Q-0005]")
        self.put("Q-0005", "status: proposed\nneeds: [data]\nblocked_by: [Q-0004]")
        start = query.execute("start", [])
        self.assertIn("version 0.3.0 in progress | last release 0.2.0 (2025-01-03)", start)
        self.assertIn("next Q-0005", start)
        first = query.execute("work", ["--limit", "1"])
        self.assertIn("Q-0005", first)
        self.assertIn("--offset 1", first)
        self.assertNotIn("next Q-0003", start)
        self.assertIn("2 actionable, 3 blocked", start)
        ready = json.loads(query.execute("work", ["--json", "--state", "actionable"]))
        self.assertEqual(set(ready["passages"]), {"actionable", "Q-0001", "Q-0005"})
        blocked = query.execute("work", ["--state", "blocked"])
        self.assertIn("Q-0003 open Q-0001", blocked)
        self.assertIn("T-0001 open author", blocked)
        self.assertIn("T-0002 open author", blocked)
        k = generate._by_kind()
        self.assertIn("Recommended next: [Q-0005]", generate.now_block(k))
        self.assertIn("blocked · Q-0001", generate.brief(k))
        self.assertNotIn("**Blocked by:** Q-0004", generate.open_questions(k))
        self.assertIn("**Blocked by:** Q-0001", generate.open_questions(k))
        self.assertIn("## Work the project can do unaided\n\nNothing.", generate.todo(k))
        self.assertIn("2, of which 2 are blocked", dict(generate.status_rows(k))["Open tasks"])
        row = next(line for line in generate.open_block(k).splitlines() if "unaided" in line)
        self.assertNotRegex(row, "T-000[12]|Q-0003")
        self.assertIn("Q-0005", row)
