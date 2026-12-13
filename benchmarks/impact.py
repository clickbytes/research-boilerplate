"""Compare returned impact text from the same engine, counting the final LF.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/impact.py

The full route uses --paths to reproduce the previous format. Synthetic sizes
include the starting claim, so each complete chain has one fewer result row.
"""

import json
from pathlib import Path
from statistics import median
import tempfile
from timeit import repeat
from unittest.mock import patch

import tiktoken

from scale import Graph, R, STUDY, query, study


def expand(start, compact):
    """Rebuild every path from its previously returned parent, preserving row order."""
    paths = {start: start}
    lines = []
    for row in compact.splitlines():
        if row.startswith("omitted "):
            lines.append(row + "\n")
            continue
        label, edge, status = row.split(" | ")
        source, relation, parent = edge.split()
        if source in paths or parent not in paths:
            raise ValueError(f"duplicate result or unavailable parent: {row}")
        paths[source] = f"{source} {relation} {paths[parent]}"
        lines.append(f"{label} | {paths[source]} | {status}\n")
    return "".join(lines)


def measure(encoding, graph, fixture, start, depth):
    if graph.errors:
        raise ValueError(graph.errors[0])
    args = [start, "--depth", str(depth)]
    full = query.execute("impact", [*args, "--paths"], graph=graph)
    compact = query.execute("impact", args, graph=graph)
    frontier = set()
    expected = graph.impact(start, depth, frontier=frontier)
    footer = f"omitted {len(frontier)} unexpanded | more --depth {depth + 1}\n" if frontier else ""
    if not expected or full != "\n".join(expected) + "\n" + footer:
        raise ValueError(f"{start}: full output disagrees with Graph.impact")
    if not compact.endswith("\n") or expand(start, compact) != full:
        raise ValueError(f"{start}: reconstructed output differs from full paths")
    if fixture == "chain":
        edges = [f"review | C-{i:04d} assumes C-{i-1:04d} | derived" for i in range(2, depth + 2)]
        if compact.splitlines() != edges:
            raise ValueError(f"{depth}: unexpected chain length, order, edge or status")

    def counts(text, flags):
        samples = repeat(lambda: query.execute("impact", [*args, *flags], graph=graph),
                         repeat=7, number=10)
        return dict(tokens=len(encoding.encode_ordinary(text)), bytes=len(text.encode("utf-8")),
                    median_ms=round(1000 * median(samples) / 10, 3))

    return dict(fixture=fixture, records=len(graph.records), start=start, depth=depth,
                rows=len(expected), full_paths=counts(full, ["--paths"]), compact=counts(compact, []))


def measure_chain(encoding, size):
    with tempfile.TemporaryDirectory() as root, patch.object(R, "ROOT", root):
        folder = Path(root) / "claims"
        folder.mkdir()
        for i in range(1, size + 1):
            ident = f"C-{i:04d}"
            parent = f"C-{i-1:04d}" if i > 1 else ""
            status = "derived" if parent else "assumed"
            text = (f"---\nid: {ident}\nkind: claim\ntitle: Step {i}\nstatus: {status}\n"
                    f"assumes: [{parent}]\n---\n\n## Statement\n\nSynthetic step {i}.\n")
            (folder / f"{ident}.md").write_text(text, encoding="utf-8")
        return measure(encoding, Graph(), "chain", "C-0001", size - 1)


if __name__ == "__main__":
    enc = tiktoken.get_encoding("o200k_base")
    with study():
        graph = Graph()
        runs = [measure(enc, graph, "Newton", start, 2) for start in ("C-0012", "S-0004")]
    runs.extend(measure_chain(enc, size) for size in (10, 100, 500))
    print(json.dumps(dict(snapshot=STUDY, encoding=enc.name, results=runs), indent=2))
