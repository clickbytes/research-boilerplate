"""Offline synthetic review fixtures for mathematical, physical, literature and history."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import graph
import query
import records as R


class DisciplineReviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "project"
        self.root.mkdir()
        override = patch.object(R, "ROOT", str(self.root))
        override.start()
        self.addCleanup(override.stop)
        for folder in ("claims", "questions", "decisions", "tasks", "sources", "iterations", "proofs"):
            (self.root / folder).mkdir()

    def put(self, ident, fields, body):
        kind = R.PREFIX_KIND[ident[0]]
        values = {"id": ident, "kind": kind, **fields}
        front = "\n".join("%s: %s" % (key, value) for key, value in values.items())
        path = self.root / R.KINDS[kind]["folder"] / (ident + ".md")
        path.write_text("---\n%s\n---\n\n%s\n" % (front, body), encoding="utf-8")
        return path

    def review(self, ident, *args):
        index = graph.Graph()
        self.assertEqual(index.errors, [], "fixture graph must be valid")
        return query.execute("review", [ident, *args], graph=index)

    @staticmethod
    def claim_fields(*, status="derived", assumes="[]", sources="[]", evidence="[]", **extra):
        fields = {"title": "Synthetic claim", "type": "theorem", "status": status,
                  "novelty": "known", "statement_check": "not compared", "introduced": "0.1.0",
                  "sources": sources, "assumes": assumes, "evidence": evidence}
        fields.update(extra)
        return fields

    @staticmethod
    def claim_body(statement, *, evidence="", alternative="A competing interpretation.", falsifier="A counterexample."):
        return ("## Statement\n%s\n\n## Evidence\n%s\n\n## Alternative explanation\n%s\n\n"
                "## What would end it\n%s\n\n## Against the source\nCompared only as recorded."
                % (statement, evidence, alternative, falsifier))

    def question(self, ident, title, answers):
        self.put(ident, {"title": title, "status": "answered", "needs": "[data]", "blocks": "[]",
                         "blocked_by": "[]", "answered_by": "[%s]" % ", ".join(answers),
                         "introduced": "0.1.0"},
                 "## The question\n%s\n\n## What would close it\nA conflicting check.\n\n"
                 "## Where it stands\nConditional on the recorded evidence.")

    def source(self, ident, title, level, limits, taken):
        self.put(ident, {"title": title, "bibkey": ident.lower().replace("-", ""),
                         "reading_level": level, "accessed": "2026-01-02"},
                 "## What it is\nSynthetic offline source.\n\n## What was taken from it\n%s\n\n## Limits\n%s"
                 % (taken, limits))

    def test_mathematical_shared_assumption_and_proof(self):
        self.put("C-5100", self.claim_fields(status="assumed", title="Shared field axiom", type="assumption"),
                 self.claim_body("For every x, x + 0 = x.", falsifier="A field where zero changes x."))
        proof = self.root / "proofs" / "identity.md"
        proof.write_text("## Sum\nApply the additive identity to both terms.\n\n## Appendix\nUncited exploratory note.",
                         encoding="utf-8")
        for ident, statement in (("C-5101", "The first expression reduces to x."),
                                 ("C-5102", "The second expression also reduces to x.")):
            self.put(ident, self.claim_fields(assumes="[C-5100]", proof="proofs/identity.md"),
                     self.claim_body(statement, evidence="[Proof](../proofs/identity.md#sum)"))
        self.put("C-5199", self.claim_fields(title="Unrelated theorem"),
                 self.claim_body("An unrelated synthetic theorem."))
        self.question("Q-5100", "Do both expressions reduce to x?", ["C-5101", "C-5102"])

        text = self.review("Q-5100")
        self.assertEqual(text.count("For every x, x + 0 = x."), 1)
        self.assertEqual(text.count("Apply the additive identity"), 1)
        for content in ("The first expression reduces to x.", "The second expression also reduces to x."):
            self.assertIn(content, text)
        self.assertNotIn("Uncited exploratory note.", text)
        self.assertNotIn("An unrelated synthetic theorem.", text)

    def test_physical_numerical_units_seed_and_measurement_method(self):
        self.put("C-5200", self.claim_fields(status="assumed", title="Volume conversion", type="assumption"),
                 self.claim_body("One litre is 1,000 millilitres."))
        self.source("S-5200", "Calibrated sensor log", "fulltext",
                    "Calibration is documented only from 290 K to 300 K.",
                    "The sensor records temperature in kelvin and pressure in kilopascals.")
        self.put("C-5201", self.claim_fields(type="computation", status="computed", assumes="[C-5200]",
                 sources="[S-5200]", statement_check="found", title="Mean pressure from sampled readings"),
                 self.claim_body("The mean pressure is 101.2 kPa at 293 K.",
                                 evidence="The calculation used 40 readings."))
        self.put("C-5299", self.claim_fields(title="Unrelated pressure record"),
                 self.claim_body("Unrelated simulated pressure is 999 Pa."))
        self.question("Q-5200", "What pressure did the sensor measure?", ["C-5201", "I-5200"])
        self.put("I-5200", {"title": "Sample the sensor", "status": "closed", "question": "Q-5200",
                 "version": "0.2", "opened": "2026-01-01", "closed": "2026-01-02"},
                 "## Question\nEstimate sensor pressure.\n\n## Prediction, written before the result\nThe mean will be near 101 kPa.\n\n"
                 "## Method\nAverage 40 readings in kPa; random seed 17 for the bootstrap resample.\n\n"
                 "## Result\nMean 101.2 kPa at 293 K.\n\n## Decision\nRecord the computed mean.\n\n## What it opens\nRepeat calibration.")

        text = self.review("Q-5200", "--details")
        for content in ("101.2 kPa", "293 K", "40 readings", "seed 17", "290 K to 300 K", "fulltext"):
            self.assertIn(content, text)
        self.assertNotIn("unrelated simulated pressure", text)

    def test_literature_extract_limits_and_conflicting_accounts(self):
        self.source("S-5300", "Synthetic archive extract", "extract",
                    "Only paragraphs 4–6 were read; no appendices or correspondence.",
                    "The extract says the committee approved the proposal.")
        self.source("S-5301", "Synthetic full minutes", "fulltext",
                    "The minutes cover the meeting but may omit informal discussion.",
                    "The minutes say the committee rejected the proposal.")
        self.source("S-5399", "Unused appendix", "fulltext", "Not connected to this question.",
                    "Appendix text not in the reviewed extracts.")
        self.put("C-5301", self.claim_fields(type="observation", status="reported", sources="[S-5300]",
                 statement_check="found in part", title="Extract reports approval"),
                 self.claim_body("The extract reports that the committee approved the proposal.",
                                 alternative="The passage may summarize a preliminary vote."))
        self.put("C-5302", self.claim_fields(type="observation", status="reported", sources="[S-5301]",
                 statement_check="found", title="Minutes report rejection"),
                 self.claim_body("The minutes report that the committee rejected the proposal.",
                                 alternative="A later correction may have superseded the minutes."))
        self.question("Q-5300", "Did the committee approve the proposal?", ["C-5301", "C-5302"])

        text = self.review("Q-5300", "--details")
        for content in ("approved the proposal", "rejected the proposal", "extract", "fulltext",
                        "Only paragraphs 4–6 were read", "may omit informal discussion", "found in part"):
            self.assertIn(content, text)
        self.assertNotIn("appendix text not in the extract", text)

    def test_historical_event_witness_and_temporal_cutoff(self):
        self.source("S-5400", "Synthetic town ledger", "extract",
                    "Surviving entries end on 1899-05-31; later events are outside this source's cutoff.",
                    "The ledger records a flood on 1899-05-12.")
        self.put("C-5400", self.claim_fields(type="observation", status="reported", sources="[S-5400]",
                 statement_check="found", title="Ledger records the May flood", event="1899",
                 witness="1908", basis="document", period="Spring 1899 flood"),
                 self.claim_body("The event occurred in 1899. The witness account was recorded in 1908, "
                                 "so it is outside an 1899–1907 evidence cutoff.",
                                 alternative="The witness may have dated the event from memory."))
        self.put("S-5401", {"title": "Synthetic early diary", "bibkey": "earlydiary",
                 "reading_level": "fulltext", "accessed": "2026-01-02"},
                 "## What it is\nSynthetic diary.\n\n## What was taken from it\nThe diarist notes the event in 1901.\n\n"
                 "## Limits\nThe diary records observations through 1901.")
        self.put("C-5401", self.claim_fields(type="observation", status="reported", sources="[S-5401]",
                 statement_check="found", title="Diary notes the event", event="1901",
                 witness="1901", basis="document", period="Diary entry"),
                 self.claim_body("A contemporaneous diary notes the event.",
                                 alternative="The entry may refer to a different local event."))
        self.put("C-5402", self.claim_fields(type="observation", status="reported", sources="[S-5401]",
                 statement_check="found", title="Later event outside cutoff", event="1910",
                 witness="1910", basis="document", period="Later diary entry"),
                 self.claim_body("An event recorded in 1910, outside the requested cutoff."))
        self.question("Q-5400", "What is visible by each witness cutoff?", ["C-5400", "C-5401", "C-5402"])

        index = graph.Graph()
        self.assertEqual(index.errors, [], "fixture graph must be valid")
        text = query.execute("review", ["Q-5400", "--details"], graph=index)
        for content in ("event occurred in 1899", "recorded in 1908", "outside an 1899–1907 evidence cutoff",
                        "Surviving entries end", "extract"):
            self.assertIn(content, text)
        early = query.execute("timeline", ["--as-of", "1907", "--json"], graph=index)
        visible = query.execute("timeline", ["--as-of", "1908", "--json"], graph=index)
        self.assertNotIn("C-5400", early)
        self.assertIn("C-5401", early)
        self.assertNotIn("C-5402", early)
        self.assertIn("C-5400", visible)
        self.assertIn("witness both dated by cutoff", early)


if __name__ == "__main__":
    unittest.main()
