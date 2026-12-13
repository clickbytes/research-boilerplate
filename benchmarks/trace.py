"""Compare returned text for evidence navigation only. No answer-quality scoring.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/trace.py

The batched get has oracle knowledge of related IDs and selectors. It pays no
discovery cost. The trace and context routes start with only the requested ID.
"""

import json
from pathlib import Path
import re
import tempfile

import tiktoken

from cases import GRID
from evaluate import Session, archive, block, install_candidate


SNAPSHOT = "34837ec54498a0281da389008ba98b671589f577"
BATCH = {
    "Q-0003": ["Q-0003@status", "Q-0003@answered_by", "C-0012@status", "I-0002@status",
               # The section header gives status. The section contains the proof fragment.
               *(i + key for i in ("C-0013", "C-0014") for key in ("#evidence", "@assumes", "@evidence"))],
    "C-0008": ["C-0008@status", "C-0008@sources", "C-0008@statement_check",
               "C-0008@reconstructions", "S-0004@reading_level"],
}


def verify(root, ident, route, text):
    errors = []

    def require(pattern, within=text):
        if not re.search(pattern, within, re.M):
            errors.append("missing " + pattern)

    def status(record, value):
        require(r"^" + record + r"(?:(?:@status|#evidence) \|)? " + value + r"\b")

    if ident == "Q-0003":
        status(ident, "answered")
        status("C-0012", "assumed")
        status("I-0002", "closed")
        question = block(text, ident)
        for answer in ("C-0013", "C-0014", "I-0002"):
            require(answer, question)
        require(r"answered_by[ |\[]+C-0013, C-0014, I-0002", question)
        for claim, _, proof, test in GRID[1:]:
            status(claim, "derived")
            for pattern in (r"assumes[ |\[]+C-0012", re.escape(proof), re.escape(test)):
                require(pattern, block(text, claim))
    else:
        status(ident, "reported")
        require(r"sources?[ |\[]+S-0004", block(text, ident))
        require(r"S-0004(?:@reading_level \|| read as)? extract\b")
        require(r"^\s*found \||\| (?:statement_check )?found(?: \||$)")
        label = "reconstruction only" if route == "trace" else "reconstructions"
        require(label + r"[ |\[]+C-0013, C-0014", block(text, ident))
        if route == "trace" and re.search(r"^C-001[234]|proofs/|tests/|\bassumes\b", text, re.M):
            errors.append("expanded historical reconstruction")
    if route == "trace":
        compact = " ".join(text.split())
        for path in ("claims/C-0008.md", "claims/C-0012.md", "claims/C-0013.md", "claims/C-0014.md",
                     "questions/Q-0003.md", "iterations/I-0002.md", "sources/S-0004.md", "proofs/grid.md"):
            data = (root / path).read_text(encoding="utf-8")
            for section in re.split(r"^## .+\n", data, flags=re.M)[1:]:
                words = section.split()
                if any(" ".join(words[n:n+6]) in compact for n in range(len(words) - 5)):
                    errors.append("quoted prose from " + path)
                    break
    return errors


def measure(root, encoding, ident, route):
    session = Session(root, route, encoding, str)
    if route == "oracle_get":
        session.cli("get", *BATCH[ident])
    else:
        first = session.cli(route, ident)
        if route == "context" and ident == "C-0008" and "reconstructions" not in first:
            session.cli("get", "C-0008@reconstructions")
        if route == "context" and ident == "Q-0003":
            fields = ([] if "answered_by" in first else ["Q-0003@answered_by"])
            if "I-0002 closed" not in first:
                fields.append("I-0002@status")
            if fields:
                session.cli("get", *fields)
    text = "\n".join(r.stdout for r in session.reads)
    errors = verify(root, ident, route, text)
    errors.extend(r.stderr or "failed command" for r in session.reads if r.status)
    return dict(id=ident, route=route, tokens=sum(r.tokens for r in session.reads), errors=errors,
                reads=[dict(request=r.request, tokens=r.tokens) for r in session.reads])


if __name__ == "__main__":
    enc = tiktoken.get_encoding("o200k_base")
    with tempfile.TemporaryDirectory(prefix="trace-") as directory:
        root = Path(directory)
        archive(root, SNAPSHOT)
        install_candidate(root)
        results = [measure(root, enc, ident, route) for ident in BATCH
                   for route in ("context", "oracle_get", "trace")]
    print(json.dumps(dict(snapshot=SNAPSHOT, encoding=enc.name, results=results), indent=2))
    raise SystemExit(int(any(row["errors"] for row in results)))
