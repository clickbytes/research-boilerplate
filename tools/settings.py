"""Portable project settings. Keep the core usable on a bare Python 3.10 install."""

import copy
import json
from pathlib import Path
import re

import records as R

FORMATS = ("md", "html", "docx", "pdf", "json", "bibtex", "csl", "latex", "epub", "jats")
DEFAULTS = {
    "project": dict(title="", language="en", discipline="general", orcid="", doi=""),
    "export": dict(formats=list(FORMATS[:5]), bibliography=True, table_of_contents=True, math=True),
    "website": dict(enabled=False, provider="github-pages", theme="academic", knowledge_graph=True,
                    timeline=True, search=True),
    "publication": dict(github_releases=True, zenodo=False, require_author_approval=True),
    "verification": dict(validate_records=True, check_citations=True, reproduce_experiments=False),
    "agents": dict(delegation=True, independent_review=True, track_costs=True),
}


def _portable(text):
    """Subset for 3.10. One section/key per line, double-quoted strings and flat arrays."""
    sections = {}
    current = None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        header = re.fullmatch(r"\[(\w+)\]\s*(?:#.*)?", line)
        if header and header[1] not in sections:
            current = sections[header[1]] = {}
            continue
        key, sep, value = line.partition("=")
        key = key.strip()
        if current is None or not sep or not re.fullmatch(r"\w+", key) or key in current:
            raise ValueError(f"invalid or repeated setting at line {n}")
        value = value.strip()
        item, end = json.JSONDecoder().raw_decode(value)
        if value[end:].strip() and not value[end:].strip().startswith("#"):
            raise ValueError(f"unexpected text at line {n}")
        current[key] = item
    return sections


def load(root=None):
    """An older fork without a configuration file receives the same safe defaults."""
    config = copy.deepcopy(DEFAULTS)
    path = Path(root or R.ROOT) / "research.toml"
    if not path.is_file():
        return config
    text = path.read_text(encoding="utf-8")
    try:
        try:
            import tomllib
        except ImportError:
            parsed = _portable(text)
        else:
            parsed = tomllib.loads(text)
        for group, values in parsed.items():
            if group not in config or not isinstance(values, dict):
                raise ValueError(f"unknown section {group}")
            for key, value in values.items():
                if key not in config[group] or type(value) is not type(config[group][key]):
                    raise ValueError(f"unknown setting or wrong type for {group}.{key}")
                if isinstance(value, str) and any(ord(c) < 32 for c in value):
                    raise ValueError(f"control character in {group}.{key}")
                config[group][key] = value
        formats = config["export"]["formats"]
        if not formats or any(f not in FORMATS for f in formats) or len(formats) != len(set(formats)):
            raise ValueError("use unique export formats from " + ", ".join(FORMATS))
        if config["website"]["provider"] != "github-pages" or config["website"]["theme"] != "academic":
            raise ValueError("supported website provider and theme are github-pages and academic")
        if not config["publication"]["require_author_approval"]:
            raise ValueError("publication requires author approval")
        if not config["verification"]["validate_records"]:
            raise ValueError("record validation is required")
        project = config["project"]
        if not re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*", project["language"]):
            raise ValueError("invalid project.language")
        if project["doi"] and not re.fullmatch(r"10\.\d{4,9}/\S+", project["doi"]):
            raise ValueError("invalid project.doi")
        if project["orcid"]:
            code = project["orcid"]
            if not re.fullmatch(r"(?:\d{4}-){3}\d{3}[\dX]", code):
                raise ValueError("expected an ORCID in the form 0000-0000-0000-0000")
            total = 0
            for digit in code.replace("-", "")[:-1]:
                total = (total + int(digit)) * 2
            if "0123456789X"[(12 - total % 11) % 11] != code[-1]:
                raise ValueError("invalid ORCID check digit")
        return config
    except ValueError as exc:
        raise ValueError(f"research.toml: {exc}") from exc
