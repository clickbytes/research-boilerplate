"""Synthetic offline portal fixtures, including hostile record text."""
from pathlib import Path
import sys
import tempfile
import unittest
from html.parser import HTMLParser

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import portal


class DomAudit(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.fragments = []
        self.handlers = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        href = attrs.get("href", "")
        if href.startswith("#"):
            self.fragments.append(href[1:])
        self.handlers.extend((tag, key, value) for key, value in attrs.items() if key.lower().startswith("on"))


class PortalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "downloads").mkdir()
        (self.root / "downloads/paper.html").write_text("local paper", encoding="utf-8")
        self.snapshot = {
            "schema": "researchgraph-publication/1",
            "project": {"title": "Café Field Notes", "subtitle": "Draft · 0.1.0", "lang": "en"},
            "records": {
                "C-0001": {"id": "C-0001", "kind": "claim", "status": "derived",
                           "fields": {"title": "Measured <script>alert(1)</script>", "status": "derived",
                                      "event": "1948", "sources": ["S-0001"]},
                           "sections": {"statement": "Result <img src=x onerror=alert(1)>.",
                                        "evidence": "[source](../sources/S-0001.md)"}},
                "C-0002": {"id": "C-0002", "kind": "claim", "status": "refuted",
                           "fields": {"title": "Overturned", "status": "refuted"}, "sections": {}},
                "Q-0001": {"id": "Q-0001", "kind": "question", "status": "open",
                           "fields": {"title": "What remains?", "status": "open"}, "sections": {}},
                "S-0001": {"id": "S-0001", "kind": "source", "status": "abstract",
                           "fields": {"title": "A source", "reading_level": "abstract"}, "sections": {}},
            },
            "edges": {"C-0001": {"sources": ["S-0001"]}},
            "versions": [("0.1.0", "2026-01-01", ["Initial <release>"])],
            "hypothesis": "A testable hypothesis.",
            "findings": {"title": "Café Field Notes", "claims": [{"id": "C-0001"}], "hypothesis": "A testable hypothesis."},
        }

    def test_build_writes_local_responsive_site_and_record_navigation(self):
        portal.build(self.root, self.snapshot, {"website": {"knowledge_graph": True, "timeline": True}}, ["paper.html"])
        page = (self.root / "index.html").read_text(encoding="utf-8")
        css = (self.root / "portal.css").read_text(encoding="utf-8")
        js = (self.root / "portal.js").read_text(encoding="utf-8")
        self.assertIn('id="C-0001"', page)
        self.assertIn('href="#C-0001"', page)
        self.assertIn("Dependency graph", page)
        self.assertIn("portal.js", page)
        self.assertIn("max-width:680px", "".join(css.split()))
        self.assertIn("createElementNS", js)
        self.assertIn("downloads/paper.html", page)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("https://fonts.googleapis.com", css + page)
        self.assertEqual(page.count('id="timeline"'), 1)
        audit = DomAudit()
        audit.feed(page)
        self.assertEqual(len(audit.ids), len(set(audit.ids)))
        self.assertFalse(audit.handlers)
        self.assertTrue(set(audit.fragments).issubset(set(audit.ids)))

    def test_search_setting_hides_controls(self):
        portal.build(self.root, self.snapshot, {"website": {"search": False}}, [])
        page = (self.root / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('id="record-search"', page)
        self.assertIn("Record search is disabled", page)

    def test_rejects_traversal_or_missing_downloads(self):
        with self.assertRaises(ValueError):
            portal.build(self.root, self.snapshot, {}, ["../secret.txt"])
        with self.assertRaises(ValueError):
            portal.build(self.root, self.snapshot, {}, ["missing.pdf"])

    def test_handles_empty_and_disabled_visuals(self):
        empty = dict(self.snapshot, records={}, edges={}, versions=[], findings={})
        portal.build(self.root, empty, {"website": {"knowledge_graph": False, "timeline": False}}, [])
        page = (self.root / "index.html").read_text(encoding="utf-8")
        self.assertIn("No released versions recorded.", page)
        self.assertIn("Knowledge graph is disabled", page)
        self.assertIn("Timeline is disabled", page)


if __name__ == "__main__":
    unittest.main()
