"""The same open records should have one classification in every view."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from workqueue import classify  # noqa: E402


def record(kind="question", status="open", **fields):
    return {"kind": kind, "fields": dict(fields, status=status)}


class WorkQueue(unittest.TestCase):
    def test_external_needs_and_task_sorts(self):
        records = {
            "T-0003": record("task", sort="blocked", needs=["data"]),
            "T-0001": record("task", sort="decide", needs=["data"]),
            "Q-0001": record(needs=["person", "data", "access", "person"]),
            "T-0002": record("task", sort="decide", needs=["author", "author"]),
            "Q-0002": record(needs=["data", "data"]),
            "T-0004": record("task", sort="work", needs=["data"]),
        }
        items = classify(records)
        self.assertEqual([x.ident for x in items], sorted(records))
        self.assertEqual([x.reasons for x in items],
                         [("access", "person"), (), ("author",), ("author",), ("blocked",), ()])
        self.assertEqual([x.ident for x in items if x.state == "actionable"], ["Q-0002", "T-0004"])
        self.assertIs(items[0].rec, records["Q-0001"])
        self.assertEqual(items[0].rec["fields"]["needs"], ["person", "data", "access", "person"])

    def test_unresolved_cycles_and_missing_links_remain_visible(self):
        items = classify({
            "Q-0001": record(needs=["data"], blocked_by=["Q-0099", "Q-0002", "Q-0002"]),
            "Q-0002": record(needs=["data"], blocked_by=["Q-0001"]),
            "Q-0003": record(needs=["data"], blocked_by=["Q-0004", "Q-0005"]),
            "Q-0004": record(status="answered"),
            "Q-0005": record(status="closed"),
        })
        self.assertEqual([(x.state, x.reasons) for x in items],
                         [("blocked", ("Q-0002", "Q-0099")), ("blocked", ("Q-0001",)), ("actionable", ())])

    def test_missing_and_invalid_needs_cannot_qualify(self):
        items = classify({
            "Q-0001": record(), "Q-0002": record(needs=[]),
            "Q-0003": record(needs="data"), "Q-0004": record(needs=["data", "unknown"]),
        })
        self.assertTrue(all(x.state == "blocked" for x in items))
        self.assertEqual([x.reasons for x in items],
                         [("missing needs",), ("missing needs",), ("invalid needs",), ("invalid needs",)])

    def test_active_questions_keep_their_blockers_and_are_never_new_candidates(self):
        items = classify({
            "I-0004": record("iteration", "running", question="Q-0001"),
            "I-0003": record("iteration", "planned", question="Q-0001"),
            "I-0002": record("iteration", "closed", question="Q-0002"),
            "I-0001": record("iteration", "abandoned", question="Q-0002"),
            "I-0005": record("iteration", "planned", question="Q-0003"),
            "Q-0001": record(status="proposed", needs=["field"], blocked_by=["Q-0002"]),
            "Q-0002": record(needs=["data"]),
            "Q-0003": record(needs=["data"]),
            "T-0001": record("task", "done"),
            "T-0002": record("task", "proposed"),
        })
        self.assertEqual([(x.ident, x.state, x.iterations, x.reasons) for x in items], [
            ("Q-0001", "active", ("I-0003", "I-0004"), ("field", "Q-0002")),
            ("Q-0002", "actionable", (), ()),
            ("Q-0003", "active", ("I-0005",), ()),
        ])
