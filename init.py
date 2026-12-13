#!/usr/bin/env python3
"""First set-up, in one command. Standard library only.

Starting a project in a clean clone of your GitHub fork (once):

    python init.py --fork

    reads the title, slug and author from origin and creates a free version branch.
    Pass --name, --author or --slug to override the defaults.

Naming a copy explicitly, without switching branches:

    python init.py --name "My Project" --slug my-project --author "J. Smith" --repo owner/my-project

    names the project in every file that states it, removes the worked example
    (keep it with --keep-examples), installs the commit gate and builds.

After cloning a project that already exists:

    python init.py

    checks the machine, installs the commit gate and validates.

    python init.py --self-test    is its own test
"""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import records as R  # noqa: E402

NAME = "Research Boilerplate"

# The worked example: these files, every record marked `example: yes`, and every
# block between `example:start` and `example:end` in the analysis guide and bibliography.
EXAMPLE_FILES = ["analysis/example_estimate.py", "analysis/results/example.csv", "tests/test_example.py"]
BLOCK_RE = re.compile(r"^(?:<!--|%) example:start.*?^(?:<!--|%) example:end[^\n]*\n", re.S | re.M)


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(r.stderr.strip() or "git %s failed" % args[0])
    return r.stdout.strip()


def github_repo(remote):
    """Extract only owner/name. Never copy an HTTPS credential into the citation or an error."""
    m = re.fullmatch(r"(?:(?:https?|ssh|git)://(?:[^/]*@)?github\.com(?::\d+)?/|git@github\.com:)"
                     r"([^/]+/[^/]+)/?", remote, re.I)
    return m.group(1).removesuffix(".git") if m else ""


def first_minor(keep):
    """Skip inherited version tags and branches without renaming or deleting any ref."""
    used = [0]
    if keep:
        used.extend(int(i["fields"]["version"].split(".")[1]) for i in R.load("iteration"))
    if os.path.exists(R.path(".git")):
        refs = git("for-each-ref", "--format=%(refname)", "refs/tags", "refs/heads/version",
                   "refs/remotes/origin/version")
        for ref in refs.splitlines():
            m = re.fullmatch(r"refs/tags/v0\.(\d+)\.\d+", ref) or re.fullmatch(
                r"refs/(?:heads|remotes/origin)/version/0\.(\d+)", ref)
            if m:
                used.append(int(m.group(1)))
    return "0.%d" % (max(used) + 1)


def replace_line(rel, pattern, replacement):
    text = R.read_text(R.path(rel))
    text, count = re.subn(pattern, lambda _: replacement, text, count=1, flags=re.M)
    if not count:
        sys.exit("missing template field in " + rel)
    R.write_text(R.path(rel), text)


def rename(name, slug, author, repo):
    # Replace each field once, even when the new title contains the old title or slug.
    replace_line("pyproject.toml", r'^name = .*$', 'name = "%s"' % slug)
    replace_line("CITATION.cff", r"^title: .*$", "title: " + json.dumps(name, ensure_ascii=False))
    replace_line("CITATION.cff", r"^  - name: .*$", "  - name: " + json.dumps(author, ensure_ascii=False))
    replace_line("CITATION.cff", r"^repository-code: .*$", 'repository-code: "https://github.com/%s"' % repo)
    replace_line("HYPOTHESIS.md", r"^# .*: the hypothesis$", "# %s: the hypothesis" % name)
    replace_line("manuscript/00-front.md", r"^# .*\n\n[^\n]+", "# %s\n\n%s" % (name, author))
    replace_line("tools/readme-template.md", r"^# .*\n\n<!-- fork:start -->(?s:.*?)^<!-- fork:end -->\n",
                 "# %s\n\n" % name)


def start_version(minor):
    """The boilerplate's releases and dates are not the project's history."""
    import release
    version = minor + ".0"
    today = datetime.date.today().isoformat()
    replace_line("CHANGELOG.md", r"^## Unreleased\b(?s:.*)\Z", "## Unreleased\n")
    release.set_version_files(version)
    replace_line("decisions/D-0001.md", r"^date: .*$", "date: " + today)
    replace_line("decisions/D-0001.md", r"^introduced: .*$", "introduced: " + version)
    replace_line("questions/Q-0001.md", r"^introduced: .*$", "introduced: " + version)
    replace_line("questions/Q-0001.md", r"^\d{4}-\d{2}-\d{2}: not started\.", today + ": not started.")
    replace_line("tasks/T-0001.md", r"^raised: .*$", "raised: " + version)


def strip_examples():
    gone = []
    for rec in R.load_all().values():
        if rec["fields"].get("example") == "yes":
            os.remove(R.path(rec["path"]))
            gone.append(rec["id"])
    keep = [i for i in R.ledger() if i not in gone]
    head = [line for line in R.read_text(R.path(R.LEDGER)).split("\n") if line.startswith("#")]
    R.write_text(R.path(R.LEDGER), "\n".join(head + keep) + "\n")
    for rel in EXAMPLE_FILES:
        if os.path.isfile(R.path(rel)):
            os.remove(R.path(rel))
    for rel in ("analysis/README.md", "references.bib"):
        p = R.path(rel)
        R.write_text(p, BLOCK_RE.sub("", R.read_text(p)).rstrip() + "\n")
    return gone


def install_gate():
    if not os.path.exists(R.path(".git")):
        return "not a git checkout: the commit gate was not installed"
    r = subprocess.run(["git", "config", "core.hooksPath", "tools/hooks"], cwd=ROOT)
    return "commit gate installed (tools/hooks/pre-commit)" if r.returncode == 0 else "git refused the hook path"


def self_test():
    if not R.is_template():
        print("init: self-test skipped: this project is already named, and the test names a project from the boilerplate")
        return 0
    tmp = tempfile.mkdtemp(prefix="init-test-")
    try:
        for label, extra in (("with the example removed", []), ("with the example kept", ["--keep-examples"])):
            copy = os.path.join(tmp, "copy" + str(len(extra)))
            shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", ".venv"))
            run = lambda *a: subprocess.run([sys.executable] + list(a), cwd=copy, capture_output=True, text=True)
            r = run("init.py", "--name", "A Test Project", "--slug", "a-test-project",
                    "--author", "A. Tester", "--repo", "tester/a-test-project", *extra)
            assert r.returncode == 0, "%s, init failed:\n%s%s" % (label, r.stdout, r.stderr)
            c = run("build.py", "--check")
            assert c.returncode == 0, "%s, the validator refuses the new project:\n%s" % (label, c.stdout)
            t = run("-m", "unittest", "discover", "-s", "tests", "-t", ".")
            assert t.returncode == 0, "%s, the new project's own tests fail:\n%s" % (label, t.stderr[-3000:])
            readme = R.read_text(os.path.join(copy, "README.md"))
            assert "A Test Project" in readme and NAME not in readme, "the README still names the boilerplate"
            assert os.path.isfile(os.path.join(copy, "claims", "C-0001.md")) == bool(extra), label
            version = "0.2.0" if extra else "0.1.0"
            assert "**Version %s**, in progress, draft" % version in readme, label + ": incorrect first draft"
            assert ("Last closed iteration" in readme) == bool(extra), label + ": the README misstates the iterations"
            if not extra:
                for sentence in ("No iteration has been closed yet.", "Nothing has been refuted yet.",
                                 "No claim is recorded yet.", "No version has been released yet.",
                                 "The statement of the hypothesis is not written yet."):
                    assert sentence in readme, "%s: the README of an empty project lacks %r" % (label, sentence)
                assert os.path.isfile(os.path.join(copy, "VERSIONS.md")), label
            again = run("init.py", "--name", "Another", "--slug", "another", "--author", "B", "--repo", "b/another")
            assert again.returncode != 0, "a project was named a second time"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("init: self-test passed")
    return 0


def main(argv):
    if argv == ["--self-test"]:
        return self_test()
    if sys.version_info < (3, 10):
        print("Python 3.10 or later is needed; this is %s" % sys.version.split()[0])
        return 1
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fork", action="store_true", help="start a project from a clean clone of a fork")
    parser.add_argument("--keep-examples", action="store_true")
    for field in ("name", "slug", "author", "repo"):
        parser.add_argument("--" + field)
    args = parser.parse_args(argv)
    if argv:
        if not R.is_template():
            parser.error("this project is already named. Use `python init.py` alone to set up a clone")
        if args.fork:
            if not os.path.exists(R.path(".git")):
                parser.error("--fork requires a Git clone")
            if git("status", "--porcelain"):
                parser.error("--fork requires a clean working tree. Commit or stash local work first")
            if not args.repo:
                if "origin" not in git("remote").splitlines():
                    parser.error("missing origin. Supply --repo OWNER/NAME")
                args.repo = github_repo(git("remote", "get-url", "origin"))
            if args.repo and ("https://github.com/" + args.repo).lower() == R.repo_url().lower():
                parser.error("origin points to the template. Clone your fork or supply --repo OWNER/NAME")
        elif not all((args.name, args.slug, args.author, args.repo)):
            parser.error("use --fork or supply --name, --slug, --author and --repo together")
        if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", args.repo or "") or args.repo.split("/")[1] in (".", ".."):
            parser.error("expected a GitHub repository. Supply --repo OWNER/NAME")
        owner, project = args.repo.split("/")
        name, author = args.name or project, args.author or owner
        slug = args.slug or project.strip("-_.").lower()
        if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9._-]*[a-zA-Z0-9])?", slug):
            parser.error("supply a valid package name with --slug")
        if any(not s.strip() or len(s.splitlines()) != 1 or "\n" in s or "\r" in s for s in (name, author)):
            parser.error("the title and author must each fit on one nonempty line")
        minor = first_minor(args.keep_examples)
        if args.fork:
            git("switch", "-c", "version/" + minor)
        rename(name, slug, author, args.repo)
        start_version(minor)
        print("named: %s (%s)" % (name, args.repo))
        if not args.keep_examples:
            print("worked example removed: %s" % ", ".join(sorted(strip_examples())))
    print(install_gate())
    code = subprocess.run([sys.executable, "build.py"], cwd=ROOT).returncode
    if code == 0 and argv:
        print("\nVersion %s is in progress. Review the changes and commit the setup on version/%s." % (R.version(), minor))
        print("See T-0001 for the first formulation and docs/FORK.md for the first iteration.")
    elif code == 0 and R.is_template():
        print("To start your own project in a GitHub fork, run `python init.py --fork`.")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
