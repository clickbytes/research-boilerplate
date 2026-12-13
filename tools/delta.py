"""Compare canonical inputs with local Git blobs or an explicit passage receipt."""

from collections import defaultdict
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from graph import is_proof_path, parse_sections
import records as R


def _git(*args, data=b""):
    # Keep object reads local even in a partial clone. Never check out a tree,
    # invoke diff drivers or import any Python from the requested revision.
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0",
               GIT_CEILING_DIRECTORIES=str(Path(R.ROOT).resolve().parent))
    try:
        return subprocess.run(["git", *args], cwd=R.ROOT, env=env, input=data,
                              capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError("cannot read local Git revision, check the checkout and --since") from exc


def _blobs(paths):
    """Fetch only selected object IDs, with one subprocess for the batch."""
    if not paths:
        return
    for path, oid in paths.items():
        if oid is None:
            raise ValueError(f"expected a regular file in Git for {path}")
    data = b"".join(oid + b"\n" for oid in paths.values())
    stream = io.BytesIO(_git("cat-file", "--batch", data=data))
    for path, oid in paths.items():
        header = stream.readline().split()
        if len(header) != 3 or header[:2] != [oid, b"blob"]:
            raise ValueError(f"unavailable Git blob for {path}")
        raw = stream.read(int(header[2]))
        if stream.read(1) != b"\n":
            raise ValueError(f"incomplete Git blob for {path}")
        yield path, raw.decode("utf-8").replace("\r\n", "\n")


def _baseline(since):
    if not re.fullmatch(r"[\w@][\w./-]*(?:[~^][0-9]*)*", since) or ".." in since:
        raise ValueError("expected a single local Git revision for --since")
    commit = _git("rev-parse", "--verify", "--end-of-options", since + "^{commit}").decode().strip()
    folders = {spec["folder"]: kind for kind, spec in R.KINDS.items()}
    tree = _git("ls-tree", "-rz", commit, "--", *folders, "proofs")
    records, proofs = {}, {}
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, _, oid = meta.split()
        path = os.fsdecode(name)
        folder, _, filename = path.partition("/")
        if folder in folders and filename.endswith(".md") and R.ID_RE.fullmatch(filename[:-3]):
            target = records
        elif is_proof_path(path):
            target = proofs
        else:
            continue
        target[path] = oid if mode in (b"100644", b"100755") else None

    before, linked = {}, set()
    for path, text in _blobs(records):
        folder, filename = path.split("/")
        ident = filename[:-3]
        fields, body = R.parse(text)
        if fields is None or ident in before:
            raise ValueError(f"missing metadata or duplicate record in Git for {ident}")
        before[ident] = (fields, parse_sections(body, folders[folder]), text)
        proof = fields.get("proof")
        if folders[folder] == "claim" and isinstance(proof, str) and proof in proofs:
            linked.add(proof)
    return before, dict(_blobs({path: proofs[path] for path in sorted(linked)}))


def _addresses(ident, fields, sections):
    return {**{f"{ident}@{k}": v for k, v in fields.items()},
            **{f"{ident}#{k}": v for k, v in sections.items()}}


def _diff(ident, old, new):
    """A newly present or missing document can be reported in one address."""
    if old is None:
        return ["added " + ident]
    if new is None:
        return ["deleted " + ident]
    out = []
    for address in sorted(old.keys() | new.keys()):
        if address not in old:
            out.append("added " + address)
        elif address not in new:
            out.append("deleted " + address)
        elif old[address] != new[address]:
            out.append("changed " + address)
    return out or ["changed " + ident]


def changes(graph, since="HEAD") -> list[str]:
    """Diff the live graph, including unstaged and untracked canonical inputs."""
    if graph.load_errors:
        raise ValueError("unreadable records, run validate: " + graph.load_errors[0])
    before, proofs = _baseline(since)
    lines, affected = [], set()
    for ident in sorted(before.keys() | graph.records.keys()):
        old, rec = before.get(ident), graph.records.get(ident)
        if old and rec and old[2] == graph.texts[ident]:
            continue
        previous = _addresses(ident, *old[:2]) if old else None
        current = _addresses(ident, rec["fields"], graph.sections[ident]) if rec else None
        lines.extend(_diff(ident, previous, current))
        affected.add(ident)

    for path in sorted(proofs.keys() | graph.proofs.keys()):
        old, new = proofs.get(path), graph.proof_texts.get(path)
        if old == new:
            continue
        previous = _addresses(path, {}, parse_sections(old, include_heading=True)) if old is not None else None
        current = _addresses(path, {}, parse_sections(new, include_heading=True)) if new is not None else None
        edits = _diff(path, previous, current)
        lines.extend(edits)
        touched = {edit.split(" ", 1)[1] for edit in edits}
        for ident, rec in sorted(graph.records.items()):
            if rec["fields"].get("proof") != path:
                continue
            try:
                link = graph.proof(ident)
            except ValueError:  # A missing file or renamed heading also needs review.
                link = path
            if path in touched or link == path or link in touched:
                lines.append(f"review {ident} | proof {link}")
                affected.add(ident)

    for ident in sorted(affected):
        lines.extend(graph.impact(ident) if ident in graph.records else graph.impact(ident, deleted=True))
    return list(dict.fromkeys(lines))


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _receipt(path, previous, scope):
    try:
        if not re.fullmatch("[a-f0-9]{20}", previous):
            raise ValueError
        file = path / (previous + ".json")
        if file.resolve() != file or not file.is_file():
            raise ValueError
        raw = file.read_text(encoding="utf-8")
        if _digest(raw)[:20] != previous:
            raise ValueError
        saved = json.loads(raw)
        if not isinstance(saved, dict) or any(saved.get(k) != v for k, v in scope.items()):
            raise ValueError
        if not saved.get("revision"):
            raise ValueError
        required = ("passages", "support") if scope["schema"] == "researchgraph-receipt/2" else ("passages",)
        for key in required:
            hashes = saved.get(key)
            if not isinstance(hashes, dict) or not all(
                    isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in hashes.values()):
                raise ValueError
        return saved
    except (ValueError, OSError, RuntimeError) as exc:
        raise ValueError("missing, stale or mismatched receipt, make a fresh read without --since-receipt") from exc


def _support(graph, passages, previous):
    """Fingerprint evidence separately from visible text. Follow only evidentiary edges."""
    pending = {match[0] for key in passages if (match := R.ID_RE.match(key))}
    fingerprints, proof_parts = {}, {}
    dependents = defaultdict(set)
    while pending:
        ident = pending.pop()
        if ident in fingerprints:
            continue
        fingerprints[ident] = _digest(graph.texts[ident])
        for _, targets in graph.support(ident):
            for target in targets:
                dependents[target].add(ident)
                pending.add(target)
        if graph.records[ident]["kind"] == "claim":
            link = graph.proof(ident)
            if link:
                path, _, fragment = link.partition("#")
                if fragment and path not in proof_parts:
                    proof_parts[path] = parse_sections(graph.proof_texts[path], include_heading=True)
                body = proof_parts[path][fragment] if fragment else graph.proof_texts[path]
                fingerprints[link] = _digest(body)
                dependents[link].add(ident)

    review = {}
    for cause in sorted(fingerprints) if previous else ():
        if fingerprints[cause] == previous.get(cause):
            continue
        affected = set()
        queue = [cause]
        while queue:
            node = queue.pop()
            if node not in affected:
                affected.add(node)
                queue.extend(dependents[node])
        review[cause] = sorted(affected - {cause})
    return fingerprints, review


@dataclass
class Receipt:
    directory: Path
    raw: str
    token: str
    changed: dict[str, str]
    reused: list[str]
    invalidated: list[str]
    review: dict[str, list[str]]
    unchanged: bool
    reordered: bool

    def save(self):
        """Publish the exact preview after the complete reply has passed its limit."""
        try:
            if self.directory.resolve() != self.directory:
                raise ValueError("unsafe receipt directory")
            self.directory.mkdir(parents=True, exist_ok=True)
            tmp = tempfile.NamedTemporaryFile(dir=self.directory, delete=False)
            try:
                with tmp:
                    tmp.write(self.raw.encode("utf-8"))
                os.replace(tmp.name, self.directory / (self.token + ".json"))
            finally:
                Path(tmp.name).unlink(missing_ok=True)
        except (OSError, RuntimeError) as exc:
            raise ValueError("cannot access the local receipt directory") from exc


def checkout():
    """Bind detached checkouts to an object even when no branch name is available."""
    if not (Path(R.ROOT) / ".git").exists():
        return R.branch()
    # CI names the triggering ref even when the working tree is detached.
    branch = _git("branch", "--show-current").decode("utf-8", errors="replace").strip()
    if branch:
        return branch
    return "detached:" + _git("rev-parse", "--verify", "HEAD").decode("ascii").strip()


def preview(graph, scope, passages, previous=None, *, context=False, summary="", branch=None):
    """Build the reply without writing. Context receipts also track the basis for reuse."""
    root = Path(R.ROOT).resolve()
    directory = root / ".researchgraph" / "receipts"
    identity = {"schema": "researchgraph-receipt/2" if context else "researchgraph-receipt/1",
                "project": _digest(os.path.normcase(str(root))),
                "branch": _digest(checkout() if branch is None else branch),
                "scope": _digest(scope)}
    try:
        if directory.resolve() != directory:
            raise ValueError("unsafe receipt directory")
    except (OSError, RuntimeError) as exc:
        raise ValueError("cannot access the local receipt directory") from exc
    saved = _receipt(directory, previous, identity) if previous is not None else {}
    old = saved.get("passages", {})
    hashes = {key: _digest(value) for key, value in passages.items()}
    order = _digest(json.dumps(list(hashes), separators=(",", ":")))
    content = dict(identity, revision=graph.revision, passages=hashes, order=order)
    review = {}
    if context:
        content["support"], review = _support(graph, passages, saved.get("support", {}))
    # A new hit beyond the current page can change the footer alone. Older
    # untracked receipts lack this digest and need one explicit comparison.
    if summary or context:
        content["summary"] = _digest(summary)
    raw = json.dumps(content, sort_keys=True, separators=(",", ":"))
    changed = {k: v for k, v in passages.items() if old.get(k) != hashes[k]}
    reused = [k for k in passages if k not in changed]
    reordered = bool(saved) and order != saved.get("order")
    unchanged = bool(saved) and not reordered and hashes == old and content.get("support") == saved.get("support") and (
        content.get("summary") == saved.get("summary"))
    return Receipt(directory, raw, _digest(raw)[:20], changed, reused,
                   sorted(old.keys() - hashes.keys()), review, unchanged, reordered)


def compare(graph, scope: str, passages: dict[str, str], previous: str | None = None,
            *, save: bool = True) -> tuple[str, dict[str, str], list[str], list[str]]:
    """Compare rendered passages alone for callers that do not track context."""
    plan = preview(graph, scope, passages, previous)
    if save and plan.token != previous:
        plan.save()
    return plan.token, plan.changed, plan.reused, plan.invalidated
