"""Time the reference engine on the real study and unrelated, ID-remapped copies.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/scale.py
"""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time

import tiktoken

from evaluate import archive, ID, RECORDS, ROOT, STUDY

sys.path.insert(0, str(ROOT / "tools"))
from graph import Graph
import query
import records as R


@contextmanager
def study():
    previous = R.ROOT
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        archive(root, STUDY)
        try:
            R.ROOT = str(root)
            yield root
        finally:
            R.ROOT = previous


def multiply(root, previous, count):
    original = [p for f in RECORDS.values() for p in (root / f).glob("*.md")
                if ID.fullmatch(p.stem) and int(p.stem[2:]) < 100]
    for i in range(previous, count):
        def replace(s):
            return ID.sub(lambda m: "%s-%04d" % (m[1], int(m[2]) + i * 100), s).replace(
                "proofs/grid.md", f"proofs/copy-{i}.md")
        for p in [*original, root / "proofs/grid.md"]:
            out = root / replace(p.relative_to(root).as_posix())
            out.write_text(replace(p.read_text(encoding="utf-8")), encoding="utf-8")


def elapsed(fn):
    start = time.perf_counter()
    result = fn()
    return (time.perf_counter() - start) * 1000, result


def measure(repetitions):
    enc = tiktoken.get_encoding("o200k_base")
    baseline = None
    with study() as root:
        prev = 1
        for count in (1, 10, 50):
            multiply(root, prev, count)
            prev = count
            samples = []
            for _ in range(repetitions):
                build, graph = elapsed(Graph)
                if graph.errors:
                    raise ValueError(graph.errors[:1])
                lookup, result = elapsed(lambda: query.execute("context", ["Q-0003"], graph))
                search, hits = elapsed(lambda: query.execute("find", ["grid distortion", "--limit", "5"], graph))
                baseline = baseline or result
                if result != baseline or len(hits.splitlines()) > 6:
                    raise AssertionError("an unrelated record changed the result or search exceeded its limit")
                samples.append((build, lookup, search))
            row = {"records": len(graph.records), "context_tokens": len(enc.encode_ordinary(result)),
                   "search_tokens": len(enc.encode_ordinary(hits))}
            for name, values in zip(("rebuild", "context", "find"), zip(*samples)):
                row[name + "_ms"] = [round(statistics.median(values), 2), round(max(values), 2)]
            print(json.dumps(row), flush=True)


def follow_up():
    enc = tiktoken.get_encoding("o200k_base")
    with study() as root:
        def read(*args):
            return query.execute("context", ["Q-0003", *args])

        first = read("--receipt")
        token = first.split("receipt ")[-1].strip()
        unchanged = read("--since-receipt", token)
        file = root / "claims/C-0012.md"
        file.write_text(file.read_text(encoding="utf-8").replace("two finite", "two six-row"), encoding="utf-8")
        changed = read("--since-receipt", token)
        full = read()
        if "six-row" not in changed or "six-row" not in full or "six-row" in unchanged:
            raise AssertionError("stale premise")
        if "C-0013#statement" not in changed.split("reused ")[-1] or "fractional horizontal" in changed:
            raise AssertionError("unexpected duplicate statement")
        print(json.dumps({key: len(enc.encode_ordinary(s)) for key, s in (
            ("first_with_receipt", first), ("unchanged", unchanged), ("premise_edit", changed),
            ("full_after_edit", full))}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=5)
    measure(parser.parse_args().repetitions)
    follow_up()
