"""Assemble a local release candidate and static site. This module never deploys."""

import argparse
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import editions
import records as R
import settings


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def manifest(folder):
    return {p.relative_to(folder).as_posix(): digest(p) for p in sorted(folder.rglob("*"))
            if p.is_file() and p != folder / "SHA256SUMS"}


def seal(folder):
    checks = manifest(folder)
    text = "".join(f"{sha}  {name}\n" for name, sha in checks.items())
    (folder / "SHA256SUMS").write_text(text, encoding="utf-8", newline="\n")


def verify(folder):
    path = folder / "SHA256SUMS"
    expected = "".join(f"{sha}  {name}\n" for name, sha in manifest(folder).items())
    if not expected or path.read_text(encoding="utf-8") != expected:
        raise ValueError(f"checksum mismatch, missing or extra file in {folder}")


def crate(folder, info):
    """Describe the files included in this object, relative to the archive root."""
    files = manifest(folder)
    author = "https://orcid.org/" + info["orcid"] if info["orcid"] else "#author"
    dataset = {"@id": "./", "@type": "Dataset", "name": info["title"], "version": info["version"],
               "description": info["subtitle"], "author": {"@id": author},
               "license": {"@id": "LICENSE"}, "inLanguage": info["lang"],
               "hasPart": [{"@id": f} for f in files]}
    if info["doi"]:
        dataset["identifier"] = "https://doi.org/" + info["doi"]
    if info["released"]:
        dates = dict((v, date) for v, date, _ in R.released())
        dataset["datePublished"] = dates[info["version"]]
    graph = [{"@id": "ro-crate-metadata.json", "@type": "CreativeWork",
              "conformsTo": {"@id": "https://w3id.org/ro/crate/1.1"}, "about": {"@id": "./"}},
             dataset, {"@id": author, "@type": "Person", "name": info["author"]}]
    for name, checksum in files.items():
        graph.append({"@id": name, "@type": "File", "sha256": checksum,
                      "contentSize": str((folder / name).stat().st_size)})
    data = {"@context": "https://w3id.org/ro/crate/1.1/context", "@graph": graph}
    (folder / "ro-crate-metadata.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                                                   encoding="utf-8")


def archive(folder, target):
    with ZipFile(target, "w", ZIP_DEFLATED) as z:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(folder).as_posix())
    with ZipFile(target) as z:
        if z.testzip():
            raise ValueError("archive failed verification")


def allow_publication(config, info, target):
    if not info["released"] or R.is_template(R.ROOT) or info["dirty"]:
        raise ValueError("publication requires a clean, named release")
    if target == "pages" and not config["website"]["enabled"]:
        raise ValueError("Pages is disabled in research.toml")
    if target == "release" and not config["publication"]["github_releases"]:
        raise ValueError("GitHub releases are disabled in research.toml")


def prepare(target="preview"):
    import portal

    editions.checked()
    config = settings.load()
    info = editions.metadata(config)
    if target != "preview":
        allow_publication(config, info, target)
    if config["verification"]["reproduce_experiments"]:
        import verification
        if not verification.reproduce()["ok"]:
            raise ValueError("reproduction failed, run research.py reproduce for details")
    root = Path(R.ROOT).resolve()
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    if dist.resolve().parent != root or dist.is_symlink():
        raise ValueError("dist must be local to this checkout")
    with tempfile.TemporaryDirectory(dir=dist) as temp:
        stage = Path(temp) / "publication"
        site = stage / "site"
        downloads = site / "downloads"
        # Always include the readable paper and machine-readable record snapshot.
        formats = list(dict.fromkeys([*config["export"]["formats"], "md", "html", "json"]))
        editions.compile_to(downloads, formats, config, info=info)
        for rel in ("build/BRIEF.md", "CITATION.cff", "LICENSE", "CREDITS.md", "REUSE.toml",
                    "VERSIONS.md", "CHANGELOG.md", "references.bib"):
            shutil.copyfile(root / rel, downloads / Path(rel).name)
        if (root / "LICENSES").is_dir():
            shutil.copytree(root / "LICENSES", downloads / "LICENSES")
        snapshot = json.loads((downloads / "research.json").read_text(encoding="utf-8"))
        import readers
        import explore
        from graph import Graph
        graph = explore.graph_data(Graph())
        for fmt, name in (("graphml", "graph.graphml"), ("jsonld", "graph.jsonld"), ("mermaid", "graph.mmd")):
            (downloads / name).write_text(explore.export(graph, fmt), encoding="utf-8")
        with tempfile.TemporaryDirectory(dir=temp) as views:
            readers.render_audiences(Path(views))
            archive(Path(views), downloads / "reader-editions.zip")
        for receipt in sorted((root / "translations").glob("*/review.json")):
            language = receipt.parent.name
            if readers.translation(language, "status") != "approved":
                raise ValueError(f"{language} translation is stale or no longer approved")
            readers.translation(language, "export")
            edition = dist / "translations" / language
            archive(edition, downloads / f"paper-{language}.zip")
            if (edition / "paper.html").is_file():
                shutil.copyfile(edition / "paper.html", downloads / f"paper-{language}.html")
        crate(downloads, info)
        seal(downloads)
        verify(downloads)
        archive(downloads, stage / "research-crate.zip")
        (stage / "research-crate.zip").rename(downloads / "research-crate.zip")
        seal(downloads)
        names = sorted(p.name for p in downloads.iterdir() if p.is_file())
        portal.build(site, snapshot, config, names)
        if not (site / "index.html").is_file():
            raise ValueError("site has no index")
        verify(downloads)
        seal(site)
        verify(site)
        attachments = stage / "release"
        attachments.mkdir()
        for name in names:
            if name != "SHA256SUMS":
                shutil.copyfile(downloads / name, attachments / name)
        archive(site, attachments / "offline-site.zip")
        seal(attachments)
        verify(attachments)
        if editions.revision() != (info["revision"], info["dirty"]):
            raise ValueError("checkout changed while preparing publication")
        editions.replace_tree(stage, dist / "publication")
    return dist / "publication"


def main(argv):
    parser = argparse.ArgumentParser(prog="research.py " + argv[0])
    if argv[0] == "serve":
        parser.add_argument("--port", type=int, default=8000)
        args = parser.parse_args(argv[1:])
        if not 0 <= args.port <= 65535:
            parser.error("port must be between 0 and 65535")
        site = prepare() / "site"
        handler = partial(SimpleHTTPRequestHandler, directory=str(site))
        with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
            print(f"Preview http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return 0
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--dry-run", action="store_true", help="build locally without publishing")
    modes.add_argument("--prepare", choices=["release", "pages"], help="check opt-in and build CI artifacts only")
    modes.add_argument("--verify", action="store_true", help="verify the current package without rebuilding")
    args = parser.parse_args(argv[1:])
    if args.verify:
        for name in ("site", "release"):
            verify(Path(R.ROOT) / "dist/publication" / name)
        print("Verified site and release checksums")
    else:
        folder = prepare(args.prepare or "preview")
        print(f"Prepared {folder} locally. Nothing was uploaded.")
    return 0
