"""Local environment checks. Repairs require --fix and never install software."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import editions
import records as R
import render
import settings


def call(args):
    p = subprocess.run(args, cwd=R.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       encoding="utf-8", errors="replace", timeout=90)
    return p.returncode == 0, p.stdout.strip()


def doctor(fix=False):
    checks = []

    def add(name, ok, hint="", optional=False):
        entry = {"check": name, "ok": bool(ok), "optional": optional}
        if not ok:
            entry["remedy"] = hint
        checks.append(entry)

    add("python", sys.version_info >= (3, 10), "Use Python 3.10 or later")
    git = shutil.which("git")
    add("git", git, "Install Git")
    config = None
    try:
        config = settings.load()
        add("configuration", True)
    except (ValueError, OSError) as exc:
        add("configuration", False, str(exc))
    repairs = []
    if git:
        inside, value = call([git, "rev-parse", "--show-toplevel"])
        local = inside and Path(value).resolve() == Path(R.ROOT).resolve()
        add("checkout", local, "Run in a Git clone of the project")
        if local:
            _, hooks = call([git, "config", "--get", "core.hooksPath"])
            if fix and not hooks and (Path(R.ROOT) / "tools/hooks/pre-commit").is_file():
                ok, msg = call([git, "config", "--local", "core.hooksPath", "tools/hooks"])
                if ok:
                    repairs.append("installed local commit gate")
                    hooks = "tools/hooks"
            add("commit_gate", hooks == "tools/hooks",
                "Review existing hooks before changing core.hooksPath" if hooks else "doctor --fix", True)
    if fix:
        built, log = call([sys.executable, "build.py"])
        if built:
            repairs.append("regenerated views")
        else:
            add("repair", False, log[-1200:])
    valid, log = call([sys.executable, "build.py", "--check"])
    add("generated_views", valid, log[-1200:] + " | Correct source errors, then run doctor --fix")
    try:
        pandoc = editions.pandoc()
        ok, help_text = call([pandoc, "--help"])
        supported = ok and "--embed-resources" in help_text
    except (OSError, ValueError):
        supported = False
    add("pandoc", supported, "Install Pandoc with --embed-resources for HTML and publication", True)
    browser = render.browser()
    add("browser", browser, "Install Chrome, Chromium or Edge for PDF", True)
    core = all(row["ok"] or row["optional"] for row in checks)
    return {"ok": core, "checks": checks, "repairs": repairs, "template": R.is_template(),
            "publication_tools": bool(config and supported and
                                      ("pdf" not in config["export"]["formats"] or browser)),
            "next_command": "python research.py next" if core else "python research.py validate"}


def readiness():
    import package
    import verification
    report = doctor()
    audit = verification.audit()
    blockers = [row["check"] for row in report["checks"] if not row["ok"] and not row["optional"]]
    if not report["publication_tools"]:
        blockers.append("missing publication tools or configuration")
    if report["template"]:
        blockers.append("initialise a named project")
    if not audit["ok"]:
        blockers.append("resolve audit errors")
    if not blockers:
        info = editions.metadata(settings.load())
        if not info["released"]:
            blockers.append("prepare a clean release on main or the matching tag")
        try:
            root = Path(R.ROOT) / "dist/publication"
            for name in ("release", "site"):
                package.verify(root / name)
            saved = json.loads((root / "release/research.json").read_text(encoding="utf-8"))
            if saved.get("project") != info:
                blockers.append("rebuild package for current revision")
        except (OSError, ValueError) as exc:
            blockers.append("run publish --dry-run and --verify: " + str(exc))
    return {"ok": not blockers, "blockers": blockers, "issues": audit["issues"],
            "warnings": audit["warnings"], "requires_author": True,
            "manual_checks": ["review citations and limitations", "review reproduction results",
                              "confirm independent review and author approval", "inspect each rendered edition"]}


def run(argv):
    if argv == ["readiness"]:
        return readiness()
    if argv in (["doctor"], ["doctor", "--fix"]):
        return doctor("--fix" in argv)
    raise ValueError("use doctor [--fix] or readiness")
