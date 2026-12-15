import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).parents[1] / ".agents/skills/lab-research/scripts/notify.py"
spec = importlib.util.spec_from_file_location("skill_notify", SCRIPT)
notify = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = notify
spec.loader.exec_module(notify)


class NotifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "LAB_RESEARCH_NOTIFY_MUTE": "",
            "LAB_RESEARCH_NOTIFY_STATE": str(Path(self.tmp.name) / "state.json"),
            "LAB_RESEARCH_NOTIFY_COMMAND": "fake {message}",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.tmp.cleanup)

    @patch.object(notify.subprocess, "run")
    def test_announces_event_once(self, run):
        run.return_value.returncode = 0
        self.assertTrue(notify.announce("80 of 100 trials completed"))
        self.assertFalse(notify.announce("80 of 100 trials completed"))
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][-1], "80 of 100 trials completed")

    @patch.object(notify.subprocess, "run")
    def test_mute_and_missing_backend_skip(self, run):
        self.assertFalse(notify.announce("checkpoint", muted=True))
        with patch.dict(os.environ, {"LAB_RESEARCH_NOTIFY_COMMAND": "", "LAB_RESEARCH_NOTIFY_MUTE": ""}):
            with patch.object(notify.sys, "platform", "linux"):
                self.assertFalse(notify.announce("checkpoint"))
        run.assert_not_called()

    @patch.object(notify.subprocess, "run")
    def test_windows_message_is_data(self, run):
        event = "Łódź $name 'quoted' & 80%"
        run.return_value.returncode = 0
        with patch.dict(os.environ, {"LAB_RESEARCH_NOTIFY_COMMAND": ""}), patch.object(notify.sys, "platform", "win32"):
            self.assertTrue(notify.announce(event))
        self.assertNotIn(event, " ".join(run.call_args.args[0]))
        self.assertEqual(event, run.call_args.kwargs["env"]["LAB_RESEARCH_EVENT"])


if __name__ == "__main__":
    unittest.main()
