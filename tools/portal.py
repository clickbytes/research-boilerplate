"""Build a self-contained, offline-capable research portal from a publication snapshot."""
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import quote


_ID = re.compile(r"^[CQDTSI]-\d{4}$")
_SAFE_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_MARK = re.compile(r"\[([^]]+)\]\(([^\s)]+)(?:\s+\"[^\"]*\")?\)|`([^`]+)`|\*\*([^*]+)\*\*|\*([^*]+)\*")


def _record_url(target):
    if "://" in target:
        return None
    match = re.search(r"([CQDTSI]-\d{4})", target)
    return "#" + match[1] if match else None


def _inline(text, known_ids=None, owner=None):
    """Render a small Markdown inline subset while escaping every text node."""
    out, offset = [], 0
    for match in _MARK.finditer(text):
        out.append(escape(text[offset:match.start()]))
        if match[1] is not None:
            label, target = match[1], match[2]
            local = _record_url(target)
            target_id = re.search(r"([CQDTSI]-\d{4})", target)
            if not local and owner and "proofs" in target.replace("\\", "/").split("/"):
                local = "#" + owner
            if known_ids is not None and (not target_id or target_id[1] not in known_ids):
                if not owner or local != "#" + owner:
                    local = None
            if local:
                href = local
            elif re.match(r"^https?://", target, re.I):
                href = target
            elif target.startswith("mailto:"):
                href = target
            else:
                href = ""
            if href:
                out.append('<a href="%s"%s>%s</a>' % (escape(href, quote=True),
                           ' rel="noreferrer"' if href.startswith(("http:", "https:")) else "", escape(label)))
            else:
                out.append(escape(label))
        elif match[3] is not None:
            out.append("<code>" + escape(match[3]) + "</code>")
        elif match[4] is not None:
            out.append("<strong>" + escape(match[4]) + "</strong>")
        else:
            out.append("<em>" + escape(match[5]) + "</em>")
        offset = match.end()
    out.append(escape(text[offset:]))
    return "".join(out)


def _markdown(text, known_ids=None, owner=None):
    """Render paragraphs, headings and lists; raw HTML is always text."""
    chunks, para, items, list_tag = [], [], [], None

    def flush_para():
        if para:
            chunks.append("<p>" + _inline(" ".join(x.strip() for x in para), known_ids, owner) + "</p>")
            para.clear()

    def flush_list():
        nonlocal list_tag
        if items:
            chunks.append("<%s>%s</%s>" % (list_tag, "".join("<li>" + _inline(x, known_ids, owner) + "</li>" for x in items), list_tag))
            items.clear()
        list_tag = None

    for line in (text or "").splitlines():
        heading = re.match(r"^#{1,4}\s+(.+)$", line)
        bullet = re.match(r"^\s*[-*+]\s+(.+)$", line)
        numbered = re.match(r"^\s*\d+[.)]\s+(.+)$", line)
        if heading:
            flush_para(); flush_list()
            level = min(len(line) - len(line.lstrip("#")), 4)
            chunks.append(f"<h{level}>" + _inline(heading[1]) + f"</h{level}>")
        elif bullet or numbered:
            flush_para()
            tag = "ul" if bullet else "ol"
            if list_tag and list_tag != tag:
                flush_list()
            list_tag = tag
            items.append((bullet or numbered)[1])
        elif not line.strip():
            flush_para(); flush_list()
        else:
            flush_list(); para.append(line)
    flush_para(); flush_list()
    return "".join(chunks)


def _section(rec, *names):
    sections = rec.get("sections") or {}
    for name in names:
        for key in (name, name.lower().replace(" ", "-"), re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")):
            if sections.get(key):
                return sections[key]
    body = rec.get("body", "")
    for name in names:
        match = re.search(r"(?ms)^##\s+" + re.escape(name) + r"\s*\n(.*?)(?=^##\s+|\Z)", body)
        if match:
            return match[1].strip()
    return ""


def _record_details(rec, known_ids=None):
    sections = rec.get("sections") or {}
    if not sections and rec.get("body"):
        sections = {}
        matches = list(re.finditer(r"(?m)^##\s+(.+)$", rec["body"]))
        for i, match in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(rec["body"])
            sections[match[1].strip()] = rec["body"][match.end():end].strip()
    rendered = []
    if rec.get("proof_text"):
        rendered.append("<h4>Proof</h4><code>" + escape(rec["proof_address"]) + "</code>" +
                        _markdown(rec["proof_text"], known_ids))
    lead = _section(rec, "Statement", "The question", "Context", "The item", "What it is", "Question")
    for key, text in sections.items():
        if not text or text == lead:
            continue
        heading = re.sub(r"[-_]", " ", key).replace("#", " ").strip().title()
        rendered.append("<h4>" + escape(heading) + "</h4>" + _markdown(str(text), known_ids, rec.get("id")))
    fields = rec.get("fields", {})
    rows = []
    for key in sorted(fields):
        value = fields[key]
        if value in (None, "", []):
            continue
        values = value if isinstance(value, list) else [value]
        linked = []
        for item in values:
            text = str(item)
            if _ID.fullmatch(text) and (known_ids is None or text in known_ids):
                linked.append(f'<a href="#{escape(text, quote=True)}">{escape(text)}</a>')
            elif key == "proof" and isinstance(item, str):
                linked.append(f'<a href="#{escape(rec.get("id", ""), quote=True)}">Open proof reference on {escape(rec.get("id", "record"))}</a> <code>{escape(item)}</code>')
            else:
                linked.append(escape(text))
        rows.append("<dt>" + escape(key.replace("_", " ").title()) + "</dt><dd>" + ", ".join(linked) + "</dd>")
    if rows:
        rendered.append('<dl class="record-fields">' + "".join(rows) + "</dl>")
    return "".join(rendered)


def _field(rec, key, default=""):
    value = rec.get("fields", {}).get(key, default)
    return ", ".join(map(str, value)) if isinstance(value, list) else str(value or default)


def _card(ident, rec, *, canonical=False, known_ids=None):
    title = rec.get("fields", {}).get("title", ident)
    kind = rec.get("kind", "record")
    status = rec.get("status") or _field(rec, "status", "")
    lead = _section(rec, "Statement", "The question", "Context", "The item", "What it is", "Question")
    evidence = _record_details(rec, known_ids)
    classes = " ".join((str(title), ident, kind, status, lead, evidence,
                         rec.get("body", ""), json.dumps(rec.get("sections", {}), ensure_ascii=False),
                         json.dumps(rec.get("fields", {}), ensure_ascii=False)))
    safe_classes = re.sub(r"[^\w -]", " ", classes).lower()
    anchor = f' id="{escape(ident, quote=True)}"' if canonical else ""
    return (f'<article class="record-card"{anchor} data-record-id="{escape(ident, quote=True)}" data-kind="{escape(kind, quote=True)}" '
            f'data-status="{escape(status, quote=True)}" data-search="{escape(safe_classes, quote=True)}">'
            f'<div class="record-meta"><a class="record-id" href="#{escape(ident, quote=True)}">{escape(ident)}</a>'
            f'<span>{escape(kind)}</span><span class="status">{escape(status)}</span></div>'
            f'<h3>{escape(str(title))}</h3>' + (_markdown(lead, known_ids, ident) if lead else "") +
            (f'<details><summary>Record details · metadata, evidence and limits</summary>{evidence}</details>' if evidence else "") +
            '<footer>' + " ".join(f'<a class="source-link" href="#{escape(str(source), quote=True)}">{escape(str(source))}</a>'
                                   for source in rec.get("fields", {}).get("sources", [])
                                   if isinstance(source, str) and _ID.fullmatch(source)) + '</footer></article>')


def _records(snapshot):
    rows = snapshot.get("records", {})
    return rows if isinstance(rows, dict) else {row["id"]: row for row in rows if isinstance(row, dict) and row.get("id")}


def _nodes_edges(snapshot, records):
    nodes = []
    for ident, rec in sorted(records.items()):
        if not _ID.fullmatch(ident):
            continue
        nodes.append({"id": ident, "title": str(rec.get("fields", {}).get("title", ident)),
                      "kind": rec.get("kind", "record"), "status": rec.get("status", "")})
    edges = []
    raw = snapshot.get("edges", {})
    if isinstance(raw, dict):
        for source, relations in sorted(raw.items()):
            for relation, targets in sorted(relations.items()):
                if isinstance(targets, str):
                    targets = [targets]
                for target in targets or []:
                    if source in records and target in records:
                        edges.append({"source": source, "target": target, "relation": relation})
    elif isinstance(raw, list):
        edges = [e for e in raw if isinstance(e, dict) and e.get("source") in records and e.get("target") in records]
    return nodes, edges


def _timeline(records):
    rows = []
    for ident, rec in sorted(records.items()):
        fields = rec.get("fields", {})
        event = str(fields.get("event", ""))
        match = re.match(r"(\d{4})", event)
        if match:
            rows.append({"id": ident, "title": fields.get("title", ident), "year": int(match[1]),
                         "period": fields.get("period", event), "status": rec.get("status", "")})
    return rows


def _versions(snapshot):
    out = []
    for row in snapshot.get("versions", []):
        if isinstance(row, dict):
            out.append({"version": row.get("version", ""), "date": row.get("date", ""), "entries": row.get("entries", [])})
        elif isinstance(row, (tuple, list)) and len(row) >= 3:
            out.append({"version": row[0], "date": row[1], "entries": row[2]})
    return list(reversed(out))  # R.released() is newest first; compare chronologically.


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def build(folder: Path, snapshot: dict, config: dict, downloads: list[str]) -> None:
    """Write index.html and local assets. `folder/downloads` is prepared by the caller."""
    folder = Path(folder)
    records = _records(snapshot)
    known_ids = set(records)
    project = snapshot.get("project", {}) or {}
    finding_data = snapshot.get("findings", {}) or {}
    nodes, edges = _nodes_edges(snapshot, records)
    claims = [(i, r) for i, r in sorted(records.items()) if r.get("kind") == "claim"]
    by_kind = {kind: [(i, r) for i, r in sorted(records.items()) if r.get("kind") == kind]
               for kind in ("question", "iteration", "source", "decision")}
    open_questions = [(i, r) for i, r in by_kind["question"]
                      if (r.get("status") or _field(r, "status")) in ("proposed", "open")]
    title = str(project.get("title") or finding_data.get("title") or "Research portal")
    hypothesis = finding_data.get("hypothesis") or snapshot.get("hypothesis") or "The working hypothesis has not been written yet."
    features = finding_data.get("claims", [])
    statuses = sorted({str(r.get("status") or _field(r, "status")) for r in records.values()} - {""})
    download_rows = []
    for name in downloads:
        if not isinstance(name, str) or not _SAFE_FILE.fullmatch(name) or name in (".", ".."):
            raise ValueError("download names must be safe basenames")
        file = folder / "downloads" / name
        if not file.is_file() or file.resolve().parent != (folder / "downloads").resolve():
            raise ValueError("listed download is missing or unsafe: " + name)
        download_rows.append(f'<a class="download-link" href="downloads/{quote(name)}" download>{escape(name)} <span>↓</span></a>')

    # Preserve the record registry exactly; all displayed prose is separately escaped/rendered.
    cards = "".join(_card(i, r, canonical=True, known_ids=known_ids) for i, r in sorted(records.items()) if _ID.fullmatch(i))
    def card_list(kind):
        return "".join(_card(i, r, known_ids=known_ids) for i, r in by_kind[kind]) or '<p class="empty">Nothing recorded yet.</p>'
    refuted = [(i, r) for i, r in claims if (r.get("status") or _field(r, "status")) in ("refuted", "withdrawn")]
    finding_ids = {f.get("id") for f in features if isinstance(f, dict)}
    findings_html = "".join(_card(i, r, known_ids=known_ids) for i, r in claims
                             if (r.get("status") or _field(r, "status")) in ("derived", "computed", "reproduced", "checked")) or '<p class="empty">No checked, computed, reproduced, or derived claims recorded.</p>'
    refuted_html = "".join(_card(i, r, known_ids=known_ids) for i, r in refuted) or '<p class="empty">No refuted or withdrawn claims recorded.</p>'
    options = "".join(f'<option value="{escape(s, quote=True)}">{escape(s)}</option>' for s in statuses)
    versions = _versions(snapshot)
    versions_json = json.dumps(versions, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    graph_json = json.dumps({"nodes": nodes, "edges": edges, "timeline": _timeline(records)}, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    hypothesis_html = _markdown(str(hypothesis))
    paper = next((name for name in ("paper.html", "paper.pdf", "paper.md") if name in downloads), None)
    paper_link = f'<a class="button primary" href="downloads/{quote(paper)}">Read the paper <span>↗</span></a>' if paper else ""
    project_meta = " · ".join(escape(str(x)) for x in (project.get("subtitle"), project.get("discipline")) if x)
    author = str(project.get("author") or "")
    discipline = str(project.get("discipline") or "")
    description_parts = [value for value in (discipline, "research") if value]
    hero_description = "A " + " ".join(description_parts) + " record"
    if author:
        hero_description += " by " + author
    hero_description += ", tracing the working hypothesis, its evidence, and the questions that remain."
    version_rows = "".join(f'<option value="{i}">{escape(v["version"])} · {escape(v["date"])}</option>' for i, v in enumerate(versions))
    if len(versions) > 1:
        compare = f'<div class="version-controls"><label>Compare <select id="version-a">{version_rows}</select></label><span>with</span><label><select id="version-b">{version_rows}</select></label></div><div id="version-diff" class="version-diff" aria-live="polite"></div>'
    else:
        compare = '<p class="empty">Version comparisons appear after a second release is recorded.</p>'
    status_options = '<option value="">All statuses</option>' + options
    site_config = config.get("website", {}) if isinstance(config, dict) else {}
    graph_on = site_config.get("knowledge_graph", True)
    timeline_on = site_config.get("timeline", True)
    search_on = site_config.get("search", True)
    search_controls = ('<div class="record-tools"><label class="search-box"><span>⌕</span><input id="record-search" type="search" placeholder="Search all records…" autocomplete="off"></label><label class="filter-box"><span>Status</span><select id="status-filter">'+status_options+'</select></label><label class="filter-box"><span>Kind</span><select id="kind-filter"><option value="">All kinds</option><option>claim</option><option>source</option><option>question</option><option>iteration</option><option>decision</option><option>task</option></select></label><output id="record-count" aria-live="polite">'+str(len(records))+' records</output></div>' if search_on else '<p class="empty">Record search is disabled in project settings.</p>')
    graph_markup = '<div class="graph-toolbar"><span>Select a node for its record or drag to pan</span><button id="graph-reset" type="button">Reset view</button></div><svg id="dependency-graph" role="img" aria-label="Interactive dependency graph"></svg><div id="graph-list" class="graph-list"></div>' if graph_on else '<p class="empty">Knowledge graph is disabled in project settings.</p>'
    timeline_markup = '<div class="timeline-controls"><label for="year-range">Through <output id="year-value">—</output></label><input id="year-range" type="range" min="0" max="100" value="100"></div><svg id="timeline" role="img" aria-label="Recorded events over time"></svg><div id="timeline-list" class="timeline-list"></div>' if timeline_on else '<p class="empty">Timeline is disabled in project settings.</p>'

    html = f'''<!doctype html>
<html lang="{escape(str(project.get("lang") or "en"), quote=True)}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light dark">
<meta name="description" content="Research portal for {escape(title, quote=True)}"><title>{escape(title)} · Research portal</title><link rel="stylesheet" href="portal.css"></head>
<body><a class="skip-link" href="#main">Skip to content</a>
<header class="topbar"><a class="wordmark" href="#top" aria-label="{escape(title)} home"><span class="mark">R<span>·</span></span><span class="wordmark-text">RESEARCHGRAPH<small>PROJECT PORTAL</small></span></a><nav aria-label="Primary"><a href="#findings">Findings</a><a href="#evidence">Evidence map</a><a href="#records">Records</a><a href="#versions">Versions</a></nav><button id="theme-toggle" class="theme-toggle" type="button" aria-label="Toggle color theme">◐ <span>Theme</span></button></header>
<main id="main"><section class="hero" id="top"><div class="hero-copy"><p class="eyebrow"><span class="live-dot"></span> RESEARCH RECORD <span class="hero-version">{project_meta}</span></p><h1>{escape(title)}</h1><p class="hero-description">{escape(hero_description)}</p><div class="hero-actions">{paper_link}<a class="button quiet" href="#hypothesis">Explore the hypothesis <span>↓</span></a></div></div><div class="hero-art" aria-hidden="true"><div class="orbit orbit-a"></div><div class="orbit orbit-b"></div><div class="orbit orbit-c"></div><div class="orbit-center">R<span>·</span></div><span class="orbit-label label-a">CLAIMS</span><span class="orbit-label label-b">SOURCES</span><span class="orbit-label label-c">QUESTIONS</span></div><div class="hero-index"><span>PROJECT INDEX</span><strong>{len(records):02d}</strong><span>CANONICAL RECORDS</span></div></section>
<section class="intro-grid" id="hypothesis"><div class="section-kicker"><span>01</span><span>THE QUESTION</span></div><div class="intro-content"><p class="eyebrow">WORKING HYPOTHESIS</p><div class="hypothesis">{hypothesis_html}</div><div class="project-meta">{project_meta}</div></div><aside class="stat-rail"><div><strong>{len(claims)}</strong><span>claims</span></div><div><strong>{len(by_kind['source'])}</strong><span>sources</span></div><div><strong>{len(by_kind['question'])}</strong><span>questions</span></div></aside></section>
<section class="section findings-section" id="findings"><div class="section-head"><div><p class="eyebrow">02 / WHAT THE RECORDS SAY</p><h2>Key findings</h2></div><p class="section-note">Statements reflect their recorded status. Follow each link to inspect its evidence and limits.</p></div><div class="cards-grid">{findings_html}</div><div class="subsection-head"><div><span class="eyebrow">COUNTEREVIDENCE & REVERSALS</span><h3>Claims overturned</h3></div><p>Refuted and withdrawn claims remain visible in the history.</p></div><div class="cards-grid compact">{refuted_html}</div></section>
<section class="section evidence-section" id="evidence"><div class="section-head"><div><p class="eyebrow">03 / RELATIONSHIPS</p><h2>Evidence map</h2></div><p class="section-note">Explore recorded dependencies and dated observations. A link shows project structure; it does not decide what is true.</p></div><div class="visual-grid"><article class="visual-panel"><div class="visual-title"><span class="panel-number">A</span><div><h3>Dependency graph</h3><p>Claims · assumptions · sources · questions</p></div></div>{graph_markup}</article><article class="visual-panel timeline-panel"><div class="visual-title"><span class="panel-number">B</span><div><h3>Timeline</h3><p>Recorded event dates, where present</p></div></div>{timeline_markup}</article></div></section>
<section class="section records-section" id="records"><div class="section-head"><div><p class="eyebrow">04 / THE WORKING ARCHIVE</p><h2>Research records</h2></div><p class="section-note">Search across titles and text, or narrow by record state.</p></div>{search_controls}<div class="all-records cards-grid">{cards}</div></section>
<section class="section timeline-section" id="history"><div class="section-head"><div><p class="eyebrow">05 / TIME & CHANGE</p><h2>Project timeline</h2></div><p class="section-note">Dated claim events, version changes, and recorded decisions.</p></div><div class="history-list">{''.join('<a href="#'+escape(i, quote=True)+'"><span>'+escape(str(r.get('fields',{}).get('event','')))+'</span><strong>'+escape(str(r.get('fields',{}).get('title',i)))+'</strong><em>'+escape(str(r.get('status','')) )+'</em></a>' for i,r in claims if r.get('fields',{}).get('event')) or '<p class="empty">No dated claim events recorded.</p>'}</div></section>
<section class="section versions-section" id="versions"><div class="section-head"><div><p class="eyebrow">06 / RELEASE HISTORY</p><h2>Versions</h2></div><p class="section-note">Compare the recorded release notes across versions.</p></div>{compare}<div class="release-list">{''.join('<article><span>'+escape(str(v['version']))+'</span><time>'+escape(str(v['date']))+'</time><ul>'+''.join('<li>'+escape(str(e))+'</li>' for e in v['entries'])+'</ul></article>' for v in versions) or '<p class="empty">No released versions recorded.</p>'}</div></section>
<section class="downloads-band" id="downloads"><div><p class="eyebrow">TAKE IT WITH YOU</p><h2>Read, cite, reproduce.</h2><p>Downloadable project artifacts for local reading and reuse.</p></div><div class="download-list">{''.join(download_rows) or '<span class="empty">No downloadable formats configured.</span>'}</div></section>
</main><footer class="site-footer"><a class="wordmark" href="#top"><span class="mark">R<span>·</span></span><span class="wordmark-text">RESEARCHGRAPH<small>PROJECT PORTAL</small></span></a><p>Generated from the project’s canonical records.<br>Review evidence and limitations before drawing conclusions.</p><a href="#top">Back to top ↑</a></footer>
<script id="portal-graph-data" type="application/json">{graph_json}</script><script id="portal-version-data" type="application/json">{versions_json}</script><script src="portal.js" defer></script></body></html>'''
    _write(folder / "index.html", html)
    _write(folder / "portal.css", Path(__file__).with_suffix(".css").read_text(encoding="utf-8"))
    _write(folder / "portal.js", Path(__file__).with_suffix(".js").read_text(encoding="utf-8"))
