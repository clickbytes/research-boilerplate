"""Configuration cannot silently opt a fork into a deployment."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import settings


class Settings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_existing_fork_defaults(self):
        cfg = settings.load(self.root)
        self.assertFalse(cfg["website"]["enabled"])
        self.assertFalse(cfg["publication"]["zenodo"])
        self.assertIn("docx", cfg["export"]["formats"])
        cfg["export"]["formats"].clear()
        self.assertIn("pdf", settings.load(self.root)["export"]["formats"])

    def test_portable_parser(self):
        text = '[project]\ntitle = "Data #1" # retained\n[export]\nformats = ["md", "html"]\nmath = false'
        (self.root / "research.toml").write_text(text, encoding="utf-8")
        cfg = settings.load(self.root)
        self.assertEqual(cfg["project"]["title"], "Data #1")
        self.assertEqual(cfg["export"]["formats"], settings._portable(text)["export"]["formats"])
        self.assertFalse(cfg["export"]["math"])
        with self.assertRaises(ValueError):
            settings._portable(text + "\nmath = true")

    def test_reject_ambiguous_values(self):
        for text in ('[website]\nenabled="false"', '[export]\nformats=["other"]', '[export]\nformats=[]',
                     '[publication]\nrequire_author_approval=false', '[project]\nlanguage="../private"',
                     '[project]\norcid="0000-0000-0000-0000"', '[wrong]\nenabled=true'):
            with self.subTest(text=text):
                (self.root / "research.toml").write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "research.toml"):
                    settings.load(self.root)
