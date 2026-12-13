"""Records: Markdown files with a small frontmatter block. Standard library only.

A record is one file, `<folder>/<ID>.md`: `key: value` lines between two `---`
fences, lists written inline as `[a, b]`, then `## ` sections. That subset is all
the framework uses, so the tooling needs no YAML library.

This module is the one place that knows the kinds, their fields and their
sections. The validator, the generators and the command line all read it here:
two parsers of one fact is a defect, not a convenience.
"""

from contextlib import contextmanager
import io
import os
from pathlib import Path
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# What a question or a task needs before it can move. `data` is the only value
# that means the project can do it unaided.
NEEDS = ["data", "access", "laboratory", "field", "author", "person"]

# Which way a change cut for the hypothesis. Every changelog entry carries one.
DIRECTIONS = ["for", "against", "neutral"]

# How far a source was read. A claim may be compared only with a source read
# at least as an extract.
READ_ENOUGH = ["fulltext", "abstract", "extract"]

KINDS = {
    "claim": {
        "folder": "claims",
        "prefix": "C",
        "required": ["id", "kind", "title", "type", "status", "novelty",
                     "statement_check", "introduced", "sources", "assumes", "evidence"],
        "lists": ["sources", "assumes", "evidence", "reconstructions"],
        "enums": {
            "type": ["assumption", "observation", "computation", "theorem", "conjecture"],
            "status": ["assumed", "reported", "checked", "reproduced", "computed",
                       "derived", "open", "refuted", "withdrawn"],
            "novelty": ["known", "reformulation", "new", "unknown"],
            "statement_check": ["found", "found in part", "differs", "not found", "not compared"],
        },
        "sections": ["Statement", "Evidence", "Alternative explanation",
                     "What would end it", "Against the source"],
        "nonempty": ["Statement", "What would end it"],
    },
    "question": {
        "folder": "questions",
        "prefix": "Q",
        "required": ["id", "kind", "title", "status", "needs", "blocks",
                     "blocked_by", "answered_by", "introduced"],
        "lists": ["needs", "blocks", "blocked_by", "answered_by"],
        "enums": {"status": ["proposed", "open", "answered", "closed"]},
        "sections": ["The question", "What would close it", "Where it stands"],
        "nonempty": ["The question", "What would close it"],
    },
    "decision": {
        "folder": "decisions",
        "prefix": "D",
        "required": ["id", "kind", "title", "status", "date", "introduced", "supersedes"],
        "lists": ["supersedes"],
        # `formulation` is optional: a decision that reformulates the hypothesis says `changed`, and the
        # index of versions shows it. A decision that says nothing is read as `unchanged`.
        "enums": {"status": ["accepted", "superseded"], "formulation": ["changed", "unchanged"]},
        "sections": ["Context", "Decision", "Consequence", "Reversal condition"],
        "nonempty": ["Context", "Decision"],
    },
    "task": {
        "folder": "tasks",
        "prefix": "T",
        "required": ["id", "kind", "title", "status", "sort", "needs", "raised"],
        "lists": ["needs"],
        "enums": {
            "status": ["open", "done", "dropped", "superseded"],
            "sort": ["work", "decide", "blocked"],
        },
        "sections": ["The item", "Where it stands"],
        "nonempty": ["The item"],
    },
    "source": {
        "folder": "sources",
        "prefix": "S",
        "required": ["id", "kind", "title", "bibkey", "reading_level", "accessed"],
        "lists": [],
        "enums": {"reading_level": ["fulltext", "abstract", "extract", "secondary", "not read"]},
        "sections": ["What it is", "What was taken from it", "Limits"],
        "nonempty": ["What it is"],
    },
    "iteration": {
        "folder": "iterations",
        "prefix": "I",
        "required": ["id", "kind", "title", "status", "question", "version", "opened", "closed"],
        "lists": [],
        "enums": {"status": ["planned", "running", "closed", "abandoned"]},
        "sections": ["Question", "Prediction, written before the result", "Method",
                     "Result", "Decision", "What it opens"],
        "nonempty": ["Question", "Prediction, written before the result", "Method"],
    },
}

PREFIX_KIND = {spec["prefix"]: kind for kind, spec in KINDS.items()}
SCALARS = {kind: (set(spec["required"]) | set(spec["enums"])) - set(spec["lists"])
           for kind, spec in KINDS.items()}
SCALARS["claim"].update(("proof", "event", "witness", "basis", "period", "figure"))
SCALARS["decision"].add("superseded_by")
ID_RE = re.compile(r"\b([%s])-(\d{4})\b" % "".join(sorted(PREFIX_KIND)))
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
MINOR_RE = re.compile(r"^\d+\.\d+$")          # an iteration's version: 0.Y
BRANCH_RE = re.compile(r"^version/(\d+\.\d+)$")  # the branch of one iteration and one version
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

LEDGER = "IDS.txt"
GENERATED_NOTE = "<!-- Generated by `python build.py` from the records. Do not edit by hand. -->"


def read_text(path):
    with io.open(path, encoding="utf-8") as f:
        return f.read()


def write_text(path, text):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def path(*parts):
    return os.path.join(ROOT, *parts)


@contextmanager
def writer_lock(root=None):
    """Keep ID allocation, validation and rollback together across local new/set calls."""
    lock = Path(root or ROOT).resolve() / ".researchgraph" / "writer.lock"
    if lock.resolve() != lock:
        raise ValueError("unsafe writer lock path")
    lock.parent.mkdir(exist_ok=True)
    with lock.open("a+b") as handle:
        # The OS releases the lock on close or process exit. Never unlink the
        # shared file while another process could already have opened it.
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise OSError("cannot acquire the project writer lock. Retry after the other edit finishes") from exc
        yield


def write_batch(changes, *, create=None):
    """Keep earlier files recoverable until a related group of writes succeeds."""
    root = Path(ROOT).resolve()
    before = {}
    try:
        for rel, text in changes.items():
            target = root / rel
            if target.resolve() != target or not target.is_relative_to(root) or ".." in target.parts:
                raise ValueError(f"unsafe output path {rel}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if rel == create or not target.exists():
                with target.open("x", encoding="utf-8", newline="\n") as out:
                    before[target] = None
                    out.write(text)
            else:
                before[target] = target.read_bytes()
                write_text(target, text)
    except BaseException:  # Restore earlier writes on interruption, then re-raise.
        failures = []
        for target, original in reversed(before.items()):
            try:
                if original is None:
                    target.unlink(missing_ok=True)
                elif not target.exists() or target.read_bytes() != original:
                    target.write_bytes(original)
            except OSError as exc:
                failures.append(str(exc))
        if failures:
            raise OSError("could not restore files: " + ", ".join(failures))
        raise


def parse(text):
    """Return (fields, body); fields is None when there is no frontmatter."""
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---\n", 3)
    if end < 0:
        return None, text
    fields = {}
    for line in text[4:end].split("\n"):
        m = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if not m:
            continue
        key, raw = m.group(1), m.group(2).strip()
        if raw.startswith("[") and raw.endswith("]"):
            fields[key] = [x.strip().strip('"') for x in raw[1:-1].split(",") if x.strip()]
        else:
            fields[key] = raw.strip('"')
    return fields, text[end + 5:]


def prose_lines(text):
    """Keep offsets while ignoring fenced examples and Markdown comments."""
    fence = ""
    if "<!--" in text:
        text = re.sub(r"<!--.*?-->", lambda m: re.sub(r"[^\n]", " ", m[0]), text, flags=re.S)
    for line in re.finditer(r"^.*$", text, re.M):
        marker = re.match(r" {0,3}(`{3,}|~{3,})", line[0])
        if fence:
            if marker and marker[1].startswith(fence) and not line[0][marker.end():].strip():
                fence = ""
        elif marker:
            fence = marker[1]
        else:
            yield line


def headings(text):
    """Only level-two headings outside fenced Markdown examples are addresses."""
    for line in prose_lines(text):
        if line[0].startswith("## "):
            yield line


def reference_text(text):
    """External URLs can themselves contain strings shaped like record IDs."""
    prose = "\n".join(line[0] for line in prose_lines(text))
    return re.sub(r"(?:\b[a-zA-Z][\w+.-]*:)?//[^\s<>()]+|\bmailto:[^\s<>()]+", "", prose)


def record_references(text):
    """Proof paths can themselves look like record references."""
    return re.sub(r"(?<![\w.-])proofs/[^\s)>]+\.md(?:#[\w-]+)?", "", text)


def section(body, name):
    """The text under a schema heading, with comments removed, or None."""
    begin = None
    end = len(body)
    for match in headings(body):
        if begin is not None:
            end = match.start()
            break
        if re.sub(r"\s*\{#[\w-]+\}$", "", match[0][3:].strip()) == name:
            begin = match.end()
    if begin is None:
        return None
    return re.sub(r"<!--.*?-->", "", body[begin:end], flags=re.S).strip()


def one_line(text, limit=0):
    text = " ".join((text or "").split())
    if limit and len(text) > limit:
        text = text[:limit - 1].rstrip() + "…"
    return text


def files(kind):
    """Relative paths of the record files of a kind, sorted."""
    folder = KINDS[kind]["folder"]
    d = path(folder)
    if not os.path.isdir(d):
        return []
    return ["%s/%s" % (folder, n) for n in sorted(os.listdir(d))
            if n.endswith(".md") and n != "README.md"]


def load(kind):
    """Records of a kind as dicts: path, id, kind, fields, body."""
    out = []
    for rel in files(kind):
        fields, body = parse(read_text(path(rel)))
        out.append({"path": rel, "id": os.path.basename(rel)[:-3], "kind": kind,
                    "fields": fields, "body": body})
    return out


def load_all():
    """Every record that parses, by id."""
    out = {}
    for kind in KINDS:
        for rec in load(kind):
            if rec["fields"] is not None:
                out[rec["id"]] = rec
    return out


def aslist(rec, key):
    value = rec["fields"].get(key, [])
    return value if isinstance(value, list) else ([value] if value else [])


def scalar_errors(kind, fields):
    """Validate schema scalars only. Custom fields may legitimately hold lists."""
    for key in sorted(SCALARS[kind].intersection(fields)):
        if isinstance(fields[key], list):
            yield f"field '{key}' requires a single value. Quote text that starts and ends with brackets."


def record_status(rec):
    """Source qualification is the reading level even if a project adds extra fields."""
    key = "reading_level" if rec["kind"] == "source" else "status"
    return rec["fields"].get(key) or "?"


def version():
    m = re.search(r'^version\s*=\s*"([^"]+)"', read_text(path("pyproject.toml")), re.M)
    return m.group(1) if m else ""


def vkey(v):
    return tuple(int(x) for x in v.split("."))


def minor_of(v):
    """0.Y.Z -> 0.Y"""
    return ".".join(v.split(".")[:2])


def state(v=None, log=None):
    """'released' when the changelog has a section for the version, otherwise 'in progress'. Computed from files."""
    v = v or version()
    log = changelog() if log is None else log
    return "released" if any(h.split(" ")[0] == v for h, _ in log) else "in progress"


def released(log=None):
    """[(version, date, entries)] of the released sections, newest first."""
    out = []
    for heading, entries in (changelog() if log is None else log):
        m = re.match(r"^(\d+\.\d+\.\d+) \((\d{4}-\d{2}-\d{2})\)$", heading)
        if m:
            out.append((m.group(1), m.group(2), entries))
    return out


def repo_url():
    m = re.search(r'^repository-code:\s*"?([^"\s]+)"?', read_text(path("CITATION.cff")), re.M)
    return m.group(1).rstrip("/") if m else ""


def is_template(root=ROOT):
    """Only the uninitialised template contains the one-time fork instructions."""
    p = os.path.join(root, "tools", "readme-template.md")
    return os.path.isfile(p) and "<!-- fork:start -->" in read_text(p).splitlines()


def branch():
    """The branch this checkout stands for, or '' when it is not known.

    RESEARCH_BRANCH wins, even when empty: tests set it. In CI the pull request's head, then the pushed ref;
    elsewhere git. A detached head is not a branch."""
    if "RESEARCH_BRANCH" in os.environ:
        return os.environ["RESEARCH_BRANCH"].strip()
    for name in ("GITHUB_HEAD_REF", "GITHUB_REF_NAME"):
        if os.environ.get(name):
            return os.environ[name].strip()
    try:
        r = subprocess.run(["git", "branch", "--show-current"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def bibkeys():
    return re.findall(r"^@\w+\{\s*([^,\s]+)\s*,", read_text(path("references.bib")), re.M)


def ledger():
    p = path(LEDGER)
    if not os.path.isfile(p):
        return []
    return [line.strip() for line in read_text(p).split("\n")
            if line.strip() and not line.startswith("#")]


def changelog():
    """The changelog as [(heading, [entry, ...])], in the order written."""
    out = []
    for line in read_text(path("CHANGELOG.md")).split("\n"):
        if line.startswith("## "):
            out.append((line[3:].strip(), []))
        elif line.startswith("- ") and out:
            out[-1][1].append(line[2:].strip())
        elif line.startswith("  ") and out and out[-1][1] and line.strip():
            out[-1][1][-1] += " " + line.strip()
    return out


def next_id(kind):
    prefix = KINDS[kind]["prefix"]
    used = [int(i[2:]) for i in ledger() if i.startswith(prefix + "-")]
    used += [int(os.path.basename(f)[2:6]) for f in files(kind)
             if re.match(r"^%s-\d{4}\.md$" % prefix, os.path.basename(f))]
    return "%s-%04d" % (prefix, max(used + [0]) + 1)
