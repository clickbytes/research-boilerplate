"""Resource management uses disposable per-user and checkout directories."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from tools import resource_policy as policy, resources as r, verification

HOST = dict(cores=8, ram_total=8*1024**3, cpu_percent=10, ram_available=6*1024**3)


class ResourceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, RESEARCHGRAPH_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.cfg = policy.profile("balanced")
        self.cfg["execution"].update(enforcement="soft", adaptive=False, max_workers=1)
        self.cfg["cpu"].update(limit="0.5", sample_interval_sec=.15)
        self.cfg["memory"]["limit"] = "256MB"
        policy.path(self.root).parent.mkdir()
        self.save()

    def save(self):
        policy.path(self.root).write_text(json.dumps(self.cfg))

    def test_units(self):
        self.assertEqual(policy.amount("1.5", 8), 1.5)
        self.assertEqual(policy.amount("25%", 8), 2)
        self.assertEqual(policy.amount("1GB", 2**31, True), 2**30)
        for v in ("-1", "101%", "0", "nan", True, "1MB"):
            with self.assertRaises(ValueError):
                policy.amount(v, 8)

    def test_host_and_project(self):
        with policy.ledger() as db:
            db.execute("INSERT INTO budget VALUES ('0.75','100%')")
            self.assertIn("token", policy.decide(db, self.root, self.cfg, HOST, True))
            self.assertEqual(policy.decide(db, self.root, self.cfg, HOST)["reason"], "project budget")
            self.assertEqual(policy.decide(db, self.root/"second", self.cfg, HOST)["reason"], "host budget")
            db.execute("DELETE FROM jobs")
        with policy.ledger() as db:
            self.cfg["execution"]["adaptive"] = True
            for key, value in (("ram_available", 0), ("cpu_percent", 99)):
                self.assertEqual(policy.decide(db, self.root, self.cfg, {**HOST, key:value})["decision"], "HOLD")
            self.assertEqual(policy.decide(db, self.root, self.cfg, HOST)["decision"], "RUN")

    def test_settings(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(r.main(["profile", "quiet"], self.root), 0)
            self.assertEqual(r.main(["set", "--cpu", "10%", "--workers", "2"], self.root), 0)
        cfg = policy.read(self.root)
        self.assertEqual(cfg["execution"]["max_workers"], 2)
        self.assertEqual(cfg["cpu"]["limit"], "10%")

    def test_reproduction_and_timeout(self):
        cmd = [sys.executable, "-c", "import time,os;time.sleep(.4);print(os.getenv('OMP_NUM_THREADS'))"]
        item = {"trusted": True, "command":cmd}
        result = verification._run_command(self.root, item, 45)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["stdout"].strip(), "1")
        self.assertFalse(verification._run_command(self.root, item, .05)["ok"])
        self.assertEqual(r.status(self.root, self.cfg)["workers"], 0)
        self.assertGreater(len((policy.path(self.root).parent/"telemetry.jsonl").read_text().splitlines()), 2)

    def test_fail_closed(self):
        self.cfg["execution"]["enforcement"] = "hard"
        self.save()
        def fail(proc):
            raise OSError("denied")
        with patch.object(r.backend, "backend", return_value=lambda *a:r.nullcontext(fail)):
            with self.assertRaises(OSError):
                r.experiment(self.root, [sys.executable, "-c", "open('escaped','w')"], cwd=self.root)
        self.assertFalse((self.root/"escaped").exists())
        self.assertEqual(r.status(self.root, self.cfg)["workers"], 0)

    @unittest.skipUnless(os.name == "nt" or os.getenv("RESEARCHGRAPH_CGROUP"), "needs Job Objects or delegated cgroup")
    def test_real_hard_tree(self):
        self.cfg["execution"]["enforcement"] = "hard"
        self.save()
        p = r.experiment(self.root, [sys.executable, "-c", "import time;time.sleep(.3);print(42)"],
                         capture_output=True, text=True, timeout=45)
        self.assertEqual(p.stdout.strip(), "42", p.stderr)
        with self.assertRaises(subprocess.TimeoutExpired):
            r.experiment(self.root, [sys.executable, "-c", "import time;time.sleep(10)"], timeout=.3)
        self.assertEqual(r.status(self.root, self.cfg)["workers"], 0)
