"""Check returned evidence and continuations independently of reader answers.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/inquiry_checks.py
"""

import json
from pathlib import Path
import re
import tempfile

import tiktoken

from cases import GRID, GRID_LIMIT
from evaluate import Session, archive, holdout, install_candidate, passage, remap
from inquiry import SNAPSHOT


CASES = {"grid": ("Q-0003",), "disagreement": ("Q-0004",), "reverse": ("C-0012", "--reverse")}


def coverage(root, case, rows, key):
    """Return individual checks so a negative control must fail for its stated reason."""
    checks = {}
    if case == "grid":
        wording = "\n".join(rows.values())
        checks["shared premise"] = wording.count(key(GRID[0][1])) == 1
        checks["historical limit"] = GRID_LIMIT in rows.get(key("Q-0003#where-it-stands"), "")
        for (ident, statement, proof, test), heading in zip(
                GRID[1:], ("Exact transfer", "Cell correspondence alone")):
            claim = rows.get(key(ident + "#statement"), "")
            locator = key(proof)
            source = (root / locator.split("#")[0]).read_text(encoding="utf-8")
            body = passage(source, key("## " + heading)[3:])
            checks[ident] = all(t in claim for t in (statement, locator, test, key("assumes C-0012")))
            checks[locator] = rows.get(locator) == locator + "\n" + body
        counter = rows.get(key(GRID[2][2]), "")
        checks["counterexample"] = all(s in counter for s in ("u^2", "$b/4$", "$3b/4$"))
    elif case == "disagreement":
        for claim, source, dates in (("C-0009", "S-0003", ["5 June 1660"]),
                                     ("C-0010", "S-0005", ["5 June 1661", "8 July"]),
                                     ("C-0011", "S-0006", ["June admission", "July matriculation"])):
            statement = rows.get(claim + "#statement", "")
            checks[claim] = all(s in statement for s in [*dates, source, "extract"])
            body = passage((root / f"sources/{source}.md").read_text(encoding="utf-8"), "Limits")
            limits = rows.get(source + "#limits", "")
            checks[source] = body in limits and "extract" in limits
        state = rows.get("Q-0004#where-it-stands", "")
        checks["open register"] = ("open" in rows.get("Q-0004", "") and
                                   "register has not been inspected" in state and "unresolved" in state)
    else:
        results = "(C-0013|C-0014)"
        for ident, edge, status in (("C-0013", "assumes C-0012", "derived"),
                                    ("C-0014", "assumes C-0012", "derived"),
                                    ("Q-0003", "answered_by " + results, "answered"),
                                    ("I-0002", "question Q-0003", "closed"),
                                    ("C-0008", "reconstructions " + results, "reported")):
            label = "no dependency, historical reconstruction only" if ident == "C-0008" else "review"
            row = rows.get(key(ident), "")
            primary = row.split(" | also ", 1)[0] if ident == "Q-0003" else row
            checks[ident] = bool(re.fullmatch(rf"{label} \| {key(ident)} {key(edge)} \| {status}", primary))
        question = rows.get(key("Q-0003"), "")
        checks["both parents"] = all(key("answered_by " + i) in question for i in ("C-0013", "C-0014"))
    return checks


def check(root, case, key, encoding):
    session = Session(root, "candidate", encoding, str)
    ident, *options = CASES[case]

    def read(*args):
        response = session.cli("review", key(ident), *options, *args)
        if session.reads[-1].status or not response:
            raise ValueError(session.reads[-1].stderr or "empty review")
        return response

    text = read()
    tokens = session.reads[-1].tokens
    full = json.loads(read("--json"))
    rows = full["passages"]
    checks = coverage(root, case, rows, key)
    checks["plain text"] = text.startswith("\n".join(rows.values()) + "\n")
    broken = rows.copy()
    if case == "grid":
        broken.pop(key(GRID[2][2]), None)
        target = "counterexample"
    elif case == "disagreement":
        broken.pop("S-0006#limits", None)
        target = "S-0006"
    else:
        broken[key("I-0002")] = key("mention only | I-0002 mentions C-0012 | closed")
        target = "I-0002"
    checks["negative control"] = checks[target] and not coverage(root, case, broken, key)[target]

    expected = list(rows.items())
    joined, resume, pages = [], [], 0
    while len(joined) < len(rows):
        page = json.loads(read("--json", "--limit", "3", *resume))
        pages += 1
        part = list(page["passages"].items())
        if not 1 <= len(part) <= 3:
            raise ValueError("invalid page length")
        joined.extend(part)
        remaining = len(rows) - len(joined)
        if page["complete"] != (remaining == 0) or page["omitted"].get("pending", 0) != remaining:
            raise ValueError("incorrect pending count or completeness")
        if not remaining:
            break
        resume = page["continuation"].split()
        if len(resume) != 2 or resume[0] != "--resume" or page["next"] != expected[len(joined)][0]:
            raise ValueError("invalid continuation")
    checks["pages"] = (full["complete"] and pages > 1 and joined == expected
                       and not page["continuation"] and not page["next"])
    return dict(case=case, renamed=key is remap, tokens=tokens, passages=len(rows), pages=pages,
                errors=[label for label, valid in checks.items() if not valid])


if __name__ == "__main__":
    enc = tiktoken.get_encoding("o200k_base")
    results = []
    with tempfile.TemporaryDirectory(prefix="inquiry-checks-") as directory:
        for key in (str, remap):
            root = Path(directory) / key.__name__
            archive(root, SNAPSHOT)
            if key is remap:
                holdout(root)
            install_candidate(root)
            for case in (CASES if key is str else ("grid", "reverse")):
                results.append(check(root, case, key, enc))
    print(json.dumps(dict(snapshot=SNAPSHOT, encoding=enc.name, results=results), indent=2))
    raise SystemExit(int(any(row["errors"] for row in results)))
