"""Offline fixtures for reviewed local framework upgrades."""

import subprocess
import tempfile
from pathlib import Path
import unittest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import upgrade


class Upgrade(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name, "project")
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("tools/core.py", "one\nseparator\nstay\n")
        self.write("claims/C-0001.md", "research\n")
        self.write("README.md", "Study title\n")
        self.commit("base")
        self.base = self.git("rev-parse", "HEAD")
        self.addCleanup(setattr, upgrade, "ROOT", upgrade.ROOT)
        upgrade.ROOT = self.root

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def commit(self, msg):
        self.git("add", "-A")
        self.git("-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-qm", msg)

    def test_only_the_framework_research_skill_travels_to_the_project(self):
        skill = ".agents/skills/lab-research/SKILL.md"
        other = ".agents/skills/unrelated/SKILL.md"
        self.write(skill, "research workflow\n")
        self.write(other, "unrelated workflow\n")
        self.commit("add skills")
        source = self.git("rev-parse", "HEAD")
        self.git("switch", "--detach", self.base)
        preview = upgrade.run(["upgrade", "--source", source])
        self.assertEqual(preview["updates"], [skill])
        self.assertFalse((self.root / skill).exists())
        upgrade.run(["upgrade", "--source", source, "--apply", "--sha", source])
        self.assertEqual((self.root / skill).read_text(), "research workflow\n")
        self.assertFalse((self.root / other).exists())

    def test_skill_conflict_and_failed_write_leave_named_project_intact(self):
        from unittest.mock import patch
        skill = ".agents/skills/lab-research/SKILL.md"
        self.write(skill, "upstream\n")
        self.write("tools/new.py", "new tool\n")
        self.commit("ship skill")
        source = self.git("rev-parse", "HEAD")
        self.git("switch", "--detach", self.base)
        self.write(skill, "local\n")
        args = ["upgrade", "--source", source, "--apply", "--sha", source]
        with self.assertRaisesRegex(ValueError, "conflict"):
            upgrade.run(args)
        self.assertEqual((self.root / skill).read_text(), "local\n")
        (self.root / skill).unlink()
        write = Path.write_bytes
        def fail_second(path, data):
            if path.name == "new.py":
                raise OSError("synthetic write failure")
            return write(path, data)
        with patch.object(Path, "write_bytes", fail_second), self.assertRaises(OSError):
            upgrade.run(args)
        self.assertFalse((self.root / skill).exists())
        self.assertEqual((self.root / "README.md").read_text(), "Study title\n")

    def source_change(self):
        self.write("tools/core.py", "ONE\nseparator\nstay\n")
        self.write("tools/new.py", "new framework file\n")
        self.commit("framework update")
        source = self.git("rev-parse", "HEAD")
        self.git("switch", "--detach", self.base)
        return source

    def test_preview_then_apply_requires_reviewed_sha_and_preserves_project_data(self):
        source = self.source_change()
        preview = upgrade.run(["upgrade", "--source", source])
        self.assertEqual(preview["mode"], "preview")
        self.assertEqual(preview["updates"], ["tools/core.py", "tools/new.py"])
        self.assertEqual((self.root / "tools/core.py").read_text(), "one\nseparator\nstay\n")
        with self.assertRaisesRegex(ValueError, "reviewed full"):
            upgrade.run(["upgrade", "--source", source, "--apply"])
        applied = upgrade.run(["upgrade", "--source", source, "--apply", "--sha", source])
        self.assertEqual(applied["mode"], "apply")
        self.assertEqual((self.root / "tools/core.py").read_text(), "ONE\nseparator\nstay\n")
        self.assertEqual((self.root / "tools/new.py").read_text(), "new framework file\n")
        self.assertEqual((self.root / "claims/C-0001.md").read_text(), "research\n")
        self.assertEqual((self.root / "README.md").read_text(), "Study title\n")

    def test_three_way_merge_and_conflict(self):
        source = self.source_change()
        self.write("tools/core.py", "one\nseparator\nfork line\n")
        upgrade.run(["upgrade", "--source", source, "--apply", "--sha", source])
        self.assertEqual((self.root / "tools/core.py").read_text(), "ONE\nseparator\nfork line\n")
        self.write("tools/core.py", "local\nseparator\nstay\n")
        preview = upgrade.run(["upgrade", "--source", source])
        self.assertEqual(preview["conflicts"], ["tools/core.py"])
        with self.assertRaisesRegex(ValueError, "conflicts"):
            upgrade.run(["upgrade", "--source", source, "--apply", "--sha", source])
        self.assertTrue((self.root / "tools/core.py").read_text().startswith("local"))

    def test_repeat_upgrade_uses_previous_source_as_base(self):
        first = self.source_change()
        self.git("switch", "--detach", first)
        self.write("tools/new.py", "second\n")
        self.commit("upstream second")
        second = self.git("rev-parse", "HEAD")
        self.git("switch", "--detach", self.base)
        upgrade.run(["upgrade", "--source", first, "--apply", "--sha", first])
        self.write("tools/core.py", "custom\n")
        self.commit("integrated first and added local edits")
        upgrade.run(["upgrade", "--source", second, "--base", first, "--apply", "--sha", second])
        self.assertEqual((self.root / "tools/core.py").read_text(), "custom\n")
        self.assertEqual((self.root / "tools/new.py").read_text(), "second\n")

    def test_windows_guidance_and_sha(self):
        self.write("AGENTS.md", "rules\n")
        self.write("tools/core.py", "ONE\nseparator\nstay\n")
        self.commit("guidance")
        source = self.git("rev-parse", "HEAD")
        self.git("switch", "--detach", self.base)
        self.write("tools/core.py", "one\r\nseparator\r\nstay\r\n")
        with self.assertRaisesRegex(ValueError, "no longer matches"):
            upgrade.run(["upgrade", "--source", source, "--apply", "--sha", self.base])
        upgrade.run(["upgrade", "--source", source, "--apply", "--sha", source])
        self.assertTrue((self.root / "AGENTS.md").exists())
        self.assertIn(b"ONE\r\n", (self.root / "tools/core.py").read_bytes())

    def test_existing_project_does_not_regain_template_instructions(self):
        template = b"# Sample\n\n<!-- fork:start -->\nSet up\n<!-- fork:end -->\nNew guide\n"
        named = b"# My study\n\nOld guide\n"
        self.assertEqual(upgrade._named_readme(template, named), b"# My study\n\nNew guide\n")
        self.assertEqual(upgrade._named_readme(template, template), template)
