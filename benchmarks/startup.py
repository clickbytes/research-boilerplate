"""Replay mandatory startup on clean, disposable copies. Count each LF-normalised read.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/startup.py
"""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from unittest.mock import patch

import tiktoken

from evaluate import ROOT, Session, archive, install_candidate


FIXTURES = {
    "newton": ("fd49597168117dca0538c5037e823788ff593dcc", "D-0004"),
    "template": ("0a3e0d5ce245db8f660a4e03c7b0215844e62d3b", "D-0001"),
    "engineering": ("6b792f95142e06a36273fb12644ed88b9323216f", "D-0004"),
}
GUIDES = ("docs/RECORDS.md", "docs/ITERATIONS.md", "docs/DELEGATION.md")
STATUS = ("status", "--short", "--branch")


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, encoding="utf-8")


def clean_tree(root):
    # A disposable root commit gives both routes the same real status without a remote.
    git(root, "init", "--quiet", "--initial-branch=main", "--template=")
    git(root, "add", "--force", ".")
    tree = git(root, "write-tree").strip()
    commit = git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit-tree", tree, "-m", "Startup fixture")
    git(root, "update-ref", "HEAD", commit.strip())


def expected_work(root):
    """Classify the frozen front matter independently of both CLIs."""
    groups = {"actionable": [], "blocked": []}
    for folder, pattern in (("tasks", "T-*.md"), ("questions", "Q-*.md")):
        for path in sorted((root / folder).glob(pattern)):
            head = path.read_text(encoding="utf-8").split("---\n", 2)[1]
            fields = dict(re.findall(r"^(\w+):[ \t]*(.*)$", head, re.M))
            if fields["status"] not in ("open", "proposed"):
                continue
            ready = (fields["needs"] == "[data]" and fields.get("blocked_by", "[]") == "[]"
                     and fields.get("sort", "work") == "work")
            groups["actionable" if ready else "blocked"].append(path.stem)
    return groups


def measure(root, name, revision, scope, encoding):
    original = root / "original"
    archive(original, revision)
    groups = expected_work(original)
    project = (original / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r'^version\s*=\s*"([^"]+)"', project, re.M)[1]
    candidate = root / "candidate"
    shutil.copytree(original, candidate)
    install_candidate(candidate)
    guides = [p for p in GUIDES if (ROOT / p).is_file()]
    for path in ["AGENTS.md", *guides]:
        (candidate / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, candidate / path)

    result = {"revision": revision, "expected": groups, "errors": []}
    errors = result["errors"]
    # Keep Git configuration, hooks and caller repository overrides out of both runs.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, PYTHONDONTWRITEBYTECODE="1",
               GIT_AUTHOR_DATE="2000-01-01T00:00:00Z", GIT_COMMITTER_DATE="2000-01-01T00:00:00Z")
    with patch.dict(os.environ, env, clear=True):
        for route, path in (("original", original), ("candidate", candidate)):
            clean_tree(path)
            session = Session(path, route, encoding, str)
            session.file("AGENTS.md")
            if route == "original":
                session.file("build/BRIEF.md")
                work = session.cli("work")
                listed = set(re.findall(r"^\s+([TQ]-\d{4})\b", work, re.M))
                if listed != set(groups["actionable"] + groups["blocked"]):
                    errors.append("work disagrees with frozen open IDs")
                data = re.search(r"^data \((\d+)\)[^\n]*\n((?: +[TQ]-\d{4}[^\n]*\n)*)", work, re.M)
                if (not data or int(data[1]) != len(groups["actionable"]) or
                        set(re.findall(r"^ +([TQ]-\d{4})", data[2], re.M)) != set(groups["actionable"])):
                    errors.append("work data count or IDs disagree with frozen actionable work")
            else:
                start = session.cli("start")
            status = session.record(["git", *STATUS], time.perf_counter(), git(path, *STATUS))
            if status != "## main\n":
                errors.append(f"{route} unexpected status {status!r}")
            for read in session.reads:
                if read.status or not read.stdout.strip():
                    errors.append(f"{read.request} failed or empty {read.stderr}")
            counts = {" ".join(r.request): r.tokens for r in session.reads}
            result[route] = {"tokens": counts, "mandatory": sum(counts.values())}

    required = [r"\b" + re.escape(version) + r"\b", r"branch main\b", r"\b0 changed paths\b",
                scope, r"T-0001\b.*\bauthor\b", r"overturned none",
                rf"\b{len(groups['actionable'])} actionable, {len(groups['blocked'])} blocked\b"]
    if name == "engineering":
        required.append(r"^next T-0003\b")
    errors.extend(term for term in required if not re.search(term, start, re.I | re.M))
    result["start"] = start
    optional = Session(candidate, "guides", encoding, str)
    for guide in guides:
        optional.file(guide)
    extras = {r.request[-1]: r.tokens for r in optional.reads}
    total = result["candidate"]["mandatory"]
    result["specialist"] = {"tokens": extras, "with_each": {p: total + n for p, n in extras.items()},
                            "with_all": total + sum(extras.values())}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    encoding = tiktoken.get_encoding("o200k_base")
    with tempfile.TemporaryDirectory(prefix="startup-") as directory:
        runs = {name: measure(Path(directory) / name, name, ref, scope, encoding)
                for name, (ref, scope) in FIXTURES.items()}
    report = json.dumps(dict(encoding=encoding.name, tiktoken=tiktoken.__version__, fixtures=runs),
                        ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(report + "\n", encoding="utf-8")
    else:
        print(report)
    return int(any(run["errors"] for run in runs.values()))


if __name__ == "__main__":
    raise SystemExit(main())
