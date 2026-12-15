"""Deadline, cleanup, output and optional telemetry regressions."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from tools import resource_policy as policy, resources as r


class RunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, RESEARCHGRAPH_HOME=tmp.name, LAB_RESEARCH_NOTIFY_MUTE="0")
        env.start()
        self.addCleanup(env.stop)
        self.cfg = policy.profile("desktop")
        self.cfg["execution"].update(enforcement="soft", adaptive=False, max_workers=1)
        self.cfg["cpu"].update(limit=1, reserve=0, sample_interval_sec=.1)
        self.cfg["memory"].update(limit="128MB", reserve=0)
        self.folder = policy.path(self.root).parent
        self.folder.mkdir()
        self.configure()

    def configure(self):
        policy.path(self.root).write_text(json.dumps(self.cfg))

    def command(self, code, *args, timeout=30):
        return r.experiment(self.root, [sys.executable, "-c", code, *args], cwd=self.root,
                            timeout=timeout, capture_output=True, text=True)

    @unittest.skipUnless(os.name == "nt" or os.getenv("RESEARCHGRAPH_CGROUP"),
                         "requires hard containment")
    def test_child_memory_event_overrules_zero_parent_exit(self):
        self.cfg["execution"]["enforcement"] = "hard"
        self.configure()
        child = "try: a=bytearray(192*1024**2)\nexcept MemoryError: pass"
        parent = ("import sys,subprocess;subprocess.call([sys.executable,'-c',sys.argv[1]]);"
                  "print('parent completed')")
        result = r.reproduce(self.root, [sys.executable, "-c", parent, child],
                             cwd=self.root, timeout=30, capture_output=True, text=True)
        self.assertIn("parent completed", result.stdout, result.stderr)
        self.assertTrue(result.resources.get("memory_limit_hit"), result.resources)
        self.assertEqual(result.resources["outcome"], "memory_limit")
        self.assertNotEqual(result.returncode, 0)

    def test_late_ledger_grant_released_without_launch(self):
        locked = threading.Event()

        def lock():
            with policy.ledger():
                locked.set()
                time.sleep(.5)

        cmd = [sys.executable, "-c", "import pathlib;pathlib.Path('late').touch()"]
        receipt = {}
        with ThreadPoolExecutor(1) as pool:
            worker = pool.submit(lock)
            self.assertTrue(locked.wait(5))
            with self.assertRaisesRegex(ValueError, "admission deadline"):
                r.experiment(self.root, cmd, cwd=self.root, wait=.1, receipt=receipt)
            worker.result()
        self.assertFalse((self.root / "late").exists())
        self.assertEqual(receipt["decision"], "HOLD")
        self.assertEqual(r.status(self.root, self.cfg)["workers"], 0)

    def test_wait_rechecks_settings_and_expires_before_retry(self):
        seen = []

        def hold(root, cfg, reserve):
            seen.append(cfg["cpu"]["limit"])
            self.cfg["cpu"]["limit"] = .5
            self.configure()
            return {"decision": "HOLD", "reason": "budget"}

        with patch.object(r, "status", hold), patch.object(r, "telemetry"):
            with self.assertRaisesRegex(ValueError, "admission deadline"):
                r.experiment(self.root, ["unused"], wait=.25)
        self.assertEqual(seen[0], 1)
        self.assertTrue(seen[1:])
        self.assertTrue(all(limit == .5 for limit in seen[1:]))

    def test_slow_sample_cannot_hide_timeout(self):
        modes = ["soft"]
        if os.name == "nt" or os.getenv("RESEARCHGRAPH_CGROUP"):
            modes.append("hard")
        for mode in modes:
            with self.subTest(mode=mode):
                self.cfg["execution"]["enforcement"] = mode
                self.configure()
                slow = threading.Event()
                resume = threading.Event()
                original = r.status

                def delayed(root, cfg, reserve=False):
                    if reserve:
                        return original(root, cfg, reserve)
                    slow.set()
                    resume.wait(2)
                    return {"reason": None}

                try:
                    with patch.object(r, "status", delayed):
                        with self.assertRaises(subprocess.TimeoutExpired):
                            self.command("import time,pathlib;time.sleep(1);pathlib.Path('late').touch()",
                                         timeout=.5)
                        self.assertTrue(slow.is_set())
                finally:
                    resume.set()
                self.assertFalse((self.root / "late").exists())
                self.assertEqual(original(self.root, self.cfg)["workers"], 0)

    def test_grandchild_holding_pipes_stops_at_exit_and_timeout(self):
        # Wait until the descendant is demonstrably alive before the parent exits.
        child = ("import pathlib,time;pathlib.Path('started').touch();"
                 "time.sleep(2);pathlib.Path('escaped').touch()")
        parent = ("import subprocess,sys,pathlib,time\n"
                  "subprocess.Popen([sys.executable,'-c',sys.argv[1]])\n"
                  "while not pathlib.Path('started').exists(): time.sleep(.01)\n"
                  "time.sleep(float(sys.argv[2]))")
        result = self.command(parent, child, "0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(result.output_truncated)
        (self.root / "started").unlink()
        with self.assertRaises(subprocess.TimeoutExpired):
            self.command(parent, child, "10", timeout=1.5)
        self.assertTrue((self.root / "started").exists())
        self.assertEqual(r.status(self.root, self.cfg)["workers"], 0)
        time.sleep(2.1)
        self.assertFalse((self.root / "escaped").exists())

    def test_large_stdout_and_stderr_keep_bounded_tails(self):
        result = self.command("import os\nfor fd in (1,2): os.write(fd,b'x'*3000000+b'\\xffend')")
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.output_truncated)
        for out in (result.stdout, result.stderr):
            self.assertLessEqual(len(out), r.TAIL_BYTES + 100)
            self.assertIn("truncated", out)
            self.assertTrue(out.endswith("end"))

    def test_logging_failure_does_not_change_success(self):
        with patch.object(r, "_append_sample", side_effect=OSError("full disk")):
            result = self.command("print('done')")
        self.assertEqual(result.stdout.strip(), "done")
        self.assertEqual(result.returncode, 0)

    def test_rotate_and_cooldown_are_serialized(self):
        script = self.root / ".agents/skills/lab-research/scripts/notify.py"
        script.parent.mkdir(parents=True)
        script.touch()
        file = self.folder / "telemetry.jsonl"
        file.write_text(json.dumps({"large": "a"*5_000_000}) + "\n")
        self.cfg["notifications"]["enabled"] = True

        def log(i):
            r.telemetry(self.root, self.cfg, dict(decision="HOLD", reason="CPU", index=i, token="hidden"))

        with patch.object(r.subprocess, "run", side_effect=OSError("no voice")) as speak:
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(log, range(8)))
            self.assertEqual(speak.call_count, 1)
            (self.folder / "resource-alert").unlink()
            with patch.dict(os.environ, LAB_RESEARCH_NOTIFY_MUTE="1"):
                log(8)
            self.assertEqual(speak.call_count, 1)
        self.assertTrue(file.with_suffix(".previous.jsonl").exists())
        rows = [json.loads(line) for line in file.read_text().splitlines()]
        self.assertEqual(sorted(row["index"] for row in rows), list(range(9)))
        self.assertTrue(all("token" not in row for row in rows))
