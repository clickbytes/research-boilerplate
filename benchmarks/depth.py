"""Measure how much a deeper read changes on the frozen example.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/depth.py

This probes individual CLI responses. It does not grade an investigation.
"""
from pathlib import Path
import tempfile

import tiktoken

from evaluate import Session, archive


SNAPSHOT = "8aaa41308f5cb6878607934543713dada994e21c"


def measure(root):
    archive(root, SNAPSHOT)
    enc = tiktoken.get_encoding("o200k_base")
    session = Session(root, "existing", enc, str)
    print(f"{SNAPSHOT}  {enc.name}  LF-normalised stdout")

    def read(*args):
        text = session.cli(*args)
        result = session.reads[-1]
        if result.status or result.stderr:
            raise ValueError(f"{args}: {result.stderr or text}")
        print(f"{result.tokens:>5} tokens  {' '.join(args)}")
        return text

    def depths(command, ident, levels):
        return {n: read(command, ident, "--depth", str(n)) for n in levels}

    grid = depths("trace", "Q-0003", [1, 2])
    if "unexpanded" not in grid[1] or "C-0012 assumed" not in grid[2]:
        raise ValueError("the shared premise did not become visible")
    disputed = depths("trace", "Q-0004", [1, 8])
    if disputed[1] != disputed[8] or "no recorded answer" not in disputed[8]:
        raise ValueError("unanswered question changed with depth")
    read("context", "Q-0003")
    read("context", "Q-0003", "--details")
    read("get", "proofs/grid.md#exact-transfer", "proofs/grid.md#cell-correspondence-alone")
    read("context", "Q-0004")
    read("get", "S-0003#limits", "S-0005#limits", "S-0006#limits")
    impact = depths("impact", "C-0012", [1, 2, 3, 4, 8])
    for n, ident in ((1, "Q-0003"), (2, "I-0002")):
        if f"mention only | {ident} " not in impact[n] or f"review | {ident} " not in impact[n + 1]:
            raise ValueError(f"expected a stronger review path for {ident}")
    if impact[4] != impact[8]:
        raise ValueError("unexpected late results in the pinned example")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="newton-depth-") as directory:
        measure(Path(directory))
