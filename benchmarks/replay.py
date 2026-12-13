"""Replay a synthetic known-answer orbit exercise with the later evidence physically absent.

    python benchmarks/replay.py
"""
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import query
import records as R


def stage(root, later):
    def write(path, content):
        path = root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def record(ident, title, fields, body):
        kind = R.PREFIX_KIND[ident[0]]
        write(f"{R.KINDS[kind]['folder']}/{ident}.md",
              f"---\nid: {ident}\nkind: {kind}\ntitle: {title}\n{fields}\n---\n{body}\n")

    record("C-0700", "Uniform circular motion", "status: assumed\ntype: assumption",
           "## Statement\nFor a circle, acceleration has magnitude 4π²r/T². Take T² = k r³ with k > 0.")
    record("C-0701", "Circular scaling", "status: derived\nassumes: [C-0700]",
           "## Statement\nSubstitution gives 4π²r/(k r³) = 4π²/(k r²). This argument requires a circle.")
    if later:
        record("C-0702", "Independent premises", "status: assumed\ntype: assumption",
               "## Statement\nAssume constant nonzero specific angular momentum h, the radial identity "
               "a_r = -h²u²(u'' + u) with derivatives in polar angle, and u = 1/r = (1 + e cos θ)/p "
               "with 0 < e < 1 and p > 0.")
        record("C-0703", "Independent elliptic argument",
               "status: derived\nassumes: [C-0702]\nproof: proofs/radial.md",
               "## Statement\nThe separate premises give a_r = -h²/(p r²)."
               "\n## Evidence\n[Calculation](../proofs/radial.md#substitution)")
        write("proofs/radial.md", "## Substitution\nDifferentiate twice. Then u'' + u = 1/p, "
              "so a_r = -h²u²/p = -h²/(p r²).")
    answers = "[C-0701, C-0703]" if later else "[C-0701]"
    record("Q-0700", "Can circular scaling prove an eccentric result?",
           "status: answered\nanswered_by: " + answers,
           "## Where it stands\nA circle alone cannot establish the eccentric case.")
    # Noncanonical files deliberately contain a canary that must never appear in retrieval.
    for path in ("README.md", "build/BRIEF.md", "build/paper.md", "benchmarks/key.md",
                 ".researchgraph/stale.md", "proofs/unlinked.md"):
        write(path, "HiddenCanary C-0703 proofs/radial.md")


class Replay(unittest.TestCase):
    def test_isolated_stages(self):
        with tempfile.TemporaryDirectory() as tmp:
            early, late = Path(tmp) / "early", Path(tmp) / "late"
            stage(early, False)
            stage(late, True)
            def context():
                return query.execute("context", ["Q-0700", "--json", "--receipt"])
            with patch.object(R, "ROOT", str(late)):
                answer = context()
                self.assertIn("C-0703", answer)
                self.assertIn("-h²/(p r²)", answer)
                self.assertIn("u'' + u = 1/p", query.execute("get", ["proofs/radial.md#substitution"]))
                receipt = json.loads(answer)["receipt"]
            with patch.object(R, "ROOT", str(early)):
                initial = context()
                self.assertIn("4π²/(k r²)", initial)
                self.assertIn("cannot establish", initial)
                for command, args in [("find", ["HiddenCanary"]), ("find", ["radial"]),
                                      ("impact", ["C-0700"]), ("context", ["Q-0700"]),
                                      ("start", []), ("get", ["C-0701"]), ("sync", [])]:
                    result = query.execute(command, args)
                    self.assertNotRegex(result, "C-070[23]|HiddenCanary|radial|elliptic")
                self.assertEqual(query.execute("find", ["HiddenCanary"]), "No matches.\n")
                with self.assertRaisesRegex(ValueError, "fresh read"):
                    query.execute("context", ["Q-0700", "--json", "--since-receipt", receipt])
                with self.assertRaisesRegex(ValueError, "unknown"):
                    query.execute("get", ["proofs/radial.md#substitution"])
                self.assertEqual(initial, context())


if __name__ == "__main__":
    unittest.main()
