"""Read-only, in-memory index of canonical records and the proofs they name."""

from collections import Counter, defaultdict, deque
import hashlib
from pathlib import Path
import posixpath
import re

import records as R


# The target prefixes are the ones allowed by check_links. The inverse of a
# mirrored field is still useful for navigation, but is not a second premise.
RELATIONS = {
    "claim": {"assumes": "C", "sources": "S", "reconstructions": "C"},
    "question": {"answered_by": "CDI", "blocks": "Q", "blocked_by": "Q"},
    "iteration": {"question": "Q"},
    "decision": {"supersedes": "D", "superseded_by": "D"},
}
MIRRORS = {"blocks": "blocked_by", "blocked_by": "blocks",
           "supersedes": "superseded_by", "superseded_by": "supersedes"}
SUPPORT_FIELDS = ("answered_by", "assumes", "sources")


SELECTOR = re.compile(r"(?:\.md)?([#@])([\w#@-]*)")
LINK = re.compile(r"""\]\(\s*<?([^\s)>]+)>?(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)""")
PROOF_ADDRESS = re.compile(r"(?<![\w/.-])(proofs/[\w./-]+\.md)#([\w#@-]*)")


def _slug(name):
    return re.sub("[^a-z0-9]+", "-", name.lower()).strip("-")


# A schema heading can change without changing its key. Keep the existing
# spelling of the key in this registry when changing the displayed heading.
SECTION_KEYS = {
    "Statement": "statement", "Evidence": "evidence", "Argument": "argument",
    "Alternative explanation": "alternative-explanation", "What would end it": "what-would-end-it",
    "Against the source": "against-the-source", "The question": "the-question",
    "What would close it": "what-would-close-it", "Where it stands": "where-it-stands",
    "Context": "context", "Decision": "decision", "Consequence": "consequence",
    "Reversal condition": "reversal-condition", "The item": "the-item",
    "What it is": "what-it-is", "What was taken from it": "what-was-taken-from-it",
    "Limits": "limits", "Question": "question", "Prediction, written before the result": "prediction",
    "Method": "method", "Result": "result", "What it opens": "what-it-opens",
}


def _sections(text, kind, *, include_heading=False):
    """Keep one copy per passage. Resolve old heading slugs without indexing them twice."""
    sections, aliases = {}, {}
    headings = list(R.headings(text))
    for i, match in enumerate(headings):
        name = match[0][3:].strip()
        anchor = re.search(r"\s*\{#([\w-]+)\}$", name)
        if anchor:
            name = name[:anchor.start()]
        slug = _slug(name)
        explicit = anchor[1] if anchor else ""
        key = SECTION_KEYS.get(name) if kind else None
        key = key or explicit or slug
        if not key:
            raise ValueError("heading needs a fragment ID: " + name)
        for alias in sorted({key, slug, explicit} - {""}):
            if alias in aliases:
                raise ValueError("ambiguous section #" + alias)
            aliases[alias] = key
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        start = match.start() if include_heading else match.end()
        sections[key] = re.sub(r"<!--.*?-->", "", text[start:end], flags=re.S).strip()
    return sections, aliases


def parse_sections(text, kind="", *, include_heading=False):
    """Return canonical passages for a record body or, with no kind, a proof."""
    return _sections(text, kind, include_heading=include_heading)[0]


def is_proof_path(rel):
    """Check the spelling before resolving anything on the filesystem."""
    return (isinstance(rel, str) and rel.startswith("proofs/") and rel.endswith(".md")
            and not re.search(r"[\\#@:\s\x00]", rel)
            and not any(part in ("", ".", "..") for part in rel.split("/"))
            and posixpath.basename(rel).lower() != "readme.md")


class Documents:
    """Canonical parsers and exact lookups shared by direct reads and the full graph."""

    def __init__(self):
        self.root = Path(R.ROOT).resolve()
        self.records, self.texts, self.sections = {}, {}, {}
        self.proofs, self.proof_texts = {}, {}
        self.errors = []
        self._aliases, self._locators, self._invalid = {}, {}, {}
        self._hash = hashlib.sha256()

    def _reject(self, address, reason):
        self._invalid[address] = "%s: %s" % (address, reason)
        self.errors.append(self._invalid[address])

    def _read(self, rel, *, optional=False):
        try:
            path = (self.root / rel).resolve(strict=True)
            if path != self.root / rel or not path.is_file():
                raise ValueError("unsafe path " + rel)
            if optional and path.name != posixpath.basename(rel):
                return None  # Case-insensitive hosts can resolve a noncanonical filename.
            text = R.read_text(path)
        except (FileNotFoundError, NotADirectoryError) as exc:
            if optional:
                return None
            raise ValueError("unreadable file " + rel) from exc
        except (OSError, RuntimeError, UnicodeError) as exc:
            raise ValueError("unreadable file " + rel) from exc
        self._hash.update(rel.encode() + b"\0" + hashlib.sha256(text.encode()).digest())
        return text

    def _record(self, kind, rel, *, optional=False):
        ident = Path(rel).stem
        if not R.ID_RE.fullmatch(ident) or R.PREFIX_KIND[ident[0]] != kind:
            self._reject(rel, "invalid record filename")
            return
        try:
            text = self._read(rel, optional=optional)
            if text is None:
                return
            fields, body = R.parse(text)
            if fields is None:
                raise ValueError("missing frontmatter")
            for error in R.scalar_errors(kind, fields):
                raise ValueError(f"{rel}: {error}")
            keys = Counter(re.findall(r"^([a-z_]+):", text[:len(text) - len(body)], re.M))
            for key, count in keys.items():
                if count > 1:
                    raise ValueError("ambiguous field @" + key)
            if fields.get("id") != ident or fields.get("kind") != kind:
                raise ValueError("id or kind disagrees with " + rel)
            sections, aliases = _sections(body, kind)
        except ValueError as exc:
            self._reject(ident, str(exc))
            return
        self.records[ident] = dict(path=rel, id=ident, kind=kind, fields=fields, body=body)
        self.texts[ident] = text
        self.sections[ident], self._aliases[ident] = sections, aliases

    def _locate_proof(self, ident, rec):
        try:
            self._locators[ident] = self._proof_link(ident, rec)
        except ValueError as exc:
            self._reject(ident + "@proof", str(exc))

    def _proof_link(self, ident, rec):
        rel = rec["fields"].get("proof")
        evidence = self.sections[ident].get(self._aliases[ident].get("evidence"), "")
        links = [link for link in LINK.findall(R.reference_text(evidence))
                 if "proofs" in link.partition("#")[0].split("/") and "://" not in link]
        if not rel:
            if links:
                raise ValueError("proof link without a proof field")
            return ""
        if not is_proof_path(rel):
            raise ValueError("unsafe proof path")
        if rel in self._invalid:
            raise ValueError(self._invalid[rel])
        if rel not in self.proofs:
            try:
                text = self._read(rel)
                self.proofs[rel], self._aliases[rel] = _sections(text, "")
                self.proof_texts[rel] = text
            except ValueError as exc:
                self._invalid[rel] = "%s: %s" % (rel, exc)
                raise ValueError(self._invalid[rel]) from exc
        fragments = set()
        for link in links:
            path, sep, key = link.partition("#")
            if posixpath.normpath(posixpath.join(posixpath.dirname(rec["path"]), path)) != rel:
                raise ValueError("link %s disagrees with %s" % (link, rel))
            if sep:
                if key not in self._aliases[rel]:
                    raise ValueError("unknown proof section %s#%s" % (rel, key))
                fragments.add(self._aliases[rel][key])
        if len(fragments) > 1:
            raise ValueError("ambiguous proof section in " + rel)
        return rel + "#" + fragments.pop() if fragments else rel

    def _require(self, ident):
        if ident in self._invalid:
            raise ValueError(self._invalid[ident])
        if ident not in self.records:
            raise ValueError("unknown record " + ident)
        return self.records[ident]

    def proof(self, ident):
        self._require(ident)
        if ident + "@proof" in self._invalid:
            raise ValueError(self._invalid[ident + "@proof"])
        return self._locators.get(ident, "")

    def get(self, address, *, body=False):
        """Resolve only addresses in this snapshot. No fallback to a broader read."""
        match = re.fullmatch(r"([^#@\s]+)(?:([#@])([^#@\s]+))?", address)
        if not match:
            raise ValueError("invalid address " + address)
        ident, op, key = match.groups()
        if body and op != "#":
            raise ValueError("--body requires an exact section address")
        if op == "#" and is_proof_path(ident):
            if ident in self._invalid:
                raise ValueError(self._invalid[ident])
            if ident not in self.proofs or key not in self._aliases[ident]:
                raise ValueError("unknown proof section " + address)
            passage = self.proofs[ident][self._aliases[ident][key]]
            return passage if body else address + "\n" + (passage or "(empty)")
        rec = self._require(ident)
        fields = rec["fields"]
        if not op:
            return self.texts[ident].removesuffix("\n")
        if op == "@":
            if key not in fields:
                raise ValueError("unknown field " + address)
            value = fields[key]
            if isinstance(value, list):
                value = "[" + ", ".join(value) + "]"
            return "%s | %s" % (address, value)
        if key not in self._aliases[ident]:
            raise ValueError("unknown section " + address)
        status = R.record_status(rec)
        passage = self.sections[ident][self._aliases[ident][key]]
        if body:
            return passage
        return "%s | %s | %s\n%s" % (address, status, ", ".join(R.aslist(rec, "sources")), passage or "(empty)")


def read_records(identifiers, *, proofs=False):
    """Load exact IDs through the same parser as the graph. Never accept a file path."""
    docs = Documents()
    for ident in dict.fromkeys(identifiers):
        if not R.ID_RE.fullmatch(ident):
            raise ValueError("invalid record ID " + ident)
        kind = R.PREFIX_KIND[ident[0]]
        folder = R.KINDS[kind]["folder"]
        rel = f"{folder}/{ident}.md"
        docs._record(kind, rel, optional=True)
        if proofs and kind == "claim" and ident in docs.records:
            docs._locate_proof(ident, docs.records[ident])
    return docs


class PremiseCycle(ValueError):
    """A circular path can be inspected but cannot serve as a derivation."""


def premise_order(records, roots, seen, *, within=None):
    """Iterative postorder in the author's order. Only assumes links are premises."""
    ordered, active = [], {}
    for root in roots:
        stack = [(root, False)]
        while stack:
            ident, finish = stack.pop()
            if finish:
                active.pop(ident)
                seen.add(ident)
                ordered.append(ident)
            elif ident in active:
                path = list(active)[active[ident]:] + [ident]
                if len(path) > 10:
                    path = path[:5] + ["..."] + path[-4:]
                raise PremiseCycle("assumption cycle " + " -> ".join(path))
            elif ident not in seen:
                active[ident] = len(active)
                stack.append((ident, True))
                stack.extend((target, False) for target in reversed(R.aslist(records[ident], "assumes"))
                             if within is None or target in within)
    return ordered


class Graph(Documents):
    """One full snapshot. No get or impact query reopens files or executes evidence."""

    def __init__(self):
        super().__init__()
        self.edges, self.mentions = {}, {}
        self.inverse, self._mentioned_by = defaultdict(list), defaultdict(list)
        for kind, spec in R.KINDS.items():
            folder = self.root / spec["folder"]
            try:
                if folder.resolve() != folder:
                    raise ValueError("unsafe record directory")
                for rel in R.files(kind):
                    self._record(kind, rel)
            except (OSError, RuntimeError, ValueError) as exc:
                self.errors.append("%s: %s" % (spec["folder"], exc))
        self.load_errors = tuple(self.errors)
        for ident, rec in self.records.items():
            self._links(ident, rec)
            if rec["kind"] == "claim":
                self._locate_proof(ident, rec)
        self._references()
        self.revision = self._hash.hexdigest()[:16]

    def _links(self, ident, rec):
        self.edges[ident] = {}
        for field, prefixes in RELATIONS.get(rec["kind"], {}).items():
            targets = list(dict.fromkeys(R.aslist(rec, field)))
            self.edges[ident][field] = targets
            for target in targets:
                self.inverse[target].append((field, ident))
                if target not in self.records or target == ident or target[0] not in prefixes:
                    self.errors.append("%s@%s: invalid target %s" % (ident, field, target))
                elif field in MIRRORS and ident not in R.aslist(self.records[target], MIRRORS[field]):
                    self.errors.append("%s@%s: missing mirror %s@%s" %
                                       (ident, field, target, MIRRORS[field]))

    def _references(self):
        for ident, rec in self.records.items():
            body = R.reference_text(rec["body"])
            refs = R.record_references(body)
            self.mentions[ident] = sorted({m[0] for m in R.ID_RE.finditer(refs)} - {ident})
            for target in self.mentions[ident]:
                self._mentioned_by[target].append(ident)
            for problem in self.reference_errors(rec["path"], body, owner=ident):
                self.errors.append(f"{rec['path']}: {problem}")
        for path, text in self.proof_texts.items():
            for problem in self.reference_errors(path, R.reference_text(text), owner=path):
                self.errors.append(f"{path}: {problem}")

    def reference_errors(self, path, text, *, owner=None):
        """Check research references against this snapshot without opening a link target.

        Callers pass prose from R.reference_text. A manuscript or hypothesis has
        no graph address of its own. Its local page anchors are outside this check.
        """
        issues = []
        refs = R.record_references(text)
        for match in R.ID_RE.finditer(refs):
            ident = match[0]
            if ident not in self.records:
                if owner:
                    issues.append("unknown mention " + ident)
                continue
            selector = SELECTOR.match(refs, match.end())
            if selector:
                options = self._aliases[ident] if selector[1] == "#" else self.records[ident]["fields"]
                if selector[2] not in options:
                    issues.append("unknown target " + ident + selector[0])

        for target in LINK.findall(text):
            rel, sep, key = target.partition("#")
            if not rel:
                address = owner
            else:
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(path), rel))
                name = posixpath.basename(rel).removesuffix(".md")
                if "proofs" in resolved.split("/") and rel.endswith(".md"):
                    if resolved not in self.proofs:
                        issues.append("unindexed proof " + target)
                        continue
                    address = resolved
                elif rel.endswith(".md") and R.ID_RE.fullmatch(name):
                    if name not in self.records or self.records[name]["path"] != resolved:
                        issues.append("wrong record path " + target)
                        continue
                    address = name
                else:
                    continue
            if address and sep and key not in self._aliases[address]:
                issues.append("unknown section " + target)
        for link in PROOF_ADDRESS.finditer(text):
            proof, key = link.groups()
            if proof not in self.proofs or key not in self._aliases[proof]:
                issues.append("unknown proof section " + link[0])
        return list(dict.fromkeys(issues))

    def support(self, ident):
        """Edges that justify following a record as evidence in trace and context receipts."""
        for field in SUPPORT_FIELDS:
            targets = self.edges[ident].get(field)
            if targets:
                yield field, targets

    def impact(self, ident, depth=2, *, deleted=False, compact=False, frontier=None):
        """Breadth first. Compact rows link to a prior row or the requested root.

        If supplied, frontier collects IDs added or promoted one level deeper.
        """
        if not (deleted and R.ID_RE.fullmatch(ident)):
            self._require(ident)
        if depth < 0:
            raise ValueError("depth must be nonnegative")

        def incoming(target):
            # Each relation comes from one record kind, loaded in ID order.
            # Sorting just the fixed set of fields preserves the old tie order.
            groups = defaultdict(list)
            for field, source in self.inverse.get(target, ()):
                if field not in ("blocks", "superseded_by"):
                    groups[field].append(source)
            for field in sorted(groups):
                for source in groups[field]:
                    yield field, source
            for source in self._mentioned_by.get(target, ()):
                yield "mentions", source

        paths = {ident: ident}
        queue = deque([(ident, 0)])
        related, mentions = {}, {}
        terminal = {"mentions": mentions, "reconstructions": related}
        while queue:
            target, level = queue.popleft()
            if level >= depth and frontier is None:
                break
            # Do not build repeated suffixes in compact mode. Every parent on
            # the selected shortest path already has a review row or is the root.
            parent = target if compact else paths[target]
            for field, source in incoming(target):
                if source in paths:
                    continue
                if field in terminal and source in related:
                    continue
                if field == "mentions" and source in mentions:
                    continue
                # By the time we reach the boundary all rows within scope are
                # known. Inspect their neighbours without changing those rows.
                if level >= depth:
                    frontier.add(source)
                    continue
                group = terminal.get(field, paths)
                group[source] = "%s %s %s" % (source, field, parent)
                if group is paths:
                    queue.append((source, level + 1))
        seen, lines = {ident}, []
        for group, label in ((paths, "review"), (related, "no dependency, historical reconstruction only"),
                             (mentions, "mention only")):
            for source, path in group.items():
                if source in seen:
                    continue
                seen.add(source)
                status = R.record_status(self.records[source])
                lines.append("%s | %s | %s" % (label, path, status))
        return lines
