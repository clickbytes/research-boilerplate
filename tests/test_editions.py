"""The offline test suite does not require the optional conversion stack."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import editions
import settings


class Editions(unittest.TestCase):
    def test_exact_paper_and_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            cfg = settings.load()
            info = editions.compile_to(target, ["md", "json", "bibtex", "csl"], cfg)
            self.assertEqual((target / "paper.md").read_text(encoding="utf-8"),
                             editions.R.read_text(editions.R.path("build", "paper.md")))
            payload = json.loads((target / "research.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["project"], info)
            self.assertEqual(set(payload["records"]), set(editions.R.load_all()))
            self.assertIsInstance(json.loads((target / "references.json").read_text(encoding="utf-8")), list)

    def test_unsafe_resources_are_rejected(self):
        for url in ("file:///etc/hosts", "../../outside", "https://example.invalid/x.png", "../CITATION.cff"):
            item = {"t": "Image", "c": [[], [], [url, ""]]}
            with self.subTest(url=url), self.assertRaises(ValueError):
                editions._links(item, "HEAD", set())

    def test_failed_build_preserves_previous_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "dist/exports/paper.md"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"old")
            with patch.object(editions.R, "ROOT", tmp), patch.object(editions, "checked"), \
                    patch.object(editions, "compile_to", side_effect=ValueError("broken")), \
                    self.assertRaisesRegex(ValueError, "broken"):
                editions.export(["md"], settings.load())
            self.assertEqual(target.read_bytes(), b"old")

    def test_word_contents_links_do_not_need_a_field_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "unwritten.docx"
            ast = {"blocks": [{"t": "Header", "c": [2, ["example", [], []], [{"t": "Str", "c": "Example"}]]}]}
            with patch.object(editions, "pandoc", return_value="pandoc"), \
                    patch.object(editions, "run") as run, self.assertRaisesRegex(ValueError, "empty docx"):
                editions._convert("docx", json.dumps(ast).encode(), dest, settings.DEFAULTS["export"], "")
            self.assertIn(b"#example", run.call_args.kwargs["data"])
