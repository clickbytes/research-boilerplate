"""Read the evidence behind one question, or the complete reverse review list.

Cursors carry only a position and a fingerprint. The checkout is always read again.
"""

import hashlib
import json
import os
from pathlib import Path
import re

import delta
from graph import PremiseCycle, premise_order
import records as R
import retrieve


def evidence(g, ident, details=False):
    """Reuse the context traversal, including shared premises and disputed accounts."""
    base = retrieve.context(g, ident)
    rows = dict(base.required)
    root = g.records[ident]
    answers = R.aslist(root, "answered_by") if root["kind"] == "question" else []
    sources = {}
    if root["kind"] == "question":
        if answers:
            rows[ident] += " | answered_by " + ", ".join(answers)
        else:
            rows[ident] += " | no recorded answer | related records are leads"
        for target in g.mentions[ident]:
            if g.records[target]["kind"] == "source":
                sources[target] = "mention only"

    def section(owner, key, *, required=False):
        address = owner + "#" + key
        body = g.sections[owner].get(key)
        if body:
            rows.setdefault(address, address + " | " + body)
        elif required:
            rows[address] = address + " | missing"

    # Every linked claim has exactly one statement in context. Record the
    # challenge and proof once, even in a diamond with several parents.
    for address in base.required:
        claim, _, key = address.partition("#")
        if key != "statement":
            continue
        rec = g.records[claim]
        for source in R.aslist(rec, "sources"):
            sources[source] = "source"
        links = R.aslist(rec, "reconstructions")
        if links:
            rows[address] += "\n  reconstruction only " + ", ".join(links)
        proof = g.proof(claim)
        if proof and proof not in rows:
            rows[proof] = (g.get(proof) if "#" in proof else
                           proof + "\n" + g.proof_texts[proof].strip())
        if not proof and not R.aslist(rec, "sources"):
            section(claim, "evidence")
        section(claim, "alternative-explanation")
        section(claim, "what-would-end-it", required=True)
        if details:
            section(claim, "against-the-source")

    for source, role in sources.items():
        key = source + "#limits"
        body = g.sections[source].get("limits") or "(limits missing)"
        rows[key] = f"{key} | {role} {R.record_status(g.records[source])} | {body}"
        if details:
            section(source, "what-was-taken-from-it")

    if root["kind"] == "question":
        section(ident, "the-question")
        section(ident, "what-would-close-it")
    if details or root["kind"] == "iteration":
        for target in [ident, *answers]:
            if g.records[target]["kind"] == "iteration":
                rec = g.records[target]
                rows.setdefault(target, retrieve.label(rec) + " | " + rec["fields"].get("title", ""))
                for key in ("prediction", "method", "result", "decision", "what-it-opens"):
                    section(target, key)
        if "where-it-stands" in g.sections[ident]:
            key = ident + "#where-it-stands"
            rows[key] = key + " | " + g.sections[ident]["where-it-stands"]
    return rows


def reverse(g, ident):
    """Keep the preferred path and every other review edge, without enumerating paths."""
    rows = {}
    parents = {ident}
    for line in g.impact(ident, len(g.records), compact=True):
        label, edge, _ = line.split(" | ")
        source = edge.split()[0]
        rows[source] = line
        if label == "review":
            parents.add(source)
    for source, line in rows.items():
        if source not in parents:
            continue
        _, field, target = line.split(" | ")[1].split()
        others = [name + " " + ref for name, targets in g.edges[source].items()
                  if name not in ("blocks", "superseded_by", "reconstructions")
                  for ref in targets if ref in parents and (name, ref) != (field, target)]
        if others:
            rows[source] += " | also " + ", ".join(others)
    roots = (i for i in [ident, *rows] if i in parents and g.records[i]["kind"] == "claim")
    try:
        premise_order(g.records, roots, set(), within=parents)
    except PremiseCycle as exc:
        rows["warning"] = "review " + str(exc)
    return rows


def selection(g, args):
    if g.errors:
        raise ValueError("invalid graph, run validate: " + g.errors[0])
    if args.reverse:
        # Settle priorities before paging. A later path may promote an early
        # mention to a review, and a page must never invalidate a previous one.
        return reverse(g, args.ident)
    return evidence(g, args.ident, args.details)


def page(g, args, fits, unit, dumps, pack, schema):
    """Pack only whole passages. Completeness here refers to this reading list."""
    rows = list(selection(g, args).items())
    total, start = len(rows), 0
    if args.resume is not None or args.limit or args.max_bytes or args.budget:
        scope = ["review/1", os.path.normcase(str(Path(R.ROOT).resolve())), delta.checkout(),
                 g.revision, args.ident, args.reverse, args.details, args.json]
        digest = hashlib.sha256(dumps(scope).encode())
        for row in rows:
            digest.update(json.dumps(row, ensure_ascii=False).encode())
        fingerprint = digest.digest()

        def cursor(position):
            suffix = hashlib.sha256(fingerprint + str(position).encode()).hexdigest()[:20]
            return f"{position}-{suffix}"

        if args.resume is not None:
            match = re.fullmatch(r"([1-9][0-9]{0,9})-[0-9a-f]{20}", args.resume)
            if not match or int(match[1]) >= total or cursor(int(match[1])) != args.resume:
                raise ValueError("stale or invalid review cursor, restart without --resume")
            start = int(match[1])

    count = min(total - start, args.limit or total)

    def render(n):
        end = start + n
        remaining = total - end
        passages = dict(rows[start:end])
        more = "--resume " + cursor(end) if remaining else None
        if args.json:
            return dumps(dict(schema=schema, command="review", revision=g.revision, complete=not remaining,
                              accounting=unit, passages=passages, omitted={"pending": remaining} if remaining else {},
                              continuation=more, next=rows[end][0] if remaining else None)) + "\n"
        if remaining:
            footer = f"partial | {remaining} pending | next {rows[end][0]} | {more}"
        else:
            footer = "end of review list" if args.reverse else "end of evidence list"
        if args.budget:
            footer += " | " + unit
        return "\n".join([*passages.values(), footer]) + "\n"

    if not (args.budget or args.max_bytes):
        return render(count)
    # The last page drops its cursor. Try it even when the previous page
    # would exceed the cap, without serializing an arbitrarily large tail.
    if count == total - start and sum(len(value) for _, value in rows[start:]) <= (
            args.max_bytes or args.budget * 128):
        full = render(count)
        if fits(full):
            return full
    n = pack(count, lambda size: size > 0 and fits(render(size)))
    if not n:
        target = rows[start][0] if start < total else args.ident
        raise ValueError(f"incomplete: increase the limit to read {target} with review metadata")
    return render(n)
