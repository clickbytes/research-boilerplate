"""Exercise resource receipts via both real offline verification paths."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools import resource_policy as policy, resources, verification
from tools.resource_receipt import THREAD_KEYS


class ResourceReceiptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        env = patch.dict(os.environ, RESEARCHGRAPH_HOME=str(home / "ledger"))
        env.start()
        self.addCleanup(env.stop)
        self.root = home / "study"
        self.root.mkdir()

    def configure(self, enforcement="soft", threads="1"):
        cfg = policy.profile("balanced")
        cfg["cpu"]["limit"] = threads
        cfg["memory"]["limit"] = "256MB"
        cfg["execution"].update(adaptive=False, max_workers=1, enforcement=enforcement)
        path = policy.path(self.root)
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(cfg), encoding="utf-8")

    def command(self, code, env=None, timeout=30):
        item = {"trusted": True, "command": [sys.executable, "-c", code], "env": env or {}}
        spec = {"schema": "research-reproduction/1", "commands": [item]}
        (self.root / "reproduction.json").write_text(json.dumps(spec), encoding="utf-8")
        return verification.reproduce(self.root, timeout=timeout)["commands"][0]

    def evidence(self, statement="self.assertTrue(True)", timeout=30):
        (self.root / "reproduction.json").unlink(missing_ok=True)
        claims = self.root / "claims"
        claims.mkdir(exist_ok=True)
        (claims / "C-0001.md").write_text(
            "---\nid: C-0001\nkind: claim\nevidence: [tests/test_probe.py::test_probe]\n---\n")
        tests = self.root / "tests"
        tests.mkdir(exist_ok=True)
        (tests / "__init__.py").touch()
        (tests / "test_probe.py").write_text(
            "import unittest, time\nclass Probe(unittest.TestCase):\n    def test_probe(self):\n        "
            + statement + "\n")
        return verification.reproduce(self.root, timeout=timeout)["tests"][0]

    def test_environment_matches_observed_threads_and_redacts_other_values(self):
        self.configure()
        code = "import os,json; print(json.dumps({k:os.environ[k] for k in %r}))" % (THREAD_KEYS,)
        report = self.command(code, {"OMP_NUM_THREADS": "1", "PRIVATE_TOKEN": "private-value"})
        self.assertTrue(report["ok"], report)
        receipt = report["resources"]
        self.assertEqual(receipt["source"], "project")
        self.assertEqual(receipt["declared_threads"], {"OMP_NUM_THREADS": "1"})
        expected = dict.fromkeys(THREAD_KEYS, "1")
        self.assertEqual(json.loads(report["stdout"]), expected)
        self.assertEqual(receipt["effective_threads"], expected)
        self.assertEqual(report["environment"], expected)
        self.assertEqual(receipt["bytes_per_worker"], 256 * 1024**2)
        self.assertGreater(receipt["cpu_per_worker"], 0)
        self.assertTrue(receipt["backend"])
        self.assertNotIn("private-value", json.dumps(report))

    def test_policy_change_rechecks_each_explicit_thread_setting_before_launch(self):
        observed = self.command("import os;print(os.getenv('OMP_NUM_THREADS'))", {"OMP_NUM_THREADS": "8"})
        self.assertEqual(observed["stdout"].strip(), "8")
        self.assertEqual(observed["resources"]["source"], "unmanaged")
        self.configure()
        marker = self.root / "launched"
        for key in THREAD_KEYS:
            with self.subTest(key=key):
                report = self.command("open(%r, 'w').close()" % str(marker), {key: "8"})
                self.assertFalse(report["ok"])
                self.assertEqual(report["resources"]["outcome"], "thread_conflict", report)
                self.assertEqual(report["resources"]["declared_threads"], {key: "8"})
                self.assertFalse(report["environment"])
                self.assertFalse(marker.exists())

    def test_host_budget_admits_neither_path_and_reset_is_explicit(self):
        with policy.ledger() as db:
            db.execute("INSERT INTO budget VALUES ('0.01', '100%')")
        for report in (self.command("print('executed')"), self.evidence()):
            self.assertFalse(report["ok"])
            self.assertEqual(report["resources"]["source"], "host")
            self.assertEqual(report["resources"]["outcome"], "hold", report)
        policy.reset_host()
        report = self.evidence()
        self.assertTrue(report["ok"], report)
        self.assertFalse(report["resources"]["managed"])

    def test_timeout_and_memory_failure_are_distinct_from_command_failure(self):
        self.configure()
        for report in (self.command("import time;time.sleep(10)", timeout=.15),
                       self.evidence("time.sleep(10)", timeout=.15)):
            self.assertFalse(report["ok"])
            self.assertEqual(report["resources"]["outcome"], "timeout", report)
        for report in (self.command("raise MemoryError"), self.evidence("raise MemoryError")):
            self.assertFalse(report["ok"])
            self.assertEqual(report["resources"]["outcome"], "memory_failure", report)
        for report in (self.command("raise AssertionError"), self.evidence("self.fail()")):
            self.assertEqual(report["resources"]["outcome"], "command_failed", report)

    def test_backend_unavailable_in_both_paths(self):
        self.configure("hard")
        with patch.object(resources.backend, "backend", side_effect=ValueError("not supported")):
            for report in (self.command("print(1)"), self.evidence()):
                self.assertFalse(report["ok"])
                self.assertEqual(report["resources"]["outcome"], "backend_unavailable", report)

    def test_receipt_marks_report_truncation(self):
        report = self.command("print('x'*5000)")
        self.assertTrue(report["ok"], report)
        self.assertEqual(len(report["stdout"]), 4000)
        self.assertTrue(report["resources"]["output_truncated"])

    def test_platform_specific_configuration(self):
        if sys.platform.startswith("linux"):
            self.configure("hard")
            with patch.dict(os.environ, RESEARCHGRAPH_CGROUP=""):
                report = self.command("print('must not launch')")
            self.assertFalse(report["ok"], report)
            self.assertEqual(report["resources"]["outcome"], "backend_unavailable", report)
            self.assertEqual(report["environment"], {})
        elif os.name == "nt":
            report = self.command("import os;print(os.getenv('OMP_NUM_THREADS'))", {"omp_num_threads": "3"})
            self.assertEqual(report["stdout"].strip(), "3")
            self.assertEqual(report["environment"]["OMP_NUM_THREADS"], "3")
            self.configure()
            report = self.command("print('must not launch')", {"omp_num_threads": "3"})
            self.assertEqual(report["resources"]["outcome"], "thread_conflict", report)
        else:
            self.skipTest("platform-specific tests cover Linux and Windows")
