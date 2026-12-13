"""Read-only dependency, contradiction-candidate and history exports.

This module describes recorded links; it does not adjudicate claims.
"""
import argparse
from collections import defaultdict, deque
from html import escape
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import graph
import records as R

SCHEMA = "researchgraph-explore/1"
_CONTRARY = re.compile(r"\b(against|contrary|counterevidence|refut(?:e|es|ed|ation))\b", re.I)


def _node(rec):
    f = rec["fields"]
    return {"id": rec["id"], "kind": rec["kind"], "title": f.get("title", ""),
            "status": R.record_status(rec), "path": rec["path"]}


def graph_data(index):
    nodes = [_node(index.records[i]) for i in sorted(index.records)]
    edges = []
    for source in sorted(index.edges):
        for relation in sorted(index.edges[source]):
            for target in index.edges[source][relation]:
                if target in index.records:
                    edges.append({"source": source, "target": target, "relation": relation})
    shared = []
    users = defaultdict(list)
    for rec in index.records.values():
        if rec["kind"] == "claim":
            for assumption in R.aslist(rec, "assumes"):
                if assumption in index.records:
                    users[assumption].append(rec["id"])
    for ident, dependents in sorted(users.items()):
        if len(dependents) > 1:
            shared.append({"assumption": ident, "used_by": sorted(dependents)})
    return {"schema": SCHEMA, "revision": index.revision, "nodes": nodes, "edges": edges,
            "shared_assumptions": shared, "errors": sorted(index.load_errors)}


def contradiction_candidates(index):
    """Only explicit labeled links count; the output is a review queue, not a verdict."""
    found = []
    for ident, rec in sorted(index.records.items()):
        for line in R.prose_lines(rec["body"]):
            text = line[0]
            for label, target in re.findall(r"\[([^]]+)\]\(([^)#]+)(?:#[^)]*)?\)", text):
                if not _CONTRARY.search(label):
                    continue
                match = R.ID_RE.search(target)
                if match and match[0] in index.records:
                    found.append({"claim": ident, "candidate": match[0], "label": label.strip(),
                                  "basis": "explicit contrary-evidence link",
                                  "interpretation": "candidate for human review; no truth status inferred"})
    return found


def gaps(index):
    out = []
    for ident, rec in sorted(index.records.items()):
        f = rec["fields"]
        if rec["kind"] == "claim":
            if f.get("status") in ("open", "assumed"):
                out.append({"id": ident, "gap": "status " + f["status"]})
            if f.get("status") in ("reported", "checked", "reproduced", "computed") and not R.aslist(rec, "sources"):
                out.append({"id": ident, "gap": "no linked sources for externally reported/comparable claim"})
            if f.get("statement_check") in ("not found", "not compared", "found in part"):
                out.append({"id": ident, "gap": "source comparison " + f["statement_check"]})
        elif rec["kind"] == "source" and f.get("reading_level") == "not read":
            out.append({"id": ident, "gap": "source not read"})
    for problem in sorted(index.errors):
        out.append({"id": "", "gap": "graph integrity: " + problem})
    return out


def impact(index, ident, recursive=False):
    lines = index.impact(ident, depth=(10**9 if recursive else 2))
    return {"schema": SCHEMA, "root": ident, "recursive": bool(recursive),
            "items": [{"path": line} for line in lines]}


def _git(*args):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    try:
        return subprocess.run(["git", *args], cwd=R.ROOT, env=env, capture_output=True,
                              check=True).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError("cannot compare the requested local Git revisions") from exc


def diff_revisions(left, right):
    def resolve(revision):
        if not re.fullmatch(r"[\w@][\w./-]*(?:[~^][0-9]*)*", revision) or ".." in revision:
            raise ValueError("expected a single local Git revision")
        return _git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").strip()

    left_oid, right_oid = resolve(left), resolve(right)
    rows = []
    raw = _git("diff", "--name-status", "--no-renames", left_oid, right_oid, "--", "claims", "questions",
               "decisions", "tasks", "sources", "iterations", "proofs")
    for line in raw.splitlines():
        parts = line.split("\t")
        if len(parts) != 2 or not (parts[1].endswith(".md")):
            continue
        status, path = parts
        rows.append({"status": {"A": "added", "D": "deleted", "M": "changed"}.get(status, "changed"),
                     "path": path})
    # Include the support-relevant metadata present at each endpoint. Keep this
    # deliberately small and treat it as a change receipt, not a quality score.
    revisions = {}
    for rev in (left_oid, right_oid):
        tree = _git("ls-tree", "-r", "--name-only", rev, "--", "claims", "questions",
                    "decisions", "tasks", "sources", "iterations")
        snapshot = {}
        for path in tree.splitlines():
            if not path.endswith(".md") or not re.fullmatch(r"(?:claims|questions|decisions|tasks|sources|iterations)/[A-Z]-\d{4}\.md", path):
                continue
            try:
                raw = _git("show", f"{rev}:{path}")
                fields, body = R.parse(raw)
            except ValueError:
                continue
            if fields is None:
                continue
            kind = fields.get("kind")
            rel_fields = {"claim": ("assumes", "sources", "reconstructions"),
                          "question": ("answered_by", "blocks", "blocked_by"),
                          "iteration": ("question",), "decision": ("supersedes", "superseded_by")}.get(kind, ())
            snapshot[path] = {"id": fields.get("id", path.rsplit("/", 1)[-1][:-3]),
                              "status": fields.get("status", fields.get("reading_level", "")),
                              "links": {field: fields.get(field, []) for field in rel_fields},
                              "statement": R.one_line(R.section(body, "Statement"), 500)}
        revisions[rev] = snapshot
    for item in rows:
        path = item["path"]
        item["before"] = revisions[left_oid].get(path)
        item["after"] = revisions[right_oid].get(path)
    def edge_set(snapshot):
        return {(row["id"], relation, target)
                for row in snapshot.values() for relation, targets in row["links"].items()
                for target in (targets if isinstance(targets, list) else [targets]) if target}
    old_edges, new_edges = edge_set(revisions[left_oid]), edge_set(revisions[right_oid])
    fmt_edge = lambda edge: {"source": edge[0], "relation": edge[1], "target": edge[2]}
    return {"schema": SCHEMA, "from": left, "to": right, "changes": rows,
            "dependencies": {"added": [fmt_edge(e) for e in sorted(new_edges - old_edges)],
                             "removed": [fmt_edge(e) for e in sorted(old_edges - new_edges)]},
            "note": "recorded changes only; no truth or evidentiary sufficiency inferred"}


def export(data, fmt):
    if fmt == "json":
        return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2)
    nodes = data.get("nodes", [])
    edges = data.get("edges", [])
    if fmt == "graphml":
        out = ['<?xml version="1.0" encoding="UTF-8"?>', '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
               '<key id="kind" for="node" attr.name="kind" attr.type="string"/>',
               '<key id="title" for="node" attr.name="title" attr.type="string"/>',
               '<key id="relation" for="edge" attr.name="relation" attr.type="string"/>', '<graph edgedefault="directed">']
        for n in nodes:
            out.append(f'<node id="{escape(n["id"], quote=True)}"><data key="kind">{escape(n["kind"])}</data><data key="title">{escape(n["title"])}</data></node>')
        for i, e in enumerate(edges):
            out.append(f'<edge id="e{i}" source="{escape(e["source"], quote=True)}" target="{escape(e["target"], quote=True)}"><data key="relation">{escape(e["relation"])}</data></edge>')
        return "\n".join(out + ['</graph>', '</graphml>'])
    if fmt == "jsonld":
        context = {"rg": "https://researchgraph.example/vocab#", "id": "@id", "kind": "rg:kind",
                   "title": "rg:title", "status": "rg:status", "path": "rg:path",
                   "source": {"@id": "rg:source", "@type": "@id"},
                   "target": {"@id": "rg:target", "@type": "@id"}, "relation": "rg:relation"}
        graph_rows = [{"@id": "urn:researchgraph:record:" + n["id"], "kind": n["kind"],
                       "title": n["title"], "status": n["status"], "path": n["path"]} for n in nodes]
        graph_rows.extend({"@id": f"urn:researchgraph:edge:{i}",
                           "source": "urn:researchgraph:record:" + e["source"],
                           "target": "urn:researchgraph:record:" + e["target"],
                           "relation": e["relation"]} for i, e in enumerate(edges))
        return json.dumps({"@context": context, "@graph": graph_rows,
                           "schema": SCHEMA, "revision": data.get("revision", "")}, ensure_ascii=False, sort_keys=True, indent=2)
    if fmt == "mermaid":
        lines = ["graph LR"]
        for n in nodes:
            label = (n.get("title") or n["id"]).replace('"', "'").replace("\n", " ")
            lines.append(f'  {n["id"]}["{label}"]')
        for e in edges:
            lines.append(f'  {e["source"]} -->|{e["relation"]}| {e["target"]}')
        return "\n".join(lines)
    raise ValueError("format must be json, graphml, jsonld or mermaid")


def main(argv):
    parser = argparse.ArgumentParser(prog="explore")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("graph"); p.add_argument("--format", choices=("json", "graphml", "jsonld", "mermaid"), default="json")
    sub.add_parser("contradictions"); sub.add_parser("gaps")
    p = sub.add_parser("diff"); p.add_argument("left"); p.add_argument("right")
    p = sub.add_parser("impact"); p.add_argument("id"); p.add_argument("--recursive", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "diff": data = diff_revisions(args.left, args.right)
        else:
            index = graph.Graph()
            if args.command == "graph": data = graph_data(index); rendered = export(data, args.format)
            elif args.command == "contradictions": data = {"schema": SCHEMA, "candidates": contradiction_candidates(index)}
            elif args.command == "gaps": data = {"schema": SCHEMA, "gaps": gaps(index)}
            else: data = impact(index, args.id, args.recursive)
        print(rendered if args.command == "graph" else json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2))
        return 0
    except ValueError as exc:
        print(str(exc), file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
