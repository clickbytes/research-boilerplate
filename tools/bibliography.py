"""Bibliographic conversion and review helpers. Imports are staged; records are never edited."""
import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def parse_bibtex(text):
    rows = []
    pattern = re.compile(r"@([\w-]+)\s*[{(]\s*([^,\s]+)\s*,", re.I)
    matches = list(pattern.finditer(text))
    for i, match in enumerate(matches):
        chunk = text[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
        fields = {}
        field_pattern = re.compile(r"([\w-]+)\s*=\s*(\{(?:[^{}]|\{[^{}]*\})*\}|\"(?:[^\"\\]|\\.)*\"|[^,\n]+)")
        for field in field_pattern.finditer(chunk):
            value = field.group(2).strip().rstrip(",")
            if (value.startswith("{") and value.endswith("}")) or (value.startswith('"') and value.endswith('"')):
                value = value[1:-1]
            fields[field.group(1).lower()] = re.sub(r"\s+", " ", value).strip()
        rows.append(bib_to_csl({"id": match.group(2), "type": match.group(1).lower(), **fields}))
    return rows


def bib_to_csl(item):
    type_map = {"article": "article-journal", "inproceedings": "paper-conference", "conference": "paper-conference", "book": "book", "incollection": "chapter", "phdthesis": "thesis", "mastersthesis": "thesis", "misc": "article"}
    out = {"id": item.get("id", ""), "type": type_map.get(item.get("type", "article"), "article"), "title": item.get("title", "")}
    authors = []
    for author in re.split(r"\s+and\s+", item.get("author", ""), flags=re.I):
        author = author.strip()
        if "," in author:
            family, given = [part.strip() for part in author.split(",", 1)]
            authors.append({"family": family, "given": given})
        elif author:
            authors.append({"literal": author})
    if authors:
        out["author"] = authors
    mapping = {"journal": "container-title", "booktitle": "container-title", "volume": "volume", "number": "issue", "pages": "page", "doi": "DOI", "url": "URL", "publisher": "publisher", "isbn": "ISBN", "issn": "ISSN", "abstract": "abstract"}
    for source, target in mapping.items():
        if item.get(source):
            out[target] = item[source]
    if item.get("year"):
        out["issued"] = {"date-parts": [[int(item["year"])]]} if item["year"].isdigit() else item["year"]
    return out


def export_csl(references_path=None):
    """Return CSL item dictionaries from references.bib or the supplied BibTeX file."""
    path = Path(references_path) if references_path else ROOT / "references.bib"
    return parse_bibtex(path.read_text(encoding="utf-8"))


def ris_to_csl(row):
    out = {"id": (row.get("ID") or [""])[0], "type": "article-journal", "title": (row.get("TI") or row.get("T1") or [""])[0]}
    authors = []
    for name in row.get("AU", []) + row.get("A1", []):
        bits = name.split(",", 1)
        authors.append({"family": bits[0].strip(), "given": bits[1].strip() if len(bits) > 1 else ""})
    if authors:
        out["author"] = authors
    for source, target in (("JO", "container-title"), ("JF", "container-title"), ("VL", "volume"), ("IS", "issue"), ("SP", "page"), ("DO", "DOI"), ("UR", "URL"), ("AB", "abstract")):
        if row.get(source):
            out[target] = row[source][0]
    if row.get("PY") and re.match(r"\d{4}", row["PY"][0]):
        out["issued"] = {"date-parts": [[int(row["PY"][0][:4])]]}
    return out


def read_items(path, fmt="auto"):
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    fmt = fmt.lower()
    if fmt == "auto":
        fmt = {"bib": "bibtex", "bibtex": "bibtex", "json": "csl", "ris": "ris"}.get(path.suffix.lstrip(".").lower(), "csl")
    if fmt in ("bib", "bibtex"):
        return parse_bibtex(text)
    if fmt == "doi":
        values = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
        identifiers = [re.sub(r"^(?:doi:|https?://(?:dx\.)?doi.org/)", "", v, flags=re.I) for v in values]
        if any(not re.fullmatch(r"10\.\d{4,9}/\S+", d) for d in identifiers):
            raise ValueError("expected one DOI per line")
        return [{"id": doi, "type": "article", "DOI": doi} for doi in identifiers]
    if fmt == "arxiv":
        return [{"id": line.strip(), "type": "article", "archive": "arXiv", "archive_location": line.strip(), "title": line.strip()} for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if fmt in ("csl", "json"):
        obj = json.loads(text)
        if isinstance(obj, list):
            return obj
        return obj.get("items", [obj]) if isinstance(obj, dict) else []
    if fmt == "ris":
        rows, current = [], {}
        for line in text.splitlines():
            match = re.match(r"^([A-Z0-9]{2})  - (.*)", line)
            if not match:
                continue
            key, value = match.groups()
            if key == "TY" and current:
                rows.append(ris_to_csl(current)); current = {}
            current.setdefault(key, []).append(value)
        if current:
            rows.append(ris_to_csl(current))
        return rows
    raise ValueError("format must be bibtex, csl, ris, doi or arxiv")


def to_bibtex(items):
    blocks = []
    for number, item in enumerate(items, 1):
        key = re.sub(r"[^A-Za-z0-9_:.-]+", "_", str(item.get("id") or "ref" + str(number)))
        entry_type = {"article-journal": "article", "paper-conference": "inproceedings"}.get(item.get("type"), "misc")
        fields = []
        for source, value in item.items():
            if source in ("id", "type", "author") or not isinstance(value, (str, int, float, dict)):
                continue
            target = {"container-title": "journal", "DOI": "doi", "URL": "url", "page": "pages", "issue": "number", "issued": "year"}.get(source, source)
            if source == "issued":
                try:
                    value = value["date-parts"][0][0]
                except (KeyError, IndexError, TypeError):
                    continue
            fields.append("  " + target + " = {" + str(value).replace("}", r"\}") + "}")
        if item.get("author"):
            names = []
            for author in item["author"]:
                names.append((author.get("family", "") + ", " + author.get("given", "")).strip(", ") if isinstance(author, dict) else str(author))
            fields.append("  author = {" + " and ".join(names) + "}")
        blocks.append("@" + entry_type + "{" + key + ",\n" + ",\n".join(fields) + "\n}")
    return "\n\n".join(blocks) + "\n"


def identity(item):
    value = item.get("DOI") or item.get("doi") or item.get("URL") or item.get("title", "")
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def duplicate_key(item):
    doi = item.get("DOI") or item.get("doi")
    if doi:
        return "doi:" + re.sub(r"^(?:doi:|https?://(?:dx\.)?doi.org/)", "", str(doi).strip().lower())
    url = item.get("URL") or item.get("url")
    if url:
        return "url:" + re.sub(r"[?#].*$", "", str(url).strip().lower()).rstrip("/")
    return "title:" + re.sub(r"\W", "", str(item.get("title", "")).casefold())


def lookup_doi(doi):
    url = "https://api.crossref.org/works/" + urllib.parse.quote(str(doi), safe="")
    request = urllib.request.Request(url, headers={"User-Agent": "ResearchGraph bibliography/1.0"})
    with urllib.request.urlopen(request, timeout=12) as response:
        return json.loads(response.read().decode("utf-8")).get("message", {})


def lookup_openalex(doi):
    url = "https://api.openalex.org/works/https://doi.org/" + urllib.parse.quote(str(doi), safe="/")
    with urllib.request.urlopen(url, timeout=12) as response:
        return json.loads(response.read().decode("utf-8"))


def lookup_arxiv(identifier):
    """Fetch one arXiv Atom record; callers must opt in to network access."""
    from xml.etree import ElementTree
    query = urllib.parse.urlencode({"id_list": str(identifier).removeprefix("https://arxiv.org/abs/")})
    request = urllib.request.Request("https://export.arxiv.org/api/query?" + query, headers={"User-Agent": "ResearchGraph bibliography/1.0"})
    with urllib.request.urlopen(request, timeout=12) as response:
        root = ElementTree.fromstring(response.read())
    ns = {"a": "http://www.w3.org/2005/Atom"}
    entry = root.find("a:entry", ns)
    if entry is None:
        return {}
    return {"title": re.sub(r"\s+", " ", entry.findtext("a:title", default="", namespaces=ns)).strip(), "abstract": re.sub(r"\s+", " ", entry.findtext("a:summary", default="", namespaces=ns)).strip(), "authors": [x.findtext("a:name", default="", namespaces=ns) for x in entry.findall("a:author", ns)], "published": entry.findtext("a:published", default="", namespaces=ns), "url": entry.findtext("a:id", default="", namespaces=ns)}


def review(items, existing=None, remote=False, provider="crossref"):
    existing = existing if existing is not None else export_csl()
    known = {duplicate_key(item): item for item in existing if duplicate_key(item) != "title:"}
    titles = {duplicate_key({"title": item["title"]}): item for item in existing if item.get("title")}
    results = []
    for item in items:
        key = duplicate_key(item)
        title_key = duplicate_key({"title": item.get("title", "")})
        by_id = known.get(key) if not key.startswith("title:") else None
        duplicate = by_id or titles.get(title_key)
        if title_key != "title:":
            titles.setdefault(title_key, item)
        if not key.startswith("title:"):
            known.setdefault(key, item)
        row = {"item": item, "duplicate_of": duplicate,
               "duplicate_match": "identifier" if by_id else ("normalized title" if duplicate else None),
               "metadata": {}, "retraction": {"status": "not checked", "note": "No substantive verification is implied."}}
        row["metadata"] = {"title_present": bool(item.get("title")), "authors_present": bool(item.get("author")), "year_present": bool(item.get("issued")), "doi": item.get("DOI") or item.get("doi"), "reading_level": "not read", "locators": {key: item[key] for key in ("page", "URL", "DOI", "volume", "issue") if item.get(key)}}
        if remote and (row["metadata"]["doi"] or item.get("archive_location")):
            try:
                if item.get("archive_location"):
                    data = lookup_arxiv(item["archive_location"])
                    row["metadata"]["lookup"] = {"provider": "arXiv", "found": bool(data), "data": data}
                elif provider == "openalex":
                    data = lookup_openalex(row["metadata"]["doi"])
                    row["metadata"]["lookup"] = {"provider": "OpenAlex", "found": bool(data), "title": data.get("title")}
                    row["retraction"] = {"status": "metadata signal only", "is_retracted": data.get("is_retracted"), "note": "Metadata flags require manual review; no substantive source check was performed."}
                else:
                    data = lookup_doi(row["metadata"]["doi"])
                    row["metadata"]["lookup"] = {"provider": "Crossref", "found": bool(data), "title": (data.get("title") or [""])[0]}
                    remote_title = (data.get("title") or [""])[0]
                    row["metadata"]["comparison"] = {"title_matches_casefolded": bool(item.get("title") and remote_title and item["title"].casefold() == remote_title.casefold()), "local_title": item.get("title"), "remote_title": remote_title}
                    relations = data.get("relation", {})
                    row["retraction"] = {"status": "metadata signal only", "relations": relations, "note": "Metadata relation hints require manual review; no substantive source check was performed."}
            except Exception as error:
                row["metadata"]["lookup"] = {"provider": "arXiv" if item.get("archive_location") else provider, "error": str(error)}
        results.append(row)
    return results


def main(argv):
    parser = argparse.ArgumentParser(prog="bibliography")
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export-csl"); export.add_argument("--input"); export.add_argument("--output")
    imp = sub.add_parser("import"); imp.add_argument("file"); imp.add_argument("--format", default="auto"); imp.add_argument("--remote", action="store_true"); imp.add_argument("--provider", choices=("crossref", "openalex"), default="crossref"); imp.add_argument("--output")
    check = sub.add_parser("check")
    check.add_argument("--remote", action="store_true")
    check.add_argument("--provider", choices=("crossref", "openalex"), default="crossref")
    sub.add_parser("duplicates")
    args = parser.parse_args(argv)
    try:
        if args.command == "export-csl":
            rendered = json.dumps(export_csl(args.input), ensure_ascii=False, indent=2) + "\n"
            if args.output:
                Path(args.output).write_text(rendered, encoding="utf-8")
            else:
                print(rendered, end="")
        elif args.command == "import":
            result = {"schema": "researchgraph-bibliography-review/1", "source": Path(args.file).name, "items": review(read_items(args.file, args.format), remote=args.remote, provider=args.provider)}
            target = Path(args.output) if args.output else ROOT / "dist" / "bibliography-import-review.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("Staged review: " + str(target))
        else:
            rows = review(export_csl(), existing=[], remote=getattr(args, "remote", False),
                          provider=getattr(args, "provider", "crossref"))
            if args.command == "duplicates":
                rows = [r for r in rows if r["duplicate_of"]]
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print("bibliography: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
