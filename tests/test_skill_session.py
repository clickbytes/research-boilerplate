"""Deterministic tests for timed handoff recovery."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/lab-research/scripts/session.py"
spec = importlib.util.spec_from_file_location("skill_session", SCRIPT)
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)


class TimedSession(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "input.txt").write_text("original", encoding="utf-8")
        self.start = "2026-12-15T10:00:00Z"

    def test_resume_at_minute_35_preserves_original_deadline(self):
        first = session.start(self.root, "Compare methods", "T-0001", 60,
                              "Inspect baseline", self.start)
        self.assertEqual(first["deadline_utc"], "2026-12-15T11:00:00Z")
        resumed = session.report(self.root, "2026-12-15T10:35:00Z")
        self.assertEqual(resumed["remaining_seconds"], 25 * 60)
        self.assertEqual(resumed["action"], "resume")

    def test_minute_61_hands_off_and_does_not_extend(self):
        session.start(self.root, "Goal", "T-0001", 60, "Review", self.start)
        resumed = session.report(self.root, "2026-12-15T11:01:00Z")
        self.assertEqual(resumed["action"], "handoff")
        self.assertEqual(resumed["remaining_seconds"], 0)
        self.assertEqual(resumed["deadline_utc"], "2026-12-15T11:00:00Z")

    def test_changed_input_requires_recheck(self):
        session.start(self.root, "Goal", "T-0001", 60, "Review", self.start)
        (self.root / "input.txt").write_text("changed", encoding="utf-8")
        resumed = session.report(self.root, "2026-12-15T10:35:00Z")
        self.assertTrue(resumed["stale_inputs"])
        self.assertEqual(resumed["action"], "recheck inputs")

    def test_missing_goal_tools_are_explicit_and_local_goal_survives(self):
        result = session.start(self.root, "Goal", "T-0001", 60, "Review", self.start)
        self.assertIn("local checkpoint", result["goal_tools"])
        with self.assertRaisesRegex(ValueError, "resume"):
            session.start(self.root, "Other", "T-0002", 60, "Restart", self.start)
        self.assertEqual(session.load(self.root)["goal"]["task"], "T-0001")


if __name__ == "__main__":
    unittest.main()
