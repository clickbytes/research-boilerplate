"""Time only JSON rendering for bounded search results. Run python benchmarks/packing.py."""

import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter


SNAPSHOT = "76e0ddf31d36954f9fb036b59a775d40a9e5d474"
CAP = 1024
SIZES = (500, 2000)


def measure(query, graph, size):
    args = query.parser("find").parse_args(["grid", "--limit", str(size), "--json", "--max-bytes", str(CAP)])
    selection = query.retrieve.Selection()
    rows = [(f"C-{i:04d}@title", f"C-{i:04d} reported @title grid\tGrid study · {i:04d}")
            for i in range(1, size + 1)]
    for i, (address, title) in enumerate(rows):
        selection.add(address, title, optional=i > 0)

    original = query.dumps
    calls = 0

    def counted(value):
        nonlocal calls
        if isinstance(value, dict) and "passages" in value:
            calls += 1
        return original(value)

    samples, counts, outputs = [], [], []
    query.dumps = counted
    try:
        for _ in range(3):
            calls = 0
            start = perf_counter()
            text = query.render(graph, "find", args, selection)
            samples.append(1000 * (perf_counter() - start))
            counts.append(calls)
            outputs.append(text)
    finally:
        query.dumps = original

    page = json.loads(text)
    n = len(page["passages"])
    length = len(text.encode("utf-8"))
    valid = (len(set(outputs)) == 1 and text.endswith("\n") and length <= CAP
             and 0 < n < size and list(page["passages"].items()) == rows[:n]
             and page["omitted"] == {"budget": size - n}
             and page["continuation"] == f"--offset {n}")
    if valid:
        page.update(passages=dict(rows[:n + 1]), omitted={"budget": size - n - 1},
                    continuation=f"--offset {n + 1}")
        extra = json.dumps(page, ensure_ascii=False, separators=(",", ":")) + "\n"
        valid = len(extra.encode("utf-8")) > CAP
    return dict(median_ms=round(median(samples), 3), response_serializations=counts,
                hits=n, bytes=length, valid=valid, text=text)


def compare():
    from evaluate import archive, install_candidate

    runs = {}
    with tempfile.TemporaryDirectory(prefix="search-packing-") as directory:
        for route in ("previous", "candidate"):
            root = Path(directory) / route
            archive(root, SNAPSHOT)
            if route == "candidate":
                install_candidate(root)
            cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), "--worker"]
            runs[route] = json.loads(subprocess.check_output(cmd, cwd=root, encoding="utf-8"))
    results = []
    for size, old, new in zip(SIZES, runs["previous"], runs["candidate"]):
        equal = old.pop("text") == new.pop("text")
        results.append(dict(size=size, previous=old, candidate=new, identical=equal))
    print(json.dumps(dict(snapshot=SNAPSHOT, max_bytes=CAP, results=results), indent=2))
    return int(any(not (r["identical"] and r["previous"]["valid"] and r["candidate"]["valid"])
                   for r in results))


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        sys.path.insert(0, str(Path.cwd() / "tools"))
        import query

        graph = query.Graph()
        print(json.dumps([measure(query, graph, size) for size in SIZES]))
    else:
        raise SystemExit(compare())
