"""Read-only retrieval. A passage is an address and its rendered, attributable text."""
from dataclasses import dataclass, field
import re
import subprocess

import records as R
import timeline


STOPWORDS = frozenset(
    "a an and the of to it is are can why what how might would could does do did "
    "or from which when who was were will should this that in on for".split()
)
WORD = re.compile(r"\b[a-z]-[0-9]{4}\b|\w+")
RECORD_ADDRESS = re.compile(r"([a-zA-Z]-[0-9]{4})([#@]\S*)?")


@dataclass
class Selection:
    required: dict = field(default_factory=dict)
    optional: dict = field(default_factory=dict)
    omitted: dict = field(default_factory=dict)
    more: str = ""

    def add(self, address, text, *, optional=False):
        if not optional:
            self.optional.pop(address, None)
        if address not in self.required:
            (self.optional if optional else self.required)[address] = text


def words(s):
    return set(WORD.findall(s.casefold()))


def label(rec):
    f = rec["fields"]
    return f"{rec['id']} {f.get('status') or f.get('reading_level', '?')}"


def rank(g, query):
    """Match identifiers and phrases first. Body hits point at the matching section."""
    q = query.casefold().strip()
    terms = words(q)
    if not terms:
        raise ValueError("supply search words or a record ID")
    terms = terms - STOPWORDS or terms
    matches = []
    for ident, rec in g.records.items():
        title = rec["fields"].get("title", "")
        best = (0, "", "")
        for key, text, weight in [("", ident, 8), ("@title", title, 4)] + [
                ("#" + name, body, 1) for name, body in g.sections[ident].items()]:
            hit = terms.intersection(words(text))
            heading = terms.intersection(words(key.replace("-", " "))) if key.startswith("#") else set()
            if hit or heading:
                score = (len(hit | heading) * 10 + weight * 4 + bool(heading) * 2 +
                         20 * (q in text.casefold()) + 100 * (q == ident.casefold() and not key))
                best = max(best, (score, key, ",".join(sorted(hit | heading))))
        if best[0]:
            matches.append((-best[0], ident, best[1], best[2]))
    return sorted(matches)


def find(g, query, limit, offset=0):
    """Resolve an exact address or return a page of ranked evidence locations."""
    term = query.strip()
    result = Selection()
    match = RECORD_ADDRESS.fullmatch(term)
    if match or term.startswith("proofs/"):
        address = match[1].upper() + (match[2] or "") if match else term
        g.get(address)  # Apply the same alias, collision and path checks as a read.
        if not offset:
            if match:
                f = g.records[match[1].upper()]["fields"]
                status = f.get("status") or f.get("reading_level", "?")
                result.add(address, f"{address} {status} | {R.one_line(f.get('title'), 110)}")
            else:
                result.add(address, address + " | proof")
        return result
    rows = rank(g, term)[offset:]
    # Keep competing titles together. Defer lower-ranked body mentions to
    # subsequent pages. A body-only search can use the whole first page.
    count = min(limit, len(rows))
    if not offset and rows:
        title_scores = [score for score, _, key, _ in rows if key == "@title"]
        if title_scores:
            threshold = max(title_scores)
            for n, (score, _, _, _) in enumerate(rows[:count]):
                if score > threshold:
                    result.omitted["lower rank"] = len(rows) - n
                    count = n
                    break
    if not result.omitted and count < len(rows):
        result.omitted["limit"] = len(rows) - count
    for _, ident, key, hit in rows[:count]:
        rec = g.records[ident]
        result.add(ident + key, f"{label(rec)} {key or 'id'} {hit}\t"
                   f"{R.one_line(rec['fields'].get('title'), 110)}", optional=bool(result.required))
    return result


def context(g, ident):
    if ident not in g.records:
        raise ValueError("unknown record " + ident)
    root = g.records[ident]
    selected = Selection()
    seen = set()

    def add(ident, *, related=False):
        if ident in seen:
            return
        seen.add(ident)
        rec = g.records[ident]
        f = rec["fields"]
        sections = g.sections[ident]
        kind = rec["kind"]
        if kind == "claim":
            for premise in R.aslist(rec, "assumes"):
                add(premise)
            parts = [label(rec) + " | " + sections.get("statement", "(missing statement)")]
            refs = []
            if R.aslist(rec, "assumes"):
                refs.append("assumes " + ", ".join(R.aslist(rec, "assumes")))
            proof = g.proof(ident)
            if proof:
                refs.append(proof)
            refs.extend(R.aslist(rec, "evidence"))
            for source in R.aslist(rec, "sources"):
                refs.append("source " + source + " read as " + g.records[source]["fields"].get("reading_level", "?"))
            if refs:
                parts.append("  " + " | ".join(refs))
            if R.aslist(rec, "sources"):
                parts.append("  " + f.get("statement_check", "not compared") + " | " +
                             sections.get("evidence", ""))
            selected.add(ident + "#statement", "\n".join(parts))
            for key in ("alternative-explanation", "against-the-source", "what-would-end-it"):
                if not sections.get(key):
                    continue
                address = ident + "#" + key
                # Preserve competing readings of testimony. A question with multiple
                # precise results can link to their individual falsifiers on demand.
                critical = ident == root["id"] or (key == "alternative-explanation" and
                            (related or f.get("status") in ("reported", "withdrawn", "refuted")))
                selected.add(address, address + " | " + sections[key], optional=not critical)
            return
        selected.add(ident, label(rec) + " | " + f.get("title", ""))
        if kind == "question":
            answers = R.aslist(rec, "answered_by")
            for target in answers:
                if g.records[target]["kind"] == "iteration" and len(answers) > 1:
                    selected.more = target + "#method"
                    continue
                add(target)
            if not answers:
                # The author's mentions identify possible witnesses, never a proof.
                witnesses = set(g.mentions.get(ident, []))
                topic = {w for w in words(f.get("title", "")) if len(w) > 4}
                for other, claim in sorted(g.records.items()):
                    if claim["kind"] == "claim" and (
                            other in witnesses or ident in g.mentions.get(other, []) or
                            (witnesses.intersection(R.aslist(claim, "sources")) and
                             topic.intersection(words(claim["fields"].get("title", "") + " " +
                                                      g.sections[other].get("statement", ""))))):
                        add(other, related=True)
            # Keep current limitations after the proposed work. A proposed check
            # must not look like the last word on what has actually been verified.
            keys = ["where-it-stands"] if answers else ["the-question", "what-would-close-it", "where-it-stands"]
            for name in ("blocks", "blocked_by"):
                if R.aslist(rec, name):
                    selected.add(ident + "@" + name, g.get(ident + "@" + name))
        else:
            keys = {"task": ("the-item", "where-it-stands"), "decision": ("decision", "reversal-condition"),
                    "iteration": ("result", "decision", "what-it-opens"),
                    "source": ("what-it-is", "what-was-taken-from-it", "limits")}[kind]
            if kind == "iteration" and f.get("question"):
                selected.add(ident + "@question", g.get(ident + "@question"))
        for key in keys:
            body = sections.get(key, "")
            if body:
                address = ident + "#" + key
                if key == "where-it-stands" and f.get("status") in ("answered", "closed", "done"):
                    updates = re.split(r"\n\n(?=\d{4}-\d{2}-\d{2}\. )", body)
                    if len(updates) > 1:
                        selected.omitted["earlier updates"] = len(updates) - 1
                        body = updates[-1]
                selected.add(address, address + " | " + body)

    add(ident)
    if selected.more:
        selected.omitted["method"] = 1
    return selected


def working_state():
    try:
        proc = subprocess.run(["git", "status", "--porcelain=v1", "--branch"],
                              cwd=R.ROOT, capture_output=True, encoding="utf-8", errors="replace")
        if not proc.returncode:
            branch, *paths = proc.stdout.splitlines()
            return f"{branch.removeprefix('## ')} | {len(paths)} changed paths"
    except (OSError, ValueError):
        pass
    return "unknown | changes unknown"


def start(g, focus):
    out = Selection()
    out.add("project", f"branch {working_state()} | {len(g.records)} records")
    scores = {i: -score for score, i, _, _ in rank(g, focus)} if focus else {}
    work, blocked, decisions, reversals = [], [], [], []
    for ident, rec in g.records.items():
        f = rec["fields"]
        status = f.get("status")
        if status in ("withdrawn", "refuted", "superseded"):
            reversals.append(label(rec))
        if rec["kind"] == "iteration" and status == "running":
            out.add(ident, f"running {ident} | {f.get('question')} | {f.get('title')}")
        if rec["kind"] == "decision" and status == "accepted":
            decisions.append(ident)
        if rec["kind"] in ("task", "question") and status in ("open", "proposed"):
            (work if R.aslist(rec, "needs") == ["data"] and not R.aslist(rec, "blocked_by")
             else blocked).append(ident)
    out.add("reversals", "overturned " + (", ".join(reversals) or "none"))
    if decisions:
        current = max(decisions, key=lambda i: (scores.get(i, 0), i))
        rec = g.records[current]
        out.add(current, current + " scope | " + rec["fields"]["title"])
    else:
        out.add("scope", "scope undecided")
    for group, items in (("blocked", blocked), ("next", work)):
        if group == "next" and focus:
            scoped = [i for i in items if i in scores]
            if len(scoped) < len(items):
                out.omitted["outside focus"] = len(items) - len(scoped)
            items = scoped
        if not items:
            out.add(group, group + (" none in focus" if group == "next" and focus else " none"))
            continue
        def priority(i):
            rec = g.records[i]
            return (-scores.get(i, 0), rec["kind"] != "task", rec["fields"]["status"] != "open", i)
        for n, ident in enumerate(sorted(items, key=priority)):
            rec = g.records[ident]
            needs = R.aslist(rec, "needs") + R.aslist(rec, "blocked_by")
            if n < 3:
                out.add(ident, f"{group} {label(rec)} {','.join(needs)} | {rec['fields']['title']}",
                        optional=n > 0)
        if len(items) > 3:
            out.omitted[group] = len(items) - 3
    out.add("work", f"{len(work)} actionable, {len(blocked)} blocked | more: work or context ID")
    return out


def events(g, first=None, last=None, cutoff=None):
    if first and last and first > last:
        raise ValueError("--from must precede or equal --to")
    rows = [r for r in g.records.values() if r["kind"] == "claim"]
    out = Selection()
    for rec in timeline.steps(rows, cutoff):
        f = rec["fields"]
        lo, hi = timeline.bounds(f["event"])
        if (first and hi is not None and hi < first) or (last and lo > last):
            continue
        out.add(rec["id"], " | ".join((timeline.period(f), label(rec), f["title"],
                                     f["basis"] + " " + f["witness"], ", ".join(R.aslist(rec, "sources")))))
    if cutoff is not None:
        # A second view can follow a full timeline in the same conversation.
        summary = f"As of {cutoff}: {len(out.required)} qualifying records (event and witness both dated by cutoff)"
        out.required = {"cutoff": summary, **out.required}
    elif not out.required:
        out.add("empty", "No matching dated observations in this collection.")
    return out
