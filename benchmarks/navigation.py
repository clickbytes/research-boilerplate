"""Compare returned text for identical navigation requests on one frozen study.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/navigation.py
"""

from pathlib import Path
import shutil
import tempfile

import tiktoken

from cases import STUDY
from evaluate import Session, archive, install_candidate, passage


BEFORE = "73d6f1e1b65eb5d750e87587f365f18a7aabf280"
PROOF = "proofs/grid.md#exact-transfer"
DISCOVERY = ("find", "Why might a copy look stretched?", "--limit", "5")
REQUESTS = (DISCOVERY, ("find", "C-0008#argument"), ("find", "C-0012"),
            ("find", "C-0013@status"), ("find", PROOF), ("get", PROOF, "--body"))


def correct(request, text, proof):
    if request[0] == "get":
        return text == proof + "\n"
    rows = [line.split()[0] for line in text.splitlines() if line.strip()]
    if request == DISCOVERY:
        hits = [row for row in rows if row not in ("omitted", "more")]
        return (len(hits) <= 5 and {"Q-0003", "C-0014"} <= set(hits)
                and f"--offset {len(hits)}" in text
                and "C-0004" not in text)
    return rows == [request[1]]


def main():
    encoding = tiktoken.get_encoding("o200k_base")
    failed = False
    with tempfile.TemporaryDirectory(prefix="newton-navigation-") as directory:
        base = Path(directory)
        study, old = base / "study", base / "old"
        print("Study", archive(study, STUDY), "previous CLI", archive(old, BEFORE))
        proof = passage((study / "proofs/grid.md").read_text(encoding="utf-8"), "Exact transfer")
        print(encoding.name, "LF-normalised tokens per stream")
        print("route      calls stdout stderr exit quality request")
        for route in ("previous", "candidate"):
            # Separate copies prevent bytecode or other state carrying between releases.
            root = base / route
            shutil.copytree(study, root)
            if route == "previous":
                shutil.copyfile(old / "research.py", root / "research.py")
                shutil.copytree(old / "tools", root / "tools", dirs_exist_ok=True)
            else:
                install_candidate(root)
            for request in REQUESTS:
                session = Session(root, route, encoding, str)
                text = session.cli(*request)
                read = session.reads[0]
                err = len(encoding.encode_ordinary(read.stderr))
                ok = read.status == 0 and correct(request, text, proof)
                failed |= route == "candidate" and not ok
                print(f"{route:10} {len(session.reads):>5} {read.tokens - err:>6} {err:>6} "
                      f"{read.status:>4} {'pass' if ok else 'fail':7} {' '.join(request)}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
