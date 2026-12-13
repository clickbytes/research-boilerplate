"""Synthetic offline fixtures for bibliography conversions and staging."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import bibliography as B


class BibliographyTests(unittest.TestCase):
    def test_bibtex_and_csl_roundtrip_keeps_citation_fields(self):
        source = """@article{sample, author={Doe, Jane and Roe, John}, title={A title}, journal={Journal}, year={2020}, pages={2--8}, doi={10.1234/abc}}"""
        item = B.parse_bibtex(source)[0]
        self.assertEqual(item["author"][0], {"family": "Doe", "given": "Jane"})
        self.assertEqual(item["issued"], {"date-parts": [[2020]]})
        again = B.parse_bibtex(B.to_bibtex([item]))[0]
        self.assertEqual(again["DOI"], "10.1234/abc")
        self.assertEqual(again["page"], "2--8")

    def test_csl_and_ris_import(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "items.ris"
            path.write_text("TY  - JOUR\nID  - local-1\nTI  - Study\nAU  - Doe, Jane\nPY  - 2021\nDO  - 10.1/x\nER  -\n", encoding="utf-8")
            row = B.read_items(path)[0]
            self.assertEqual(row["title"], "Study")
            self.assertEqual(row["DOI"], "10.1/x")
            csl = Path(folder) / "items.json"
            csl.write_text(json.dumps({"items": [row]}), encoding="utf-8")
            self.assertEqual(B.read_items(csl)[0]["id"], "local-1")

    def test_duplicates_and_reading_level_are_review_labels_only(self):
        old = {"id": "x", "title": "Same", "DOI": "10.1/x"}
        row = B.review([{"id": "new", "title": "Copy", "DOI": "10.1/x"}], existing=[old])[0]
        self.assertEqual(row["duplicate_of"], old)
        self.assertEqual(row["metadata"]["reading_level"], "not read")
        self.assertEqual(row["retraction"]["status"], "not checked")

    def test_optional_remote_crossref_is_mockable(self):
        with patch.object(B, "lookup_doi", return_value={"title": ["Fetched"], "relation": {"is-retracted-by": [{"id": "x"}]}}):
            row = B.review([{"title": "Local", "DOI": "10.1/x"}], existing=[], remote=True)[0]
        self.assertEqual(row["metadata"]["lookup"]["title"], "Fetched")
        self.assertEqual(row["retraction"]["status"], "metadata signal only")

    def test_project_export_helper(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "references.bib"
            path.write_text("@book{sample, title={Synthetic fixture}}", encoding="utf-8")
            self.assertEqual(B.export_csl(path)[0]["id"], "sample")
            path.write_text("https://doi.org/10.1234/abc\n10.1234/a-bc\n10.1234/ABC", encoding="utf-8")
            rows = B.review(B.read_items(path, "doi"), existing=[])
            self.assertIsNone(rows[0]["duplicate_of"])
            self.assertIsNone(rows[1]["duplicate_of"])
            self.assertEqual(rows[2]["duplicate_of"], rows[0]["item"])


if __name__ == "__main__":
    unittest.main()
