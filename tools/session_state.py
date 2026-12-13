"""Compact working state and complete work queues from one record snapshot."""
from collections import Counter
import os
from pathlib import Path
import subprocess

import records as R
from retrieve import Selection, label, rank
from workqueue import classify, detail, priority, programme_order


def working_state():
    """Only inspect the checkout that owns these records, including linked worktrees."""
    if Path(R.ROOT, ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "--no-optional-locks", "status", "--porcelain=v2", "--branch"],
                cwd=R.ROOT, capture_output=True, encoding="utf-8", errors="replace",
                env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0"))
            if proc.returncode == 0:
                lines = proc.stdout.splitlines()
                headers = dict(line[2:].split(" ", 1) for line in lines if line.startswith("# branch."))
                branch = headers["branch.head"]
                head = headers["branch.oid"]
                changed = sum(not line.startswith("# ") for line in lines)
                revision = "" if head == "(initial)" else " @" + head[:8]
                return f"{branch}{revision} | {changed} changed paths"
        except (OSError, KeyError, ValueError):
            pass
    return "unknown | changes unknown"


def available(rel):
    path = Path(R.ROOT).resolve() / rel
    return path.is_file() and path.resolve() == path


def project():
    """Archived and synthetic collections can legitimately lack release metadata."""
    version = R.version() if available("pyproject.toml") else ""
    if not version:
        return "version unknown"
    if not available("CHANGELOG.md"):
        return f"version {version}, release unknown"
    log = R.changelog()
    releases = R.released(log)
    last = "no releases"
    if releases:
        number, date, _ = releases[0]
        last = f"last release {number} ({date})"
    return f"version {version} {R.state(version, log)} | {last}"


def order():
    if not available("HYPOTHESIS.md"):
        return {}
    return programme_order(R.read_text(R.path("HYPOTHESIS.md")))


def work_line(item):
    return f"{label(item.rec)} {detail(item)} | {item.rec['fields'].get('title', '')}"


def work(g, state=None, limit=None, offset=0):
    """Attach the full group count to its first visible row on each page."""
    queue = classify(g.records)
    result = Selection()
    groups = [state] if state else ["actionable", "active", "blocked"]
    counts = Counter(item.state for item in queue)
    programme = order()
    rows = sorted((item for item in queue if item.state in groups),
                  key=lambda item: (groups.index(item.state), priority(item, programme)))
    page = rows[offset:None if limit is None else offset + limit]
    previous = None
    for item in page:
        if item.state != previous:
            previous = item.state
            result.headers[item.ident] = (item.state, f"{item.state} ({counts[item.state]})")
        result.add(item.ident, "  " + work_line(item), optional=bool(result.required))
    remaining = len(rows) - offset - len(page)
    if remaining > 0:
        result.omitted["limit"] = remaining
    if not rows:
        for group in groups:
            result.add(group, f"{group} (0)")
    return result


def start(g, focus=""):
    """Reserve critical facts before optional titles. The full brief remains available."""
    out = Selection()
    out.add("project", f"branch {working_state()} | {project()} | {len(g.records)} records")
    scores = {i: -score for score, i, _, _ in rank(g, focus)} if focus else {}
    records = list(g.records.values())
    counts = Counter(rec["kind"] for rec in records)
    fallen, decisions, iterations = [], [], []
    for rec in records:
        status = rec["fields"].get("status")
        if ((rec["kind"] == "claim" and status in ("withdrawn", "refuted")) or
                (rec["kind"] == "decision" and status == "superseded")):
            target = rec["fields"].get("superseded_by")
            fallen.append(label(rec) + (f" by {target}" if target else ""))
        if rec["kind"] == "iteration" and status in ("planned", "running"):
            iterations.append(rec)
        if rec["kind"] == "decision" and status == "accepted":
            decisions.append(rec)
    out.add("reversals", "overturned " + (", ".join(fallen) or "none"))
    queue = classify(g.records)
    totals = Counter(item.state for item in queue)
    open_counts = Counter(item.rec["kind"] for item in queue)
    out.add("counts", f"{counts['claim']} claims, {counts['source']} sources, "
            f"{len(decisions)}/{counts['decision']} decisions in force, {counts['iteration']} iterations | "
            f"open {open_counts['question']}/{counts['question']} questions, "
            f"{open_counts['task']}/{counts['task']} tasks")
    if decisions:
        rec = max(decisions, key=lambda r: (scores.get(r["id"], 0), r["fields"].get("date", ""), r["id"]))
        out.add(rec["id"], f"{rec['id']} decision | {rec['fields'].get('title', '')}")
    else:
        out.add("scope", "scope undecided")

    active = {item.ident: item for item in queue if item.state == "active"}
    for rec in iterations:
        f = rec["fields"]
        question = f.get("question", "")
        item = active.get(question)
        reason = " blocked by " + ", ".join(item.reasons) if item and item.reasons else ""
        out.add(rec["id"], f"{label(rec)} {question}{reason} | {f.get('title', '')}")
    programme = order()
    for state, group in (("blocked", "blocked"), ("actionable", "next")):
        items = [item for item in queue if item.state == state]
        if state == "actionable" and focus:
            selected = [item for item in items if item.ident in scores]
            if len(items) > len(selected):
                out.omitted["outside focus"] = len(items) - len(selected)
            items = selected
        if not items:
            empty = "none in focus" if group == "next" and focus else "none"
            out.add(group, f"{group} {empty}" + (" in queue" if group == "blocked" else ""))
            continue
        ranked = sorted(items, key=lambda item: priority(item, programme, scores))
        for index, item in enumerate(ranked[:3]):
            out.add(item.ident, group + " " + work_line(item), optional=index > 0)
        if len(items) > 3:
            out.omitted[group] = len(items) - 3
    out.add("work", f"{totals['actionable']} actionable, {totals['blocked']} blocked in queue, "
            f"{totals['active']} active | more: work or context ID")
    return out
