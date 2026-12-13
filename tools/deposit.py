"""Prepare Zenodo metadata and optionally upload a private draft for author review."""

import argparse
import json
import os
from pathlib import Path
import re
import urllib.request
import urllib.error

import editions
import package
import records as R
import settings


def proposal(info):
    creator = {"name": info["author"]}
    if info["orcid"]:
        creator["orcid"] = info["orcid"]
    metadata = dict(title=info["title"], creators=[creator], version=info["version"],
                    upload_type="publication", publication_type="other",
                    description=f"Research compendium at revision {info['revision']}. See the paper, evidence and licence files in the archive.")
    if info["doi"]:
        metadata["doi"] = info["doi"]
    return {"metadata": metadata}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, token, method, data):
    if isinstance(data, dict):
        payload, mime = json.dumps(data).encode(), "application/json"
    else:
        payload, mime = data, "application/octet-stream"
    req = urllib.request.Request(url, data=payload, method=method,
                                 headers={"Authorization": "Bearer " + token, "Content-Type": mime})
    try:
        with urllib.request.build_opener(_NoRedirect()).open(req, timeout=120) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise ValueError(f"Zenodo returned HTTP {error.code}. Check the draft in your account.") from error


def create_draft(folder, info, token, *, sandbox=True, send=request):
    """Stop at a draft. The author checks rights, files, authors and DOI in Zenodo."""
    package.verify(folder)
    archive = folder / "research-crate.zip"
    crate = json.loads((folder / "ro-crate-metadata.json").read_text(encoding="utf-8"))
    dataset = crate["@graph"][1]
    if dataset["name"] != info["title"] or dataset["description"] != info["subtitle"]:
        raise ValueError("the package is from another revision, prepare it again")
    host = "https://sandbox.zenodo.org" if sandbox else "https://zenodo.org"
    draft = send(host + "/api/deposit/depositions", token, "POST", {})
    number = str(draft["id"])
    if not number.isdigit():
        raise ValueError("invalid deposit identifier")
    print("Draft created. Inspect it before retrying:", host + "/uploads/" + number, flush=True)
    bucket = draft["links"]["bucket"]
    if not re.fullmatch(re.escape(host) + r"/api/files/[\da-fA-F-]+/?", bucket):
        raise ValueError("unexpected upload location")
    send(bucket.rstrip("/") + "/" + archive.name, token, "PUT", archive.read_bytes())
    send(host + "/api/deposit/depositions/" + number, token, "PUT", proposal(info))
    return number


def main(argv):
    parser = argparse.ArgumentParser(prog="research.py zenodo")
    parser.add_argument("--create-draft", choices=("sandbox", "production"))
    parser.add_argument("--confirm-version")
    args = parser.parse_args(argv)
    config = settings.load()
    info = editions.metadata(config)
    if not args.create_draft:
        print(json.dumps(proposal(info), indent=2, ensure_ascii=False))
        return 0
    if not config["publication"]["zenodo"] or args.confirm_version != info["version"]:
        raise ValueError("enable publication.zenodo and confirm the exact release with --confirm-version")
    package.allow_publication(config, info, "zenodo")
    sandbox = args.create_draft == "sandbox"
    key = "ZENODO_SANDBOX_TOKEN" if sandbox else "ZENODO_TOKEN"
    token = os.environ.get(key)
    if not token:
        raise ValueError("missing " + key)
    create_draft(Path(R.ROOT) / "dist/publication/release", info, token, sandbox=sandbox)
    print("The author must review and publish the draft in Zenodo.")
    return 0
