"""Chronology must not backdate an account or treat an uncertain entry as a dated observation."""
import os
import sys
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import check
import cli
import timeline


def observation(number, event, witness):
    ident = "C-%04d" % number
    fields = dict(type="observation", title="A test", status="reported", event=event,
                  witness=witness, basis="document", sources=["S-9000"])
    return dict(id=ident, fields=fields, path="claims/" + ident + ".md", kind="claim",
                body="## Statement\n\nText\n\n## Argument\n\nReason\n\n## Alternative explanation\n\nLimit\n\n## Evidence\n\nLeaf 1\n")


class Timeline(unittest.TestCase):
    def test_time_of_testimony_controls_visibility(self):
        early = observation(9003, "1659", "1659")
        late = observation(9002, "1654..1661", "1727")
        uncertain = observation(9001, "1659..", "undated")
        uncertain["fields"]["period"] = "School years"
        span = observation(9004, "1660", "1660..1669")
        rows = [early, late, uncertain, span]
        self.assertEqual(timeline.steps(rows), [late, uncertain, early, span])
        self.assertEqual(timeline.steps(rows, 1658), [])
        self.assertEqual(timeline.steps(rows, 1661), [early])
        self.assertEqual(timeline.steps(rows, 1669), [early, span])
        self.assertEqual(timeline.steps(rows, 1727), [late, early, span])

    def test_invalid_steps_are_rejected(self):
        for field, value in [("event", "1664..1662"), ("event", "1659.."), ("witness", "soon"),
                             ("basis", "probably"), ("sources", []), ("type", "theorem")]:
            with self.subTest(field=field):
                rec = observation(9001, "1659", "1659")
                rec["fields"][field] = value
                state = check.State()
                state.good = [rec]
                timeline.validate(state)
                self.assertTrue(state.errors)

    def test_chapter_separates_reconstruction_and_observation(self):
        rec = observation(9001, "1659", "1659")
        rec["fields"]["reconstructions"] = ["C-9002"]
        other = dict(id="C-9002", fields=dict(status="derived", proof="proofs/example.md"),
                     path="claims/C-9002.md", body="## Statement\n\nA modern result.")
        page = timeline.chapter({"claim": [rec, other]}, "../")
        self.assertEqual(page.count("### "), 1)
        self.assertIn("../sources/S-9000.md", page)
        self.assertIn("Modern reconstruction", page)
        self.assertIn("../proofs/example.md", page)

    def test_section_selection_is_exact(self):
        rec = observation(9001, "1659", "1659")
        output = StringIO()
        with patch.object(cli, "_get", return_value=rec), redirect_stdout(output):
            cli.cmd_context(["C-9001#argument"])
            with self.assertRaises(SystemExit):
                cli.cmd_context(["C-9001#absent"])
        self.assertEqual(output.getvalue().splitlines(), ["C-9001#argument | reported | S-9000", "Reason"])

    def test_browser_view_preserves_uncertainty_and_escapes_text(self):
        early = observation(9003, "1659", "1659")
        early["fields"]["title"] = "One < two & three"
        uncertain = observation(9001, "1659", "undated")
        src = dict(id="S-9000", path="sources/S-9000.md", body="## What it is\n\nA notebook.")
        page = timeline.page({"source": [src], "claim": [early, uncertain]})
        self.assertIn('id="C-9003" data-year="1659"', page)
        self.assertIn('id="C-9001" data-year=""', page)
        self.assertIn("One &lt; two &amp; three", page)
