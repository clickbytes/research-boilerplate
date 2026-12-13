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


def _headings(text):
    """Only level-two headings outside fenced Markdown examples are addresses."""
    fence = ""
    for line in re.finditer(r"^.*$", text, re.M):
        marker = re.match(r" {0,3}(`{3,}|~{3,})", line[0])
        if fence:
            if marker and marker[1].startswith(fence) and not line[0][marker.end():].strip():
                fence = ""
        elif marker:
            fence = marker[1]
        elif line[0].startswith("## "):
            yield line


def _sections(text, kind):
    """Keep one copy per passage. Resolve old heading slugs without indexing them twice."""
    sections, aliases = {}, {}
    headings = list(_headings(text))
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
        sections[key] = re.sub(r"<!--.*?-->", "", text[match.end():end], flags=re.S).strip()
    return sections, aliases


def parse_sections(text, kind=""):
    """Return canonical passages for a record body or, with no kind, a proof."""
    return _sections(text, kind)[0]


def is_proof_path(rel):
    """Check the spelling before resolving anything on the filesystem."""
    return (isinstance(rel, str) and rel.startswith("proofs/") and rel.endswith(".md")
            and not re.search(r"[\\#@:\x00]", rel)
            and not any(part in ("", ".", "..") for part in rel.split("/"))
            and posixpath.basename(rel).lower() != "readme.md")


class Graph:
    """One snapshot. No get or impact query reopens files or executes evidence."""

    def __init__(self):
        self.root = Path(R.ROOT).resolve()
        self.records, self.texts, self.sections = {}, {}, {}
        self.proofs, self.proof_texts = {}, {}
        self.edges, self.mentions = {}, {}
        self.inverse, self._mentioned_by = defaultdict(list), defaultdict(list)
        self.errors = []
        self._aliases, self._locators, self._invalid = {}, {}, {}
        self._hash = hashlib.sha256()
        for kind, spec in R.KINDS.items():
            folder = self.root / spec["folder"]
            try:
                if folder.resolve() != folder:
                    raise ValueError("unsafe record directory")
                for rel in R.files(kind):
                    self._record(kind, rel)
            except (OSError, RuntimeError, ValueError) as exc:
                self.errors.append("%s: %s" % (spec["folder"], exc))
        for ident, rec in self.records.items():
            self._links(ident, rec)
            if rec["kind"] == "claim":
                try:
                    self._locators[ident] = self._proof_link(ident, rec)
                except ValueError as exc:
                    self._reject(ident + "@proof", str(exc))
        self.revision = self._hash.hexdigest()[:16]

    def _reject(self, address, reason):
        self._invalid[address] = "%s: %s" % (address, reason)
        self.errors.append(self._invalid[address])

    def _read(self, rel):
        try:
            path = (self.root / rel).resolve(strict=True)
            if path != self.root / rel or not path.is_file():
                raise ValueError("unsafe path " + rel)
            text = R.read_text(path)
        except (OSError, RuntimeError, UnicodeError) as exc:
            raise ValueError("unreadable file " + rel) from exc
        self._hash.update(rel.encode() + b"\0" + hashlib.sha256(text.encode()).digest())
        return text

    def _record(self, kind, rel):
        ident = Path(rel).stem
        try:
            if not R.ID_RE.fullmatch(ident) or R.PREFIX_KIND[ident[0]] != kind:
                raise ValueError("invalid record filename " + rel)
            text = self._read(rel)
            fields, body = R.parse(text)
            if fields is None:
                raise ValueError("missing frontmatter")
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
        body = re.sub(r"<!--.*?-->", "", rec["body"], flags=re.S)
        self.mentions[ident] = sorted({m[0] for m in R.ID_RE.finditer(body)} - {ident})
        for target in self.mentions[ident]:
            self._mentioned_by[target].append(ident)
            if target not in self.records:
                self.errors.append("%s: unknown mention %s" % (ident, target))
        for match in R.ID_RE.finditer(body):
            target = match[0]
            selector = re.match(r"(?:\.md)?([#@])([\w-]+)", body[match.end():])
            if selector and target in self.records:
                options = self._aliases[target] if selector[1] == "#" else self.records[target]["fields"]
                if selector[2] not in options:
                    self.errors.append("%s: unknown target %s%s" % (ident, target, selector[0]))

    def _proof_link(self, ident, rec):
        rel = rec["fields"].get("proof")
        evidence = self.sections[ident].get(self._aliases[ident].get("evidence"), "")
        links = [link for link in re.findall(r"\]\(([^\s)]+)", evidence)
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

    def get(self, address):
        """Resolve only addresses in this snapshot. No fallback to a broader read."""
        match = re.fullmatch(r"([^#@\s]+)(?:([#@])([^#@\s]+))?", address)
        if not match:
            raise ValueError("invalid address " + address)
        ident, op, key = match.groups()
        if op == "#" and is_proof_path(ident):
            if ident in self._invalid:
                raise ValueError(self._invalid[ident])
            if ident not in self.proofs or key not in self._aliases[ident]:
                raise ValueError("unknown proof section " + address)
            return address + "\n" + (self.proofs[ident][self._aliases[ident][key]] or "(empty)")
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
        status = fields.get("status", fields.get("reading_level", ""))
        passage = self.sections[ident][self._aliases[ident][key]]
        return "%s | %s | %s\n%s" % (address, status, ", ".join(R.aslist(rec, "sources")), passage or "(empty)")

    def impact(self, ident, depth=2, *, deleted=False):
        """Breadth first. Mentions and historical links terminate a path."""
        if not (deleted and R.ID_RE.fullmatch(ident)):
            self._require(ident)
        if depth < 0:
            raise ValueError("depth must be nonnegative")
        paths = {ident: ident}
        queue = deque([(ident, 0)])
        related, mentions = {}, {}
        while queue:
            target, level = queue.popleft()
            if level >= depth:
                continue
            for field, source in sorted(self.inverse.get(target, [])):
                if field in ("blocks", "superseded_by") or source in paths:
                    continue
                path = "%s %s %s" % (source, field, paths[target])
                if field == "reconstructions":
                    related.setdefault(source, path)
                else:
                    paths[source] = path
                    queue.append((source, level + 1))
            for source in self._mentioned_by.get(target, []):
                mentions.setdefault(source, "%s mentions %s" % (source, paths[target]))
        seen, lines = {ident}, []
        for group, label in ((paths, "review"), (related, "reconstruction only"), (mentions, "mention only")):
            for source, path in group.items():
                if source in seen:
                    continue
                seen.add(source)
                fields = self.records[source]["fields"]
                status = fields.get("status", fields.get("reading_level", ""))
                lines.append("%s | %s | %s" % (label, path, status))
        return lines
