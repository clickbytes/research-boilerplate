"""Exact addresses must not turn into broad keyword searches."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import query
import records as R
import protocol


class Discovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        override = patch.object(R, "ROOT", str(root))
        override.start()
        self.addCleanup(override.stop)
        (root / "claims").mkdir()
        (root / "proofs").mkdir()
        (root / "proofs/layers.md").write_text("## Thickness\nTwo coats.", encoding="utf-8")
        for number, title in enumerate(("Varnish durability", "Does the fabric stretch?",
                                        "Would the dye fade?", "Missing status for 4012 and 9999"), 4012):
            ident = f"C-{number}"
            text = f"---\nid: {ident}\nkind: claim\ntitle: {title}\nstatus: open\n"
            if number == 4012:
                text += ("proof: proofs/layers.md\n---\n## Statement {#coating}\nSurface cracks.\n"
                         "## Evidence\n[Proof](../proofs/layers.md#thickness)\n")
            else:
                text += "---\n## Statement\nCoating thickness.\n"
            (root / "claims" / f"{ident}.md").write_text(text, encoding="utf-8")

    def find(self, term):
        return list(json.loads(query.execute("find", [term, "--json"]))["passages"])

    def test_exact_address_has_one_result(self):
        for address in ("C-4012", "C-4012#statement", "C-4012#coating", "C-4012@status",
                        "proofs/layers.md#thickness"):
            with self.subTest(address=address):
                self.assertEqual(self.find(address), [address])
        self.assertEqual(self.find("c-4012"), ["C-4012"])

    def test_missing_address_never_falls_back_to_words(self):
        for address in ("C-9999", "C-4012#missing"):
            with self.subTest(address=address):
                try:
                    response = query.execute("find", [address, "--json"])
                except ValueError:
                    continue
                self.assertEqual(json.loads(response)["passages"], {})

    def test_filler_words_do_not_add_matches(self):
        self.assertEqual(self.find("Does the varnish crack or would it peel?"), ["C-4012@title"])

    def test_title_hits_and_weaker_mentions_remain_reachable_once(self):
        first = json.loads(query.execute("find", ["varnish thickness", "--json"]))
        self.assertEqual(list(first["passages"]), ["C-4012@title"])
        self.assertEqual(first["continuation"], "--offset 1")
        self.assertEqual(first["omitted"], {"lower rank": 3})
        second = json.loads(query.execute("find", ["varnish thickness", "--json", "--offset", "1",
                                                   "--limit", "2"]))
        self.assertEqual(list(second["passages"]), ["C-4013#statement", "C-4014#statement"])
        self.assertEqual(second["continuation"], "--offset 3")
        tail = query.execute("find", ["varnish thickness", "--offset", "3"])
        self.assertTrue(tail.startswith("C-4015"))
        self.assertNotIn("--offset", tail)
        self.assertEqual(tail, protocol.call("find", {"query": "varnish thickness", "offset": 3}))
        with self.assertRaises(ValueError):
            protocol.call("find", {"query": "varnish thickness", "offset": -1})

    def test_resume_after_budget_continues_at_first_unseen_hit(self):
        text = query.execute("find", ["coating", "--limit", "1"])
        self.assertIn("more 2 --offset 1", text)
        tight = query.execute("find", ["coating", "--limit", "2", "--max-bytes", str(len(text.encode()))])
        self.assertEqual(text, tight)
        tail = query.execute("find", ["coating", "--offset", "1"])
        self.assertEqual([line.split()[0] for line in (tight + tail).splitlines() if line.startswith("C-")],
                         ["C-4013", "C-4014", "C-4015"])
