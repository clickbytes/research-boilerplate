"""Classify open work once for the CLI and the generated views."""

from collections import defaultdict
from dataclasses import dataclass
import re

import records as R


@dataclass(frozen=True)
class Item:
    ident: str
    rec: dict
    state: str
    reasons: tuple[str, ...]
    iterations: tuple[str, ...]


def _reasons(rec, settled):
    fields = rec["fields"]
    needs = R.aslist(rec, "needs")
    reasons = [n for n in R.NEEDS if n != "data" and n in needs]
    if not needs:
        reasons.append("missing needs")
    elif not isinstance(fields.get("needs"), list) or any(n not in R.NEEDS for n in needs):
        reasons.append("invalid needs")
    if rec["kind"] == "task":
        if fields.get("sort") not in R.KINDS["task"]["enums"]["sort"]:
            reasons.append("invalid sort")
        if fields.get("sort") == "decide" and "author" not in reasons:
            reasons.append("author")
        if fields.get("sort") == "blocked":
            reasons.append("blocked")
    # Direct unresolved links suffice, even when two questions block each other.
    reasons.extend(sorted(set(R.aslist(rec, "blocked_by")) - settled))
    return tuple(reasons)


def classify(records) -> list[Item]:
    """Keep active questions separate from candidates for a new iteration."""
    active = defaultdict(list)
    settled = set()
    for ident, rec in records.items():
        fields = rec["fields"]
        if rec["kind"] == "iteration" and fields.get("status") in ("planned", "running"):
            question = fields.get("question")
            if isinstance(question, str):
                active[question].append(ident)
        if rec["kind"] == "question" and fields.get("status") in ("answered", "closed"):
            settled.add(ident)

    items = []
    for ident, rec in sorted(records.items()):
        kind, status = rec["kind"], rec["fields"].get("status")
        if not ((kind == "task" and status == "open") or
                (kind == "question" and status in ("open", "proposed"))):
            continue
        iterations = tuple(sorted(active.get(ident, ()))) if kind == "question" else ()
        reasons = _reasons(rec, settled)
        state = "active" if iterations else "blocked" if reasons else "actionable"
        items.append(Item(ident, rec, state, reasons, iterations))
    return items


def programme_order(text):
    """Rank leading IDs and inclusive ranges only, ignoring mentions in the rationale."""
    entries = re.compile(r"^[ \t]*(?:(?:\d+[.)]|[-*+])[ \t]+)?\[?Q-(\d{4})\b"
                         r"(?:[ \t]+through[ \t]+Q-(\d{4})\b)?", re.M)
    order = {}
    for first, last in entries.findall(R.section(text, "What remains") or ""):
        start, stop = int(first), int(last or first)
        step = 1 if start <= stop else -1
        for n in range(start, stop + step, step):
            order.setdefault(f"Q-{n:04d}", len(order))
    return order


def priority(item, order, scores=None):
    """Use one ordering for the next eligible question in the brief and CLI."""
    return (-(scores or {}).get(item.ident, 0), item.rec["kind"] != "task",
            order.get(item.ident, len(order)), item.rec["fields"]["status"] != "open", item.ident)


def detail(item):
    """Expose external needs, unresolved questions and existing iterations once."""
    return ", ".join(item.iterations + item.reasons) or "data"
