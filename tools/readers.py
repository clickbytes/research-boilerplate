"""Traceable audience editions and source-bound, human-reviewed translations."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile

import editions
import records as R
import settings


def source():
    return R.read_text(R.path("build", "paper.md"))


def _hash(text):
    return hashlib.sha256(text.replace("\r\n", "\n").encode()).hexdigest()


def _addresses(text):
    return sorted(set(re.findall(r"\b[CQIDST]-\d{4}\b", text)))


def _translation(language):
    if not re.fullmatch(r"[a-z]{2,3}(?:-[a-zA-Z0-9]{2,8})*", language):
        raise ValueError("use a language code such as pl or en-GB")
    folder = Path(R.ROOT).resolve() / "translations" / language
    if folder.resolve() != folder:
        raise ValueError("use a local translation folder")
    return folder


def _json(path, values):
    path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def translation(language, action, reviewer=None):
    """Keep the original immutable and make translation review specific to both files."""
    folder = _translation(language)
    original, draft, receipt = (folder / name for name in ("original.md", "paper.md", "review.json"))
    if action == "start":
        folder.mkdir(parents=True, exist_ok=False)
        for file in (original, draft):
            file.write_text(source(), encoding="utf-8")
    if not original.is_file() or not draft.is_file():
        raise ValueError("start the translation first")
    if any(p.is_symlink() for p in (original, draft, receipt)):
        raise ValueError("the translated edition must use ordinary files")
    initial, current = (p.read_text(encoding="utf-8") for p in (original, draft))
    hashes = {"source": _hash(initial), "translation": _hash(current)}
    latest = source()
    if action == "refresh" and _hash(latest) != hashes["source"]:
        # Save the complete pair and any previous review before changing the baseline.
        history = folder / "history"
        if history.is_symlink():
            raise ValueError("use a local translation history")
        history.mkdir(exist_ok=True)
        archive = Path(tempfile.mkdtemp(prefix=hashes["source"][:12] + "-", dir=history))
        for file in (original, draft, receipt):
            if file.exists():
                (archive / file.name).write_bytes(file.read_bytes())
        receipt.unlink(missing_ok=True)
        original.write_text(latest, encoding="utf-8")
        return translation(language, "status")
    if _hash(latest) != hashes["source"]:
        status = "stale"
    elif _addresses(initial) != _addresses(current):
        status = "record IDs changed"
    elif initial == current or hashes["source"] == hashes["translation"]:
        status = "untranslated"
    else:
        status = "pending"
    if action == "approve":
        if status != "pending" or not reviewer or not reviewer.strip():
            raise ValueError("approval needs an updated translation, intact IDs and a named reviewer")
        _json(receipt, {**hashes, "reviewer": reviewer.strip()})
    if receipt.exists() and status == "pending":
        saved = json.loads(receipt.read_text(encoding="utf-8"))
        if all(saved.get(k) == v for k, v in hashes.items()) and saved.get("reviewer"):
            status = "approved"
    if action == "export":
        if status != "approved":
            raise ValueError("translation is " + status)
        cfg = settings.load()
        info = editions.metadata(cfg)
        info["lang"] = language
        heading = re.search(r"^# (.+)$", current, re.M)
        if heading:
            info["title"] = heading[1]
        destination = Path(R.ROOT) / "dist/translations"
        destination.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination) as tmp:
            stage = Path(tmp) / "edition"
            formats = list(dict.fromkeys(["md", *cfg["export"]["formats"]]))
            editions.compile_to(stage, formats, cfg, text=current, info=info)
            (stage / "original.md").write_text(initial, encoding="utf-8")
            editions.replace_tree(stage, destination / language)
    return status


def _section(rec, title):
    return (R.section(rec["body"], title) or "").strip()


def audiences():
    """Extract passages, retaining statuses, uncertainty and links to source records."""
    records = R.load_all()
    claims = [r for r in records.values() if r["kind"] == "claim"]
    questions = [r for r in records.values() if r["kind"] == "question" and
                 R.record_status(r) not in ("answered", "closed")]
    iterations = [r for r in records.values() if r["kind"] == "iteration"]
    report = editions.metadata(settings.load())
    name = report["title"]

    def label(rec):
        return f'{rec["id"]} · {R.record_status(rec)} · {rec["fields"]["title"]}'

    def paragraph(rec, title):
        return f'**{title}**\n\n{_section(rec, title) or "No passage recorded."}'

    def title(kind):
        return f'# {name}\n\n{report["author"]}\n\n{kind} · {report["subtitle"]}\n\n'

    def group(rows):
        return "\n\n".join(rows) or "No matching records."

    doc = source()
    abstract = _section({"body": doc}, "Abstract")
    summary = group(f'## {label(r)}\n\n{paragraph(r, "Decision")}\n\n{paragraph(r, "What it opens")}'
                    for r in iterations if R.record_status(r) == "closed")
    open_items = group(f'- {label(r)}' for r in questions)
    findings = group(f'## {label(r)}\n\n{paragraph(r, "Statement")}\n\n{paragraph(r, "What would end it")}'
                     for r in claims)
    methods = group(f'## {label(r)}\n\n{r["body"].strip()}' for r in iterations)
    evidence = group(f'## {label(r)}\n\nInputs · {", ".join(R.aslist(r, "assumes") + R.aslist(r, "sources") + R.aslist(r, "evidence")) or "none listed"}\n\n{r["body"].strip()}'
                     for r in claims)
    public = _section({"body": doc}, "Plain language summary")
    if not public:
        public = ("An author can add a Plain language summary section to the manuscript. "
                  "The following reading guide quotes the recorded claims and their limits.\n\n" + findings)
    slides = group(f'# {label(r)}\n\n{_section(r, "Statement")}\n\n'
                   f'**Limit** · {_section(r, "What would end it")}' for r in claims)
    return {"abstract": title("Abstract") + (abstract or "No abstract recorded."),
            "executive": title("Executive summary") + summary + "\n\n## Open questions\n\n" + open_items,
            "technical": title("Technical report") + methods, "evidence": title("Evidence report") + evidence,
            "public": title("Public reading guide") + public, "paper": doc,
            "brief": R.read_text(R.path("build", "BRIEF.md")),
            "slides": title("Presentation") + slides + "\n\n# Open questions\n\n" + open_items}


def render_audiences(folder):
    folder.mkdir(exist_ok=True, parents=True)
    views = audiences()
    for key, text in views.items():
        (folder / (key + ".md")).write_text(text + "\n", encoding="utf-8")
    cfg = settings.load()
    ast, _ = editions._paper(views["slides"], editions.metadata(cfg), cfg["export"])
    editions.run([editions.pandoc(), "-f", "json", "-t", "pptx", "--slide-level=1",
                  "-o", str(folder / "slides.pptx")], data=ast)


def main(argv):
    editions.checked()
    if argv[0] == "editions":
        argparse.ArgumentParser(prog="research.py editions").parse_args(argv[1:])
        render_audiences(Path(R.ROOT) / "dist/editions")
        print("Wrote audience editions to dist/editions")
        return 0
    parser = argparse.ArgumentParser(prog="research.py translation")
    parser.add_argument("action", choices=("start", "status", "refresh", "approve", "export"))
    parser.add_argument("language")
    parser.add_argument("--reviewer")
    args = parser.parse_args(argv[1:])
    status = translation(args.language, args.action, args.reviewer)
    print(args.language, status)
    return int(status in ("stale", "record IDs changed"))
