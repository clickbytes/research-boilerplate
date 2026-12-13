"""Chronology projected from claims. The year of the event and the year of the
document are independent of when a researcher accessed or checked the text.
"""

from html import escape
import os
import re
from string import Template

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
        if f.get("figure") and (not R.aslist(rec, "reconstructions") or not os.path.isfile(R.path(f["figure"]))):
            state.err("evidence", path, "a figure needs a reconstruction and an existing image file")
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


def visible_since(fields):
    """First year that includes both the event and the evidence for it."""
    end = bounds(fields["event"])[1]
    witness = None if fields["witness"] == "undated" else bounds(fields["witness"])[1]
    return max(end, witness) if end and witness else None


def steps(claims, cutoff=None):
    """Earliest possible event first. Ties have no implied historical order."""
    rows = []
    for rec in claims:
        f = rec["fields"]
        if "event" not in f:
            continue
        start, _ = bounds(f["event"])
        if cutoff is not None:
            last = visible_since(f)
            if last is None or last > cutoff:
                continue
        rows.append((start, rec["id"], rec))
    return [rec for _, _, rec in sorted(rows)]


def period(f):
    return f.get("period") or f["event"].replace("..", "–")


def page(k):
    """Local reader. Only verified date bounds can appear in the dated view."""
    sources = {r["id"]: r for r in k["source"]}
    claims = {r["id"]: r for r in k["claim"]}
    rows = steps(k["claim"])
    entries = []
    for rec in rows:
        f, body, ident = rec["fields"], rec["body"], rec["id"]
        year = visible_since(f) or ""
        links = []
        for sid in R.aslist(rec, "sources"):
            src = sources[sid]
            links.append('<a href="../%s">%s</a>' % (escape(src["path"]), escape(sid)))
            for label, url in re.findall(r"\[([^]]+)\]\((https://[^)]+)\)", R.section(src["body"], "What it is") or ""):
                links.append('<a href="%s">%s ↗</a>' % (escape(url), escape(label)))
        proofs = []
        for key in R.aslist(rec, "reconstructions"):
            result = claims[key]
            link = result["fields"].get("proof") or result["path"]
            proofs.append('<p><a href="../%s">%s · %s</a> %s</p>' % (
                escape(link), escape(key), escape(result["fields"]["status"]),
                escape(R.section(result["body"], "Statement") or "")))
        if proofs:
            proofs.insert(0, "<h4>Modern reconstruction</h4>")
            if f.get("figure"):
                proofs.append('<img src="../%s" alt="%s">' % (escape(f["figure"]), escape(f["title"])))
        content = [escape(R.section(body, name) or "") for name in (
            "Statement", "Argument", "Alternative explanation", "Evidence")]
        entries.append(
            '<article id="%s" data-year="%s" data-kind="%s"><aside>%s</aside><section>'
            '<small><a href="../%s">%s</a> · %s · %s · witness %s</small>'
            '<h2>%s</h2><p>%s</p><p>%s</p>'
            '<div class="modern">%s</div>'
            '<details><summary>Limits and sources</summary><p>%s</p><p><em>%s</em></p>'
            '<footer>%s</footer></details></section></article>' % (
                escape(ident), year, escape(f["basis"]), escape(period(f)), escape(rec["path"]),
                escape(ident), escape(f["status"]), escape(f["basis"]), escape(f["witness"]),
                escape(f["title"]), *content[:2], "".join(proofs), *content[2:], " · ".join(links)))
    title = R.read_text(R.path("tools", "readme-template.md")).splitlines()[0].removeprefix("# ")
    return Template(R.read_text(R.path("tools", "timeline-template.html"))).substitute(
        title=escape(title), entries="\n".join(entries),
        year=max(bounds(r["fields"]["event"])[0] for r in rows))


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
