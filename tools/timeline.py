"""Chronology projected from claims. The year of the event and the year of the
document are independent of when a researcher accessed or checked the text.
"""

import re

import records as R


def bounds(value):
    """Inclusive years. A trailing '..' leaves the upper bound open."""
    m = re.fullmatch(r"([0-9]{4})(?:\.\.([0-9]{4})?)?", str(value))
    if not m:
        raise ValueError("use YYYY, YYYY..YYYY or YYYY..")
    start = int(m[1])
    end = int(m[2]) if m[2] else (None if value.endswith("..") else start)
    if start == 0 or (end is not None and end < start):
        raise ValueError("expected positive years in chronological order")
    return start, end


def validate(state):
    for rec in state.of("claim"):
        f = rec["fields"]
        if not {"event", "witness", "basis", "period", "reconstructions"}.intersection(f):
            continue
        path = rec["path"]
        if f.get("type") != "observation" or not R.aslist(rec, "sources"):
            state.err("fields", path, "a historical step needs an observation and a source")
        if f.get("basis") not in ("document", "retrospective", "editorial"):
            state.err("fields", path, "basis must be document, retrospective or editorial")
        for field in ("event", "witness"):
            if field == "witness" and f.get(field) == "undated":
                continue
            try:
                bounds(f.get(field, ""))
            except ValueError as exc:
                state.err("fields", path, "%s: %s" % (field, exc))
        if str(f.get("event", "")).endswith("..") and not f.get("period"):
            state.err("fields", path, "give an open interval its source wording in period")
        for section in ("Evidence", "Argument", "Alternative explanation"):
            if not R.section(rec["body"], section):
                state.err("sections", path, "a historical step needs a nonempty " + section)


def steps(claims, cutoff=None):
    """Earliest possible event first. Ties have no implied historical order."""
    rows = []
    for rec in claims:
        f = rec["fields"]
        if "event" not in f:
            continue
        start, end = bounds(f["event"])
        if cutoff is not None:
            if end is None or end > cutoff or f["witness"] == "undated":
                continue
            _, last = bounds(f["witness"])
            if last is None or last > cutoff:
                continue
        rows.append((start, rec["id"], rec))
    return [rec for _, _, rec in sorted(rows)]


def period(f):
    return f.get("period") or f["event"].replace("..", "–")


def chapter(k, base):
    """Render the argument from the original records and link the modern proof separately."""
    claims = {r["id"]: r for r in k["claim"]}
    out = []
    for rec in steps(k["claim"]):
        f, body = rec["fields"], rec["body"]
        sources = " · ".join("[%s](%ssources/%s.md)" % (s, base, s) for s in R.aslist(rec, "sources"))
        out.extend([
            "### %s · %s" % (period(f), f["title"]), "",
            "[%s](%s%s) · %s · %s · witness %s · %s" % (
                rec["id"], base, rec["path"], f["status"], f["basis"], f["witness"].replace("..", "–"), sources),
            "", R.section(body, "Statement"), "", R.section(body, "Argument"), "",
            "**Limit.** " + R.section(body, "Alternative explanation"), "",
            "*Passage.* " + R.section(body, "Evidence"), "",
        ])
        for ident in R.aslist(rec, "reconstructions"):
            other = claims[ident]
            proof = other["fields"].get("proof")
            out.extend(["**Modern reconstruction** · [%s](%s%s) · %s%s" % (
                ident, base, other["path"], other["fields"]["status"],
                " · [Proof](%s%s)" % (base, proof) if proof else ""),
                "", R.section(other["body"], "Statement"), ""])
    return "\n".join(out).strip() or "No dated observation has been recorded yet."
