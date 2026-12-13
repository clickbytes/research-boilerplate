"""Compare direct get and a freshly built graph in one interpreter.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/direct.py

The read counts come from separate untimed calls. Times include graph construction
on the full route and exclude interpreter startup and fixture generation.
"""

import json
from statistics import median
from unittest.mock import patch

from scale import Graph, R, STUDY, elapsed, multiply, query, study


ADDRESSES = ["C-0013#statement", "C-0012@status"]


def full():
    return query.execute("get", ADDRESSES, graph=Graph())


def direct():
    return query.execute("get", ADDRESSES)


def measure(expected_records):
    with patch.object(R, "read_text", wraps=R.read_text) as reader:
        graph = Graph()
        reference = query.execute("get", ADDRESSES, graph=graph)
        full_reads = reader.call_count
    with patch.object(R, "read_text", wraps=R.read_text) as reader:
        selected = direct()
        direct_reads = reader.call_count

    errors = list(graph.errors)
    if len(graph.records) != expected_records:
        errors.append("wrong fixture size")
    if full_reads < expected_records or not 0 < direct_reads <= len(ADDRESSES):
        errors.append("unexpected file read count")
    times = {full: [], direct: []}
    outputs = [selected]
    for pair in ((full, direct), (direct, full), (full, direct)):
        for route in pair:
            ms, output = elapsed(route)
            times[route].append(ms)
            outputs.append(output)
    if not reference or any(output.encode("utf-8") != reference.encode("utf-8") for output in outputs):
        errors.append("empty or different UTF-8 output")

    def summary(route, reads, text):
        return dict(median_ms=round(median(times[route]), 3), read_text_calls=reads,
                    returned_bytes=len(text.encode("utf-8")))

    return dict(records=len(graph.records), full=summary(full, full_reads, reference),
                direct=summary(direct, direct_reads, selected), errors=errors)


if __name__ == "__main__":
    results = []
    with study() as root:
        previous = 1
        for copies in (1, 10, 50):
            multiply(root, previous, copies)
            results.append(measure(39 * copies))
            previous = copies
    print(json.dumps(dict(snapshot=STUDY, addresses=ADDRESSES, samples=3, results=results), indent=2))
    raise SystemExit(int(any(row["errors"] for row in results)))
