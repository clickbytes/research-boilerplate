"""One JSON envelope for host agents. Legacy query clients retain their native schema."""
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

import query
import records as R

SCHEMA = "researchgraph-agent/1"
MODULES = {
    "agentflow": "next packet handoff execute verify record finish iterate",
    "delegation": "delegate",
    "upgrade": "upgrade",
    "diagnostics": "doctor readiness",
    "benchmark": "benchmark",
}
RUNNERS = {name: module for module, names in MODULES.items() for name in names.split()}
NATIVE = {*query.READS, "audit", "reproduce"}


def catalog():
    """Group by intent so a small model can select a family before reading a guide."""
    return {
        "resume": "start work next handoff status changes",
        "read": "stat show find outline get context trace impact review timeline graph contradictions gaps diff",
        "work": "packet execute record verify iterate finish delegate resources panel",
        "edit": "init new set sync upgrade",
        "check": "doctor validate check audit reproduce readiness benchmark",
        "publish": "bibliography export editions translation serve publish zenodo",
        "transport": "mcp",
    }


GUIDES = {
    "resources": "resources.md",
    "agentflow": "agentflow.md", "delegation": "delegation-cli.md", "upgrade": "upgrade.md",
    "benchmark": "AGENTS-CLI.md", "diagnostics": "AGENTS-CLI.md", "panel": "panel.md",
    "bibliography": "bibliography.md", "audit": "verification.md", "reproduce": "verification.md",
    "init": "FORK.md", **{c: "PUBLICATION.md" for c in catalog()["publish"].split() if c != "bibliography"},
    **{c: "explore.md" for c in ("graph", "contradictions", "gaps", "diff")},
}


def discover(argv):
    if not argv:
        return {"commands": catalog(), "usage": "python research.py --json COMMAND [ARGS]",
                "details": "discover COMMAND", "first": "start", "then": "next",
                "protocol": SCHEMA, "template": R.is_template()}
    name = argv[0]
    if len(argv) != 1 or not any(name in group.split() for group in catalog().values()):
        raise ValueError("use discover followed by one listed command")
    guide = GUIDES.get(RUNNERS.get(name, name), "CLI.md")
    path = Path(R.ROOT) / "docs" / guide
    lines = path.read_text(encoding="utf-8").splitlines()
    prefix = "python research.py " + name
    examples = [line.strip() for line in lines if line.strip().startswith(prefix + " ")
                or line.strip() == prefix]
    fallback = {"show": " ID", "timeline": " --as-of YEAR", "graph": " --format graphml",
                "diff": " HEAD~1 HEAD", "new": ' task "TITLE"', "set": " T-NNNN status done",
                "check": " C-NNNN", "init": " --fork"}
    if not examples:
        examples = [prefix + fallback.get(name, "")]
    effects = {
        "resources": "local settings, resource ledger and explicit command execution",
        "init": "setup", "new": "research records", "set": "research records",
        "upgrade": "project files with --apply", "doctor": "views and Git hooks with --fix",
        "panel": "local files and optional provider", "bibliography": "optional metadata provider",
        "zenodo": "optional remote draft", "check": "project code", "reproduce": "project code",
        "publish": "artifacts and configured reproduction", "serve": "local server and configured reproduction",
        "iterate": "checkpoint and generated views", "delegate": "local budget ledger",
        "translation": "translation files", "export": "local artifacts", "editions": "local artifacts",
    }
    return {"effects": effects.get(name, "local checkout only"), "name": name, "guide": "docs/" + guide, "examples": list(dict.fromkeys(examples))[:5],
            "mode": "stdio" if name == "mcp" else "stream" if name == "serve" else "request",
            "native_json": name in NATIVE}


def child(args):
    # Capture Python and subprocess output at the process boundary, including argparse failures.
    result = subprocess.run([sys.executable, *args], cwd=R.ROOT, capture_output=True,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                            encoding="utf-8", errors="replace", timeout=1800)
    try:
        data = json.loads(result.stdout)
    except ValueError:
        data = {"text": result.stdout.rstrip()}
    return result.returncode, data, result.stderr.strip()


def dispatch(argv):
    name = argv[0]
    if name == "discover":
        return 0, discover(argv[1:]), ""
    if name in RUNNERS:
        data = importlib.import_module(RUNNERS[name]).run(argv)
        return (1 if data.get("ok") is False else 0), data, ""
    if name == "init":
        return child(["init.py", *argv[1:]])
    if name in ("mcp", "serve"):
        raise ValueError("use " + name + " directly for a long-running transport")
    if name in NATIVE and "--legacy" not in argv and "--recursive" not in argv:
        argv = [*argv, "--json"]
    return child(["research.py", *argv])


def main(args):
    argv = args[1:] if args[:1] == ["--json"] else args[:]
    if "--json" in argv:
        argv.remove("--json")
    if not argv:
        argv = ["discover"]
    name = argv[0]
    try:
        if "--json" in argv or name == "--json":
            raise ValueError("use a single JSON flag")
        code, data, error = dispatch(argv)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        code, data, error = 2, None, str(exc)
    response = {"schema": SCHEMA, "command": name, "ok": code == 0, "data": data}
    if error:
        response["error" if code else "diagnostic"] = error
    if code and not error:
        response["error"] = "command failed, inspect data"
    text = json.dumps(response, ensure_ascii=False, separators=(",", ":"))
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write((text + "\n").encode())
    else:
        print(text)
    return code
