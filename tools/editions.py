"""Build publication formats from the same validated manuscript, entirely locally."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote, unquote, urlsplit
from zipfile import ZipFile
from xml.etree import ElementTree as ET

import findings
import records as R
import render
import settings

FILES = {"md": "paper.md", "html": "paper.html", "pdf": "paper.pdf", "docx": "paper.docx",
         "json": "research.json", "bibtex": "references.bib", "csl": "references.json",
         "epub": "paper.epub", "jats": "paper.xml", "latex": "paper.tex"}


def pandoc():
    found = shutil.which("pandoc")
    if not found and os.name == "nt":
        candidate = Path.home() / "AppData/Local/Pandoc/pandoc.exe"
        if candidate.is_file():
            found = str(candidate)
    if not found:
        raise ValueError("install Pandoc for this format, then rerun the export")
    return found


def run(args, *, data=None, cwd=None, timeout=120):
    result = subprocess.run(args, cwd=cwd or R.ROOT, input=data, capture_output=True, timeout=timeout)
    if result.returncode:
        raise ValueError(f"{Path(args[0]).name} failed: " + result.stderr.decode("utf-8", "replace")[-1400:])
    return result.stdout


def revision():
    root = Path(R.ROOT)
    if not (root / ".git").exists():
        return "unversioned", True
    head = run(["git", "rev-parse", "--verify", "HEAD"]).decode("ascii").strip()
    dirty = bool(run(["git", "status", "--porcelain"]))
    return head, dirty


def metadata(config):
    project = config["project"]
    head, dirty = revision()
    title = project["title"] or findings.title()
    author = re.search(r"^  - name: (.+)$", R.read_text(R.path("CITATION.cff")), re.M)
    name = author[1].strip() if author else ""
    if name.startswith('"'):
        name = json.loads(name)
    released = R.state() == "released" and not dirty and not R.is_template(R.ROOT) and (
        R.branch() == "main" or "v" + R.version() in run(["git", "tag", "--points-at", "HEAD"]).decode().splitlines())
    label = "Release" if released else "Draft"
    stamp = f"{label} · {R.version()} · {head[:12]}" + (" · local changes" if dirty else "")
    return dict(title=title, author=name, subtitle=stamp, lang=project["language"],
                version=R.version(), revision=head, dirty=dirty, released=released,
                doi=project["doi"], orcid=project["orcid"], discipline=project["discipline"])


def snapshot(info):
    from graph import Graph
    g = Graph()
    if g.errors:
        raise ValueError("invalid graph: " + g.errors[0])
    records = {key: {**rec, "status": R.record_status(rec), "sections": g.sections[key]}
               for key, rec in sorted(g.records.items())}
    for ident, rec in records.items():
        if rec["kind"] == "claim" and (proof := g.proof(ident)):
            rec["proof_address"] = proof
            rec["proof_text"] = g.get(proof, body=True) if "#" in proof else g.proof_texts[proof]
    return {"schema": "researchgraph-publication/1", "project": info, "records": records,
            "edges": g.edges, "mentions": g.mentions, "versions": R.released(),
            "hypothesis": findings.hypothesis(), "findings": findings.collect()}


def _links(item, revision, assets):
    """Make record links portable. Only approved local image files may be embedded."""
    if isinstance(item, list):
        for child in item:
            _links(child, revision, assets)
    elif isinstance(item, dict):
        if item.get("t") in ("Image", "Link"):
            target = item["c"][-1]
            url = urlsplit(target[0])
            if item["t"] == "Link" and url.scheme in ("https", "http", "mailto"):
                return
            if url.scheme or url.netloc:
                raise ValueError("use local images and ordinary web or repository links")
            if not url.path and item["t"] == "Link":
                return
            root = Path(R.ROOT).resolve()
            path = (root / "build" / unquote(url.path)).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError(f"unavailable manuscript asset: {target[0]}")
            rel = path.relative_to(root).as_posix()
            if item["t"] == "Image":
                if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"):
                    raise ValueError(f"unsupported image type: {rel}")
                if path.suffix.lower() == ".svg":
                    svg = path.read_text(encoding="utf-8")
                    if re.search(r"<(?:script|foreignObject)|(?:href\s*=\s*['\"]|url\(\s*['\"]?)(?!#)|<!ENTITY", svg, re.I):
                        raise ValueError(f"SVG must be self-contained: {rel}")
                assets.add(rel)
                target[0] = rel
            else:
                target[0] = f"{R.repo_url()}/blob/{revision}/{quote(rel)}"
                if url.fragment:
                    target[0] += "#" + url.fragment
        for child in item.values():
            _links(child, revision, assets)


def _paper(text, info, cfg):
    # The generated front matter becomes native document metadata.
    body = re.sub(r"\A(?:<!--.*?-->\s*)?# [^\n]+\n\n[^\n]+\n\n", "", text, count=1, flags=re.S)
    reader = "markdown-raw_html-raw_tex-smart+pipe_tables+citations" + ("+tex_math_dollars" if cfg["math"] else "-tex_math_dollars")
    if cfg["bibliography"]:
        body = "---\nnocite: |\n  @*\n---\n\n" + body
    ast = json.loads(run([pandoc(), "-f", reader, "-t", "json"], data=body.encode()))
    widths = {"Decision": [14, 65, 21], "Claim": [11, 30, 18, 13, 13, 15],
              "Question": [11, 26, 13, 15, 35]}
    for block in ast["blocks"]:
        if block["t"] != "Table":
            continue
        columns, header = block["c"][2:4]
        for label, weights in widths.items():
            if len(columns) == len(weights) and f'"{label}"' in json.dumps(header):
                for column, width in zip(columns, weights):
                    column[1] = {"t": "ColWidth", "c": width / 100}
    assets = set()
    _links(ast["blocks"], info["revision"], assets)
    for key in ("title", "subtitle", "lang", "author", "doi"):
        if info[key]:
            ast["meta"][key] = {"t": "MetaString", "c": info[key]}
    return json.dumps(ast, ensure_ascii=False).encode(), assets


def _print_pdf(page, dest):
    exe = render.browser()
    if not exe:
        raise ValueError("PDF requires Chrome, Chromium or Edge")
    with tempfile.TemporaryDirectory(prefix="paper-browser-", ignore_cleanup_errors=True) as profile:
        args = [exe, "--headless", "--disable-gpu", "--disable-background-networking",
                "--user-data-dir=" + profile, "--no-pdf-header-footer", "--print-to-pdf=" + str(dest),
                page.as_uri()]
        run(args)
    if not dest.is_file() or not dest.read_bytes().startswith(b"%PDF-"):
        raise ValueError("browser did not produce a PDF")


def _convert(fmt, ast, dest, cfg, bib):
    writer = {"html": "html5", "epub": "epub3", "jats": "jats_archiving"}.get(fmt, fmt)
    args = [pandoc(), "-f", "json", "-t", writer, "--standalone", "-o", str(dest)]
    if cfg["table_of_contents"] and fmt == "docx":
        # A Word TOC field can be blank until Word refreshes it. Render real links instead.
        document = json.loads(ast)
        links = []
        for block in document["blocks"]:
            if block["t"] == "Header" and block["c"][0] <= 2:
                _, attrs, label = block["c"]
                if attrs[0]:
                    link = {"t": "Link", "c": [["", [], []], label, ["#" + attrs[0], ""]]}
                    links.append([{"t": "Plain", "c": [link]}])
        if links:
            document["blocks"][:0] = [
                {"t": "Para", "c": [{"t": "Strong", "c": [{"t": "Str", "c": "Contents"}]}]},
                {"t": "BulletList", "c": links}]
            ast = json.dumps(document).encode()
    elif cfg["table_of_contents"] and fmt != "jats":
        args += ["--toc", "--toc-depth=2"]
    if cfg["bibliography"] and re.search(r"(?m)^\s*@\w+\s*[{(]", bib):
        args += ["--citeproc", "--bibliography=references.bib",
                 "-M", "reference-section-title=References"]
    if fmt == "html":
        args += ["--mathml", "--embed-resources", "--css=tools/paper.css"]
    if fmt == "epub":
        args += ["--mathml"]
    if fmt == "docx":
        reference = Path(R.ROOT) / "templates/paper.docx"
        if reference.is_file():
            args += ["--reference-doc=" + str(reference)]
    if fmt == "latex":
        args += ["-V", "geometry:margin=25mm"]
    run(args, data=ast)
    if not dest.is_file() or not dest.stat().st_size:
        raise ValueError(f"empty {fmt} export")
    if fmt in ("docx", "epub"):
        with ZipFile(dest) as bundle:
            if bundle.testzip() or ("word/document.xml" if fmt == "docx" else "META-INF/container.xml") not in bundle.namelist():
                raise ValueError(f"invalid {fmt} container")
    if fmt == "jats":
        ET.parse(dest)


def checked():
    result = subprocess.run([sys.executable, "build.py", "--check"], cwd=R.ROOT)
    if result.returncode:
        raise ValueError("repair the sources or regenerate with python build.py before exporting")


def compile_to(folder, formats, config, *, text=None, info=None):
    """Write into a fresh staging directory owned by the caller."""
    folder = Path(folder).resolve()
    folder.mkdir(exist_ok=True, parents=True)
    info = info or metadata(config)
    cfg = config["export"]
    text = text if text is not None else R.read_text(R.path("build", "paper.md"))
    bib = R.read_text(R.path("references.bib"))
    if "md" in formats:
        (folder / FILES["md"]).write_text(text, encoding="utf-8")
    if "json" in formats:
        (folder / FILES["json"]).write_text(json.dumps(snapshot(info), ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    if "bibtex" in formats:
        (folder / FILES["bibtex"]).write_text(bib, encoding="utf-8")
    if "csl" in formats:
        import bibliography
        csl = bibliography.export_csl(R.path("references.bib"))
        (folder / FILES["csl"]).write_text(json.dumps(csl, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    conversions = [f for f in formats if f in ("html", "docx", "epub", "jats", "latex")]
    if "pdf" in formats and "html" not in conversions:
        conversions.append("html")
    if conversions:
        ast, assets = _paper(text, info, cfg)
        for fmt in conversions:
            _convert(fmt, ast, folder / FILES[fmt], cfg, bib)
        if "latex" in formats or "jats" in formats:
            for rel in assets:
                (folder / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(R.path(rel), folder / rel)
    if "pdf" in formats:
        page = folder / FILES["html"]
        _print_pdf(page, folder / FILES["pdf"])
        if "html" not in formats:
            page.unlink()
    return info


def replace_tree(stage, destination):
    """Never expose a mix of old and new exports after a failed build."""
    backup = stage.parent / "previous"
    if destination.exists():
        destination.rename(backup)
    try:
        stage.rename(destination)
    except OSError:
        if backup.exists():
            backup.rename(destination)
        raise


def export(formats, config):
    checked()
    dist = Path(R.ROOT) / "dist"
    dist.mkdir(exist_ok=True)
    if dist.is_symlink() or dist.resolve().parent != Path(R.ROOT).resolve():
        raise ValueError("dist must be local to this checkout")
    with tempfile.TemporaryDirectory(dir=dist) as temp:
        stage = Path(temp) / "exports"
        compile_to(stage, formats, config)
        replace_tree(stage, dist / "exports")
    return dist / "exports"


def main(argv):
    parser = argparse.ArgumentParser(prog="research.py export")
    parser.add_argument("format", choices=(*settings.FORMATS, "all", "default"), nargs="?", default="default")
    args = parser.parse_args(argv)
    config = settings.load()
    formats = {"all": settings.FORMATS, "default": config["export"]["formats"]}.get(args.format, [args.format])
    folder = export(formats, config)
    for fmt in formats:
        print("wrote", (folder / FILES[fmt]).relative_to(R.ROOT))
    return 0
