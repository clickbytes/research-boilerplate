"""Compare returned text for a known record or proof file with an unknown section key.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/outline.py

The evaluator selects the matching key from an outline. No model chooses a key.
Direct heading search can be cheaper. Requests and model output are excluded.
"""

import json
from pathlib import Path
import re
import tempfile

import tiktoken

from evaluate import Session, archive, install_candidate, passage


SNAPSHOT = "8cd0dc762cddec1cb79c7d7467bcf93608ce64ab"
CASES = (
    ("C-0013", "claims/C-0013.md", "What would end it", "#what-would-end-it",
     "What would refute the similarity theorem?"),
    ("I-0002", "iterations/I-0002.md", "Prediction, written before the result", "#prediction",
     "What did the researcher predict before testing the copying rule?"),
    ("proofs/grid.md", "proofs/grid.md", "Exact transfer", "#exact-transfer",
     "How does preserving both fractions give a common scale factor for any two points?"),
)


def measure(root, encoding, target, path, heading, key, question):
    source = (root / path).read_text(encoding="utf-8")
    expected = passage(source, heading)
    session = Session(root, "candidate", encoding, str)
    whole = session.file(path) if target == path else session.cli("get", target)
    outline = session.cli("outline", target)
    errors = []
    if whole.removesuffix("\n") != source.removesuffix("\n"):
        errors.append("full read differs from file")
    compact = " ".join(outline.split())
    for section in re.split(r"^## .+\n", source, flags=re.M)[1:]:
        words = section.split()
        if any(" ".join(words[i:i+6]) in compact for i in range(len(words) - 5)):
            errors.append("outline quotes section text")
            break
    matches = [token for token in outline.split() if token == key]
    if target not in outline.split() or len(matches) != 1:
        errors.append("missing or ambiguous outline address")
    else:
        body = session.cli("get", target + matches[0], "--body")
        if body != expected + "\n":
            errors.append("selected passage differs from file")
    errors.extend(read.stderr or "failed command" for read in session.reads if read.status)
    full, listing, *selected = [read.tokens for read in session.reads]
    return dict(question=question, address=target + key, full_tokens=full, outline_tokens=listing,
                body_tokens=selected[0] if selected else None, errors=errors)


if __name__ == "__main__":
    enc = tiktoken.get_encoding("o200k_base")
    with tempfile.TemporaryDirectory(prefix="outline-") as directory:
        root = Path(directory)
        archive(root, SNAPSHOT)
        install_candidate(root)
        results = [measure(root, enc, *case) for case in CASES]
    print(json.dumps(dict(snapshot=SNAPSHOT, encoding=enc.name, cases=results), indent=2))
    raise SystemExit(int(any(case["errors"] for case in results)))
