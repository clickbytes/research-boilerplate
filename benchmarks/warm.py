"""Compare returned text for a five-read context session and five full reads.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/warm.py
"""

import json
from pathlib import Path
import re
import tempfile

import tiktoken

from evaluate import ALTERED, PROBE, Session, archive, install_candidate, passage


SNAPSHOT = "762d1f67cc0cfc25dede7bf64cbe660332f4e64d"
REVIEWS = {
    "premise": "C-0012 -> C-0013, C-0014, Q-0003",
    "proof": "proofs/grid.md#exact-transfer -> C-0013, Q-0003",
}


def edit(path, old, new):
    source = path.read_bytes()
    if source.count(old.encode()) != 1:
        raise ValueError(f"expected a unique edit in {path.name}")
    path.write_bytes(source.replace(old.encode(), new.encode()))


def measure(root, route, encoding, snapshot=SNAPSHOT):
    archive(root, snapshot)
    if route == "candidate":
        install_candidate(root)
    session = Session(root, route, encoding, str)
    statements = [passage((root / f"claims/C-00{i}.md").read_text(encoding="utf-8"), "Statement")
                  for i in (12, 13, 14)]
    changed = statements[0].replace(PROBE, ALTERED)
    results = {}
    receipt = None
    for step in ("initial", "unchanged", "premise", "proof", "unchanged_after_proof"):
        if step == "premise":
            edit(root / "claims/C-0012.md", PROBE, ALTERED)
            statements[0] = changed
        if step == "proof":
            edit(root / "proofs/grid.md", "Preserve both fractions.", "Keep both fractions fixed.")
        args = ["--since-receipt", receipt] if receipt else ["--receipt"]
        response = session.cli("context", "Q-0003", *args)
        full = session.cli("context", "Q-0003")
        warm_read, full_read = session.reads[-2:]
        tokens = re.findall(r"\breceipt ([0-9a-f]{20})\b", response)
        if warm_read.status or full_read.status or len(tokens) != 1:
            raise RuntimeError(f"{route} {step}: {warm_read.stderr or full_read.stderr or response}")
        receipt = tokens[0]
        errors = []
        if not all(s in full for s in statements):
            errors.append("missing or stale statement in full read")
        if step == "initial" and response != full + f"receipt {receipt}\n":
            errors.append("incomplete initial context")
        if (step == "premise" and changed not in response) or (statements[0] == changed and PROBE in response):
            errors.append("missing or stale premise")
        reused = statements[1:] if step == "premise" else statements
        if step != "initial" and any(s in response for s in reused):
            errors.append("repeated statement")
        reviews = re.findall(r"^review (.+)$", response, re.M)
        if reviews != ([REVIEWS[step]] if step in REVIEWS else []):
            errors.append("missing or wrong review")
        if step.startswith("unchanged") != bool(re.search(r"\bunchanged\b", response)):
            errors.append("wrong change acknowledgement")
        if step.startswith("unchanged") and "reused all 5\n" not in response:
            errors.append("wrong reuse count")
        body = response.replace(f"receipt {receipt}\n", "")
        results[step] = dict(receipt_tokens=warm_read.tokens, full_tokens=full_read.tokens,
                             body_tokens=len(encoding.encode_ordinary(body)),
                             reviews=reviews, errors=errors)
    return results


if __name__ == "__main__":
    enc = tiktoken.get_encoding("o200k_base")
    with tempfile.TemporaryDirectory(prefix="warm-context-") as directory:
        runs = {route: measure(Path(directory) / route, route, enc)
                for route in ("previous", "candidate")}
    print(json.dumps(dict(snapshot=SNAPSHOT, encoding=enc.name, runs=runs), indent=2))
    raise SystemExit(int(any(step["errors"] for step in runs["candidate"].values())))
