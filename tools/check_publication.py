"""Inspect real exports, local link targets and offline archives after the CI build."""
from base64 import b64decode
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import editions
import package
import records as R
import settings


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        ident = values.get("id")
        if ident:
            if ident in self.ids:
                raise ValueError(f"duplicate HTML id {ident}")
            self.ids.add(ident)
        for key in ("href", "src"):
            if values.get(key):
                self.urls.append(values[key])


def check_site(folder):
    page = Links()
    page.feed((folder / "index.html").read_text(encoding="utf-8"))
    for link in page.urls:
        url = urlsplit(link)
        if url.scheme in ("https", "http", "mailto"):
            continue
        if url.scheme or url.netloc:
            raise ValueError(f"unexpected link {link}")
        if url.path:
            path = (folder / unquote(url.path)).resolve()
            if not path.is_relative_to(folder.resolve()) or not path.is_file():
                raise ValueError(f"missing local asset {link}")
        elif url.fragment and unquote(url.fragment) not in page.ids:
            raise ValueError(f"missing local anchor {link}")
    missing = set(R.load_all()) - page.ids
    if missing:
        raise ValueError(f"records missing from portal: {sorted(missing)}")


def check_formats(folder):
    for name in editions.FILES.values():
        if not (folder / name).is_file():
            raise ValueError(f"missing {name}")
    if not (folder / "paper.pdf").read_bytes().startswith(b"%PDF-"):
        raise ValueError("invalid PDF")
    if ET.parse(folder / "paper.xml").getroot().tag != "article":
        raise ValueError("missing JATS article")
    with ZipFile(folder / "paper.docx") as word:
        doc = ET.fromstring(word.read("word/document.xml"))
        if not "".join(doc.itertext()).strip():
            raise ValueError("empty Word document")
    with ZipFile(folder / "paper.epub") as book:
        if book.read("mimetype") != b"application/epub+zip":
            raise ValueError("invalid EPUB")
    data = json.loads((folder / "research.json").read_text(encoding="utf-8"))
    if set(data["records"]) != set(R.load_all()):
        raise ValueError("exported records do not match checkout")


def check_math():
    """Exercise a synthetic equation in both web and editable Word outputs."""
    text = "# Example\n\nReader\n\n## Distance\n\nA constant speed gives $d = vt$.\n"
    config = settings.load()
    config["export"]["math"] = True
    with tempfile.TemporaryDirectory(dir=Path(R.ROOT) / "dist") as tmp:
        folder = Path(tmp)
        image = folder / "sample.png"
        image.write_bytes(b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="))
        text += f"\n![Sample](../dist/{folder.name}/sample.png)\n\n| x | y |\n|---|---|\n| 1 | 2 |\n"
        editions.compile_to(folder, ["html", "docx"], config, text=text)
        html = (folder / "paper.html").read_text(encoding="utf-8")
        if "data:image/png;base64," not in html or "<table" not in html:
            raise ValueError("missing embedded figure or table")
        if "<math" not in html:
            raise ValueError("missing MathML")
        with ZipFile(folder / "paper.docx") as word:
            if b"<w:tbl>" not in word.read("word/document.xml") or not any(
                    name.startswith("word/media/") for name in word.namelist()):
                raise ValueError("missing Word figure or table")
            if b"oMath" not in word.read("word/document.xml"):
                raise ValueError("missing editable equation")


def main():
    dist = Path(R.ROOT) / "dist"
    check_formats(dist / "exports")
    check_math()
    check_site(dist / "publication/site")
    release = dist / "publication/release"
    package.verify(release)
    for name in ("research-crate.zip", "offline-site.zip"):
        with ZipFile(release / name) as z, tempfile.TemporaryDirectory() as temp:
            z.extractall(temp)
            package.verify(Path(temp))
            if name == "offline-site.zip":
                check_site(Path(temp))
            else:
                ET.parse(Path(temp) / "graph.graphml")
                json.loads((Path(temp) / "ro-crate-metadata.json").read_text(encoding="utf-8"))
    print("Verified formats, equations, figures, tables, portal links, record coverage and both archived manifests")


if __name__ == "__main__":
    main()
