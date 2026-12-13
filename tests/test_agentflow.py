"""Exercise checkout-bound host operations without contacting a model."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import agentflow as A
import benchmark


class HostWorkflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enter = patch.object(A.R, "ROOT", str(self.root))
        self.enter.start()
        self.addCleanup(self.enter.stop)
        self.task = self.root / "tasks/T-0001.md"
        self.task.parent.mkdir()
        self.task.write_text("---\nid: T-0001\nkind: task\ntitle: Synthetic\nsort: work\n"
                             "needs: [data]\nstatus: open\n---\n\n## The item\n" + "ą" * 1500, encoding="utf-8")
        (self.root / "build.py").write_text("raise SystemExit(0)", encoding="utf-8")

    def test_resume_after_edits_and_recheck(self):
        self.assertEqual(A.run(["next"])["id"], "T-0001")
        packet = A.run(["packet", "T-0001", "--max-bytes", "900"])
        self.assertTrue(packet["truncated"])
        self.assertLessEqual(len(json.dumps(packet, ensure_ascii=False).encode()), 900)
        A.run(["execute", "T-0001"])
        with self.assertRaises(ValueError):
            A.run(["execute", "T-0001"])
        A.run(["record", "T-0001", "--status", "review", "--failed", "No comparable passage"])
        A.run(["verify", "T-0001"])
        self.task.write_bytes(self.task.read_bytes() + b"\n")
        self.assertTrue(A.run(["handoff", "T-0001"])["stale"])
        with self.assertRaises(ValueError):
            A.run(["finish", "T-0001"])
        A.run(["verify", "T-0001"])
        self.assertEqual(A.run(["finish", "T-0001"])["status"], "complete")
        self.assertIn(b"status: open", self.task.read_bytes())

    def test_verified_work_becomes_stale_when_data_changes(self):
        for folder in ("analysis/results", "fixtures", "data"):
            (self.root / folder).mkdir(parents=True)
        spec = {"commands": [{"inputs": ["fixtures/source.bin"], "outputs": ["fixtures/plot.png"]}]}
        (self.root / "reproduction.json").write_text(json.dumps(spec), encoding="utf-8")
        A.run(["record", "T-0001", "--status", "review", "--decision", "Checked fixture"])
        for rel in ("analysis/results/table.csv", "data/input.json", "fixtures/source.bin", "fixtures/plot.png"):
            with self.subTest(path=rel):
                file = self.root / rel
                file.write_bytes(b"first")
                A.run(["verify", "T-0001"])
                file.write_bytes(b"other")
                self.assertTrue(A.run(["handoff", "T-0001"])["stale"])
                with self.assertRaisesRegex(ValueError, "verify"):
                    A.run(["finish", "T-0001"])
        spec["commands"][0]["inputs"] = ["../outside"]
        (self.root / "reproduction.json").write_text(json.dumps(spec), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unsafe"):
            A.run(["handoff", "T-0001"])

    def test_blocked_task_cannot_be_executed(self):
        self.task.write_bytes(self.task.read_bytes().replace(b"sort: work", b"sort: decide"))
        self.assertTrue(A.run(["next"])["requires_human"])
        with self.assertRaises(ValueError):
            A.run(["execute", "T-0001"])

    def test_real_git_prediction_and_ordered_iteration(self):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

        git("init", "-q", "-b", "version/0.1")
        file = self.root / "iterations/I-0001.md"
        file.parent.mkdir()
        base = ("---\nid: I-0001\nkind: iteration\nversion: 0.1\nquestion: Q-0001\nstatus: running\n"
                "---\n\n## Prediction, written before the result\n\nexpect A\n\n## Method\n\ncompare\n\n## Result\n")
        file.write_text(base, encoding="utf-8")
        git("add", "iterations")
        git("-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-qm", "prediction")
        sha = git("rev-parse", "HEAD")

        def advance(*options):
            return A.run(["iterate", "I-0001", *options])

        with patch.dict(os.environ, RESEARCH_BRANCH="version/0.1"):
            with self.assertRaises(ValueError):
                advance("compute")
            with self.assertRaises(ValueError):
                advance("prediction", "0000000")
            advance("prediction", sha)
            file.write_text(base.replace("expect A", "expect B") + "B", encoding="utf-8")
            with self.assertRaises(ValueError):
                advance("compute")
            file.write_text(base.replace("running", "closed") + "B", encoding="utf-8")
            advance("compute")
            with self.assertRaises(ValueError):
                advance("review", "Reader", "ok")
            advance("validate")
            advance("review", "Reader", "Comparison checked")
            self.assertEqual(advance("close")["phase"], "author")
            self.assertEqual(git("rev-parse", "HEAD"), sha)


class AgentInterface(unittest.TestCase):
    def response(self, *args, ok=True):
        root = Path(__file__).resolve().parents[1]
        proc = subprocess.run([sys.executable, "research.py", "--json", *args], cwd=root,
                              capture_output=True, encoding="utf-8")
        reply = json.loads(proc.stdout)
        self.assertEqual(proc.returncode == 0, ok, reply)
        self.assertEqual(reply["ok"], ok)
        self.assertEqual(reply["schema"], "researchgraph-agent/1")
        return reply["data"]

    def test_discovery_and_compatibility(self):
        self.assertIn("next", self.response("discover")["commands"]["resume"])
        self.assertIn("passages", self.response("start"))
        self.assertIn("text", self.response("stat"))
        self.response("packet", "T-INVALID", ok=False)
        self.response("export", "unknown", ok=False)
        self.response("delegate", "settle", "{}", ok=False)

    def test_diagnostics_and_repairs_are_explicit(self):
        import diagnostics
        with patch.object(diagnostics, "call", return_value=(True, str(A.R.ROOT))) as call:
            diagnostics.doctor()
            self.assertFalse(any(args.args[0][-1] == "build.py" for args in call.call_args_list))
            diagnostics.doctor(True)
            self.assertTrue(any(args.args[0][-1] == "build.py" for args in call.call_args_list))

    def test_every_listed_operation_has_examples_and_a_guide(self):
        import assistant_cli
        for group in assistant_cli.catalog().values():
            for name in group.split():
                item = assistant_cli.discover([name])
                self.assertTrue(item["examples"])
                self.assertTrue((Path(A.R.ROOT) / item["guide"]).is_file())

    def test_compare_does_not_invent_usage(self):
        result = benchmark.compare([{"model": "a", "answers": {"scope": "no"}},
                                    {"model": "b", "cost_usd": 0.1, "tokens": 7}])["models"]
        self.assertEqual(result["a"]["correct"], 1)
        self.assertIsNone(result["a"]["cost_usd"])
        self.assertEqual(result["b"]["accuracy"], 0)
        self.assertEqual(result["b"]["tokens"], 7)
        with self.assertRaises(ValueError):
            benchmark.compare([{"model": "c", "cost_usd": -1}])
