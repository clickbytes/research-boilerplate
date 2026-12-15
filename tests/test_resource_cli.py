"""Exercise resource options using an isolated host ledger."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from tools import resource_monitor as monitor, resource_policy as policy, resources


class CommandLine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "Łódź"
        self.root.mkdir()
        state = patch.dict(os.environ, RESEARCHGRAPH_HOME=tmp.name)
        state.start()
        self.addCleanup(state.stop)

    def cli(self, *args, code=0):
        stream = io.StringIO()
        with redirect_stdout(stream):
            result = resources.main(["--json", *args], self.root)
        self.assertEqual(result, code, stream.getvalue())
        return json.loads(stream.getvalue())

    def test_profiles_and_host_reset(self):
        for profile in policy.PROFILES:
            self.assertEqual(self.cli("profile", profile)["profile"], profile)
        self.assertTrue(self.cli("host", "--cpu", "50%", "--ram", "50%")["host_configured"])
        self.assertTrue(self.cli("host", "--reset", "--cpu", "20%", code=2)["error"])
        self.assertFalse(self.cli("host", "--reset")["host_configured"])

    def test_invalid_args_and_json_command(self):
        for args in (("set", "--cpu", "101%"), ("set", "--workers", "0"),
                     ("profile", "unknown"), ("run", "--wait", "bad")):
            self.assertIn("error", self.cli(*args, code=2))
        self.assertFalse(policy.path(self.root).exists())
        self.cli("set", "--cpu", "50%", "--ram", "50%", "--workers", "2",
                 "--enforcement", "soft", "--no-adaptive")
        result = self.cli("run", "--", sys.executable, "-c", "import sys;print(42);sys.exit(3)", code=3)
        self.assertEqual(result["returncode"], 3)
        self.assertEqual(result["stdout"].strip(), "42")
        self.assertFalse(result["output_truncated"])

    def test_watch_reloads_policy(self):
        self.cli("profile", "desktop")
        observed = []
        def capture(root, cfg, data):
            observed.append(data["profile"])
            if len(observed) == 2:
                raise KeyboardInterrupt
            policy.path(root).write_text(json.dumps(policy.profile("night")))
        with patch.object(resources, "telemetry", capture), patch.object(resources.time, "sleep"), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(resources.main(["watch"], self.root), 130)
        self.assertEqual(observed, ["desktop", "night"])

    def test_container_limits(self):
        (self.root / "cpu.max").write_text("75000 100000")
        (self.root / "memory.max").write_text("4096")
        (self.root / "memory.current").write_text("3072")
        self.assertEqual(monitor.container_limits(8, 65536, 32768, self.root), (.75, 4096, 1024))

    def test_resume_rechecks_policy_but_ignores_telemetry(self):
        from tools import agentflow
        with patch.object(agentflow.R, "ROOT", str(self.root)):
            before = agentflow._revision()
            self.cli("profile", "desktop")
            configured = agentflow._revision()
            self.assertNotEqual(before, configured)
            (policy.path(self.root).parent / "telemetry.jsonl").write_text("{}")
            self.assertEqual(configured, agentflow._revision())
            self.cli("set", "--cpu", "15%")
            self.assertNotEqual(configured, agentflow._revision())

    @unittest.skipUnless(os.name == "nt" or os.getenv("RESEARCHGRAPH_CGROUP"), "needs hard limits")
    def test_interrupt_releases_hard_tree(self):
        self.cli("set", "--cpu", "50%", "--ram", "192MB", "--workers", "1", "--no-adaptive")
        def interrupt(*args):
            end = time.monotonic() + 15
            while not (self.root / "ready").exists():
                if time.monotonic() > end:
                    self.fail("descendant not ready")
                time.sleep(.025)
            raise KeyboardInterrupt

        child = ("import pathlib,time;pathlib.Path('ready').touch();"
                 "time.sleep(.8);pathlib.Path('escaped').touch()")
        parent = "import sys,subprocess;subprocess.call([sys.executable,'-c',sys.argv[1]])"
        with patch.object(resources, "_wait", interrupt), self.assertRaises(KeyboardInterrupt):
            resources.experiment(self.root, [sys.executable, "-c", parent, child], cwd=self.root)
        time.sleep(1)
        self.assertFalse((self.root / "escaped").exists())
        self.assertEqual(self.cli()["workers"], 0)
