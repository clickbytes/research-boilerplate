"""First checkout of a GitHub fork, exercised offline against a local Git repository."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import init


class Origin(unittest.TestCase):
    def test_only_the_github_repository_survives(self):
        for remote in ("https://user:secret@github.com/org/paper.git", "git@github.com:org/paper.git",
                       "ssh://git@github.com:22/org/paper", "https://github.com/org/paper/"):
            self.assertEqual(init.github_repo(remote), "org/paper")
        for remote in ("https://github.com.example.com/org/paper", "/tmp/repo", "https://example.com/org/paper"):
            self.assertEqual(init.github_repo(remote), "")


@unittest.skipUnless(init.R.is_template(), "requires the original template")
class Fork(unittest.TestCase):
    def run_in(self, folder, *args, ok=True):
        result = subprocess.run(args, cwd=folder, capture_output=True, encoding="utf-8", errors="replace",
                                env=dict(os.environ, RESEARCH_BRANCH="", PYTHONUTF8="1"))
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout.strip()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        source = Path(tmp.name, "source")
        self.clone = Path(tmp.name, "clone")
        shutil.copytree(init.ROOT, source, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".venv"))
        self.run_in(source, "git", "init", "-q", "-b", "main")
        self.run_in(source, "git", "add", "-A")
        self.run_in(source, "git", "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "template")
        self.run_in(source, "git", "clone", "-q", "--no-hardlinks", str(source), str(self.clone))

    def git(self, *args):
        return self.run_in(self.clone, "git", *args)

    def setup_project(self, *args, ok=True):
        return self.run_in(self.clone, sys.executable, "init.py", *args, ok=ok)

    def read(self, rel):
        return (self.clone / rel).read_text(encoding="utf-8")

    def test_fresh_clone(self):
        template = self.read("README.md")
        self.assertIn("python init.py --fork", template)
        self.assertIn("May I help improve the research format", template)
        self.assertNotIn("research/fork-bootstrap", template)
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.git("remote", "set-url", "origin", "https://github.com/example/My-Study.git")
        self.setup_project()
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.setup_project("--fork")
        import json
        skill = ".agents/skills/lab-research/SKILL.md"
        self.assertIn("research.py handoff", self.read(skill))
        self.assertIn(skill, self.read("AGENTS.md"))
        for action in ("start", "handoff", "discover"):
            output = self.run_in(self.clone, sys.executable, "-X", "utf8", "research.py", action)
            if action == "handoff":
                self.assertTrue(json.loads(output)["data"]["next"]["requires_human"])
        self.assertEqual(self.git("branch", "--show-current"), "version/0.1")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "main"))
        self.assertEqual(self.git("config", "--local", "core.hooksPath"), "tools/hooks")
        self.assertIn('name = "my-study"', self.read("pyproject.toml"))
        self.assertIn('  - name: "example"', self.read("CITATION.cff"))
        self.assertIn("# My-Study\n\nexample\n", self.read("build/paper.md"))
        readme = self.read("README.md")
        for marker in ("--fork", "Newton", "Q-0002", "C-0002", "OWNER/REPOSITORY"):
            self.assertNotIn(marker, readme)
        self.assertIn("May I help improve the research format", readme)
        self.assertIn("docs/upgrade.md", readme)
        for guide in ("WORKFLOW", "RESEARCHGRAPH", "OPTIMIZATION"):
            self.assertIn(f"docs/{guide}.md", readme)
            self.assertTrue((self.clone / f"docs/{guide}.md").is_file())
        ids = {line for line in self.read("IDS.txt").splitlines() if line and not line.startswith("#")}
        self.assertEqual(ids, {"Q-0001", "T-0001", "D-0001"})
        self.assertTrue(self.read("CHANGELOG.md").endswith("## Unreleased\n"))
        self.assertNotIn("example:start", self.read("references.bib"))
        data = json.loads(self.run_in(self.clone, sys.executable, "tools/findings.py"))
        self.assertEqual(data["repository"], "https://github.com/example/My-Study")
        self.assertEqual(data["title"], "My-Study")
        self.assertEqual(data["claims"], [])
        self.assertIsNone(data["released"])
        self.assertIsNone(data["last_iteration"])
        self.assertEqual(self.run_in(self.clone, sys.executable, "tools/release.py", "--decide"), "nothing")
        for command in ("start", "status", "sync", "validate"):
            text = self.run_in(self.clone, sys.executable, "research.py", command)
            self.assertTrue(text)
            self.assertNotIn("Newton", text)
            if command == "start":
                self.assertIn("branch version/0.1", text)
                self.assertIn("version 0.1.0 in progress", text)
                self.assertIn("0 actionable, 2 blocked", text)
                self.assertIn("blocked T-0001 open author", text)
                self.assertIn("blocked Q-0001 proposed author", text)
                self.assertIn("next none", text)
        self.assertIn("version/0.1", self.read("README.md"))
        self.assertNotIn("Recommended next:", self.read("README.md"))
        exact = self.run_in(self.clone, sys.executable, "research.py", "get", "T-0001@status")
        self.assertIn("open", exact)
        self.assertFalse((self.clone / ".researchgraph").exists())
        self.run_in(self.clone, sys.executable, "research.py", "execute", "T-0001", ok=False)
        before = self.git("diff")
        self.setup_project("--fork", ok=False)
        self.setup_project()
        self.assertEqual(self.git("diff"), before)
        self.run_in(self.clone, sys.executable, "build.py", "--check")

    def test_upgrade_named_fork_and_resume_clock_across_processes(self):
        import json
        folder = ".agents/skills/lab-research"
        source = self.git("rev-parse", "HEAD")
        self.git("rm", "-qr", folder)
        self.git("-c", "user.name=test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "simulate earlier template")
        base = self.git("rev-parse", "HEAD")
        self.git("restore", "--source", source, "--", folder)
        self.git("add", folder)
        self.git("-c", "user.name=test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "restore skill upstream")
        update = self.git("rev-parse", "HEAD")
        self.git("switch", "-c", "named-study", base)
        self.git("remote", "set-url", "origin", "https://github.com/example/My-Study.git")
        self.setup_project("--fork", "--name", "Łódź Study")
        hypothesis = self.read("HYPOTHESIS.md")
        def run(*args):
            return self.run_in(self.clone, sys.executable, "-X", "utf8", *args)
        args = ("research.py", "upgrade", "--source", update)
        self.assertIn("session.py", run(*args))
        run(*args, "--apply", "--sha", update)
        self.assertEqual(self.read("HYPOTHESIS.md"), hypothesis)
        helper = folder + "/scripts/session.py"
        run(helper, "start", "--goal", "Łódź", "--minutes", "60", "--task", "review",
            "--next", "Check input", "--now", "2026-01-01T10:00:00Z")
        def resume(time):
            return json.loads(run(helper, "resume", "--now", "2026-01-01T" + time + ":00Z"))
        self.assertEqual(resume("10:35")["remaining_seconds"], 1500)
        (self.clone / "data").mkdir(exist_ok=True)
        (self.clone / "data/change.csv").write_text("new input")
        self.assertTrue(resume("10:36")["stale_inputs"])
        self.assertEqual(resume("11:01")["action"], "handoff")
        self.assertNotIn(".researchgraph", self.git("status", "--porcelain"))

    def test_inherited_branch_and_title_matching_template(self):
        self.git("update-ref", "refs/remotes/origin/version/0.8", "HEAD")
        self.git("remote", "set-url", "origin", "git@github.com:example/research-boilerplate.git")
        self.setup_project("--fork", "--name", 'Research Boilerplate "Q-2026"', "--author", "Żaneta", "--keep-examples")
        self.assertEqual(self.git("branch", "--show-current"), "version/0.9")
        self.assertIn("introduced: 0.9.0", self.read("questions/Q-0001.md"))
        self.assertIn("raised: 0.9.0", self.read("tasks/T-0001.md"))
        self.assertIn('title: "Research Boilerplate \\"Q-2026\\""', self.read("CITATION.cff"))
        self.assertIn("Żaneta", self.read("build/paper.md"))
        self.assertTrue((self.clone / "claims/C-0001.md").exists())
        self.assertIn("version/0.9", self.read("README.md"))
        self.run_in(self.clone, sys.executable, "-m", "unittest", "tests.test_check")
        self.setup_project("--fork", ok=False)
        self.run_in(self.clone, sys.executable, "tools/release.py", "--close", ok=False)

    def test_invalid_origin_and_local_changes_leave_the_clone_intact(self):
        self.setup_project("--fork", ok=False)
        self.git("remote", "set-url", "origin", init.R.repo_url() + ".git")
        self.setup_project("--fork", ok=False)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.git("remote", "set-url", "origin", "https://github.com/owner/project.git")
        (self.clone / "analysis/example_estimate.py").write_text("# local work\n", encoding="utf-8")
        before = self.git("diff")
        self.setup_project("--fork", ok=False)
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.assertEqual(self.git("diff"), before)
