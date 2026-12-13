"""Offline release checks, translation gates, and a simulated private archive upload."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import deposit
import editions
import package
import readers
import settings


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.info = {"title": "Synthetic", "version": "0.1.0", "author": "A. Writer",
                     "subtitle": "Draft", "lang": "en", "revision": "abc", "released": False,
                     "orcid": "", "doi": "", "dirty": False}

    def test_digest_checks_cover_added_missing_and_changed_files(self):
        page = self.root / "paper.md"
        page.write_bytes(b"first")
        package.seal(self.root)
        package.verify(self.root)
        page.write_bytes(b"second")
        with self.assertRaises(ValueError):
            package.verify(self.root)
        page.unlink()
        with self.assertRaises(ValueError):
            package.verify(self.root)
        page.write_bytes(b"first")
        (self.root / "extra").write_bytes(b"unexpected")
        with self.assertRaises(ValueError):
            package.verify(self.root)

    def test_no_deployment_of_a_template_or_draft(self):
        config = settings.load(self.root)
        with self.assertRaisesRegex(ValueError, "clean"):
            package.allow_publication(config, self.info, "release")
        self.info["released"] = True
        with patch.object(package.R, "is_template", return_value=False):
            with self.assertRaisesRegex(ValueError, "disabled"):
                package.allow_publication(config, self.info, "pages")
            config["website"]["enabled"] = True
            package.allow_publication(config, self.info, "pages")
            config["publication"]["github_releases"] = False
            with self.assertRaisesRegex(ValueError, "disabled"):
                package.allow_publication(config, self.info, "release")

    def test_archive_has_local_metadata_and_upload_stops_at_draft(self):
        docs = self.root / "documents"
        docs.mkdir()
        (docs / "LICENSE").write_text("Example", encoding="utf-8")
        package.crate(docs, self.info)
        package.seal(docs)
        archive = self.root / "research-crate.zip"
        package.archive(docs, archive)
        with ZipFile(archive) as z:
            self.assertIn("SHA256SUMS", z.namelist())
            metadata = z.read("ro-crate-metadata.json")
            self.assertEqual(json.loads(metadata)["@graph"][1]["name"], "Synthetic")
        (self.root / "ro-crate-metadata.json").write_bytes(metadata)
        package.seal(self.root)
        calls = []

        def send(url, token, method, data):
            calls.append((method, url))
            return {"id": 789, "links": {"bucket": "https://sandbox.zenodo.org/api/files/abcd-1234"}}

        self.assertEqual(deposit.create_draft(self.root, self.info, "fixture", send=send), "789")
        self.assertEqual([x[0] for x in calls], ["POST", "PUT", "PUT"])
        self.assertFalse(any("/publish" in url for _, url in calls))
        with self.assertRaisesRegex(ValueError, "unexpected upload"):
            deposit.create_draft(self.root, self.info, "fixture", send=lambda *a: {
                "id": 123, "links": {"bucket": "https://example.invalid/upload"}})

    def test_translation_tracks_source_and_reviewed_text(self):
        with patch.object(readers.R, "ROOT", str(self.root)), patch.object(readers, "source", return_value="# Note\nC-0001") as source:
            self.assertEqual(readers.translation("pl", "start"), "untranslated")
            draft = self.root / "translations/pl/paper.md"
            draft.write_text("# Opis\nC-0002", encoding="utf-8")
            with self.assertRaises(ValueError):
                readers.translation("pl", "approve", "Reviewer")
            draft.write_text("# Opis\nC-0001", encoding="utf-8")
            self.assertEqual(readers.translation("pl", "approve", "Reviewer"), "approved")
            (self.root / "research.toml").write_text('[export]\nformats = ["epub", "jats"]\n', encoding="utf-8")
            with patch.object(editions, "metadata", return_value=self.info.copy()), \
                    patch.object(editions, "compile_to", side_effect=lambda folder, *a, **k: folder.mkdir()) as export:
                readers.translation("pl", "export")
                self.assertEqual(export.call_args.args[1], ["md", "epub", "jats"])
            draft.write_text("# Zmiana\nC-0001", encoding="utf-8")
            self.assertEqual(readers.translation("pl", "status"), "pending")
            source.return_value = "# Another edition\nC-0001"
            self.assertEqual(readers.translation("pl", "status"), "stale")
            with self.assertRaises(ValueError):
                readers.translation("pl", "export")

            self.assertEqual(readers.translation("pl", "refresh"), "pending")
            self.assertEqual(draft.read_text(encoding="utf-8"), "# Zmiana\nC-0001")
            self.assertFalse((draft.parent / "review.json").exists())
            saved = next((draft.parent / "history").iterdir())
            self.assertTrue((saved / "review.json").is_file())
            self.assertNotEqual((saved / "original.md").read_text(encoding="utf-8"), source.return_value)
            self.assertEqual(readers.translation("pl", "approve", "Reviewer"), "approved")

    def test_audiences_retain_all_claim_statuses(self):
        views = readers.audiences()
        for rec in readers.R.load_all().values():
            if rec["kind"] == "claim":
                self.assertIn(rec["id"] + " · " + readers.R.record_status(rec), views["evidence"])
        self.assertEqual(views["paper"], readers.source())
