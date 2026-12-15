"""Small, local workflow helpers for bounded agent work. No provider or shell execution."""
import json
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import records as R
from workqueue import classify, priority, programme_order

STATE = ".researchgraph/agentflow.json"


def _records():
    return R.load_all()


def _state():
    p = Path(R.ROOT, STATE)
    if not p.exists():
        return {"schema": "agentflow/1", "sessions": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError("agentflow state is unreadable; preserve it and repair the JSON") from e
    if not isinstance(data, dict) or data.get("schema") != "agentflow/1" or not isinstance(data.get("sessions"), dict):
        raise ValueError("agentflow state has an unsupported schema")
    required = {"id", "status", "revision", "decisions", "failed_directions", "next_step"}
    if (any(not isinstance(row, dict) or not required.issubset(row) for row in data["sessions"].values())
            or not isinstance(data.get("iterations", {}), dict)):
        raise ValueError("invalid handoff. Preserve the file and repair the checkpoint")
    return data


def _save(data):
    p = Path(R.ROOT, STATE)
    p.parent.mkdir(parents=True, exist_ok=True)
    temp = p.with_suffix(".tmp")
    if temp.is_symlink():
        raise ValueError("unsafe checkpoint path")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, p)


def _revision():
    """Bind the checkpoint to project data and declared reproduction files, including binary assets."""
    digest = hashlib.sha256()
    root = Path(R.ROOT).resolve()
    files = set()
    for name in ("tasks", "questions", "iterations", "decisions", "claims", "sources", "manuscript",
                 "proofs", "analysis", "tests", "data", "build.py", "references.bib", "HYPOTHESIS.md",
                 "research.toml", "CHANGELOG.md", "reproduction.json", "pyproject.toml", "uv.lock"):
        path = root / name
        if path.is_symlink():
            raise ValueError(f"unsafe project input: {name}")
        if path.is_dir():
            for folder, dirs, names in os.walk(path, onerror=_raise_walk_error):
                dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache", ".ruff_cache", ".git", ".venv")]
                if any((Path(folder) / d).is_symlink() for d in dirs):
                    raise ValueError(f"unsafe input directory in {name}")
                files.update(Path(folder) / f for f in names if not f.endswith((".pyc", ".pyo")))
        elif path.is_file():
            files.add(path)

    local_limits = root / ".researchgraph" / "resources.json"
    if local_limits.exists():
        files.add(local_limits)
    spec = root / "reproduction.json"
    if spec in files:
        manifest = json.loads(spec.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(manifest.get("commands"), list):
            raise ValueError("invalid reproduction manifest")
        for command in manifest["commands"]:
            for key in ("inputs", "outputs"):
                paths = command.get(key, []) if isinstance(command, dict) else None
                if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
                    raise ValueError("invalid reproduction " + key)
                files.update(root / p for p in paths)

    for item in sorted(files):
        if not item.is_relative_to(root) or item.resolve() != item:
            raise ValueError(f"unsafe reproduction path: {item}")
        digest.update(item.relative_to(root).as_posix().encode() + bytes(1))
        if not item.exists():
            digest.update(b"missing")
            continue
        if not item.is_file():
            raise ValueError(f"expected a data file: {item}")
        content = hashlib.sha256()
        with item.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                content.update(chunk)
        digest.update(b"file" + content.digest())
    return digest.hexdigest()


def _raise_walk_error(error):
    raise error


def _item(ident):
    rec = _records().get(ident)
    if not rec or rec["kind"] not in ("task", "question"):
        raise ValueError("expected an existing task or question ID")
    return rec


def _session(data, ident):
    if ident not in data["sessions"]:
        data["sessions"][ident] = {"id": ident, "revision": _revision(), "status": "ready",
                                   "decisions": [], "failed_directions": [], "next_step": "prepare packet"}
    return data["sessions"][ident]


def _queue():
    records = _records()
    path = Path(R.ROOT) / "HYPOTHESIS.md"
    order = programme_order(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return sorted(classify(records), key=lambda item: priority(item, order))


def _next():
    queue = _queue()
    state = _state()["sessions"]
    for phase in ("active", "actionable", "blocked"):
        for item in queue:
            if item.state != phase:
                continue
            ident = item.ident
            previous = state.get(ident, {})
            if phase == "active":
                action = "iterate " + item.iterations[0]
            elif previous:
                action = "handoff " + ident
            else:
                action = "packet " + ident
            return {"id": ident, "title": item.rec["fields"]["title"], "kind": item.rec["kind"],
                    "state": phase, "reason": list(item.reasons), "requires_human": "author" in item.reasons,
                    "session": previous.get("status"), "next_command": "python research.py " + action}
    return {"id": None, "reason": "no open work", "next_command": "python research.py work"}


def _packet(args):
    if len(args) not in (1, 3) or (len(args) == 3 and args[1] != "--max-bytes"):
        raise ValueError("use packet ID [--max-bytes N]")
    ident = args[0]
    limit = int(args[2]) if len(args) == 3 else 8000
    rec = _item(ident)
    item = next((i for i in _queue() if i.ident == ident), None)
    if not item:
        raise ValueError("use context for completed work")
    actionable = item.state == "actionable" and rec["kind"] == "task"
    body = R.read_text(R.path(rec["path"]))
    result = {"id": ident, "title": rec["fields"]["title"], "kind": rec["kind"],
              "state": item.state, "constraints": list(item.reasons) + [
                  "Report evidence and limits. Leave scope, commits and publication to the author."],
              "requires_human": "author" in item.reasons,
              "recommended_model": "small" if actionable else "coordinator",
              "success_criteria": R.section(rec["body"], "Done when") or
                                  "Cite checked passages, changes and unresolved limits for independent review.",
              "next_command": "python research.py " + (("execute " if actionable else "context ") + ident),
              "context": body, "truncated": False}
    # Reserve room for the CLI envelope. Never truncate a multibyte character.
    def size():
        return len(json.dumps(result, ensure_ascii=False).encode()) + 85
    if size() > limit:
        result.update(context="", truncated=True, continuation="python research.py get " + ident)
        if size() > limit:
            raise ValueError("limit too small for packet metadata")
        low, high = 0, len(body)
        while low < high:
            mid = (low + high + 1) // 2
            result["context"] = body[:mid]
            if size() <= limit:
                low = mid
            else:
                high = mid - 1
        result["context"] = body[:low]
    return result


def _check(rebuild=False):
    args = [sys.executable, "build.py"] + ([] if rebuild else ["--check"])
    p = subprocess.run(args, cwd=R.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=120, encoding="utf-8", errors="replace")
    if p.returncode:
        raise ValueError("project check failed: " + p.stdout[-1000:])


def _work(cmd, ident, args):
    data = _state()
    rec = _item(ident)
    s = _session(data, ident)
    if cmd == "handoff":
        return {**s, "stale": s["revision"] != _revision(), "title": rec["fields"]["title"]}
    if cmd == "execute":
        item = next((i for i in _queue() if i.ident == ident), None)
        if not item or item.state != "actionable" or rec["kind"] != "task":
            raise ValueError("execute requires an actionable task")
        if s["status"] != "ready":
            raise ValueError("session already exists, inspect handoff")
        s.update(status="in_progress", next_step="record work and request review")
    elif cmd == "record":
        if len(args) < 2 or len(args) % 2:
            raise ValueError("use record ID --status VALUE [--decision TEXT] [--failed TEXT] [--next TEXT]")
        options = dict(zip(args[::2], args[1::2]))
        if (len(options) * 2 != len(args) or set(options) - {"--status", "--decision", "--failed", "--next"}
                or any(not v.strip() for v in options.values())
                or options.get("--status") not in ("in_progress", "review", "blocked")):
            raise ValueError("invalid record options or status")
        for flag, key in (("--decision", "decisions"), ("--failed", "failed_directions")):
            if flag in options:
                s[key].append(options[flag])
        s.update(status=options["--status"], next_step=options.get("--next", "review handoff"), verified=False)
    elif cmd == "verify":
        if s["status"] != "review" or not (s["decisions"] or s["failed_directions"]):
            raise ValueError("record a reviewable outcome first")
        before = _revision()
        _check()
        if before != _revision():
            raise ValueError("project changed during verification")
        s.update(verified=True, next_step="independent review before finish")
    elif cmd == "finish":
        if not s.get("verified") or s["revision"] != _revision() or s["status"] != "review":
            raise ValueError("verify the current review before finishing")
        _check()
        if s["revision"] != _revision():
            raise ValueError("project changed during finish")
        s.update(status="complete", next_step="review and resolve the canonical record with the author")
    s["revision"] = _revision()
    _save(data)
    return s


PREDICTION = "Prediction, written before the result"


def _git(*args):
    p = subprocess.run(["git", *args], cwd=R.ROOT, capture_output=True, timeout=30,
                       encoding="utf-8", errors="replace")
    if p.returncode:
        raise ValueError("the prediction must be committed in this branch before results")
    return p.stdout.strip()


def _prediction(rec, sha):
    if not re.fullmatch("[0-9a-fA-F]{7,40}", sha):
        raise ValueError("provide a committed prediction SHA")
    full = _git("rev-parse", "--verify", sha + "^{commit}")
    _git("merge-base", "--is-ancestor", full, "HEAD")
    path = rec["path"].replace(chr(92), "/")
    fields, body = R.parse(_git("show", full + ":" + path))
    if (fields.get("id") != rec["id"] or fields.get("question") != rec["fields"]["question"]
            or fields.get("status") != "running" or R.section(body, "Result")):
        raise ValueError("expected the running iteration before its first result")
    for section in (PREDICTION, "Method"):
        value = R.section(body, section)
        if not value or value != R.section(rec["body"], section):
            raise ValueError("missing or changed committed " + section)
    return full


def _iterate(args):
    phases = ["prediction", "compute", "validate", "review", "close"]
    if not args or args == ["status"]:
        active = [r["id"] for r in _records().values() if r["kind"] == "iteration"
                  and r["fields"].get("status") in ("running", "planned")]
        if len(active) != 1:
            return {"active": active, "phases": ["status", *phases], "automatic_commit": False,
                    "requires_human": True, "next_command": "python research.py work"}
        args = active
    ident, *options = args
    rec = _records().get(ident)
    if not rec or rec["kind"] != "iteration" or rec["fields"].get("example") == "yes":
        raise ValueError("use iterate I-NNNN for a real project iteration")
    data = _state()
    state = data.setdefault("iterations", {}).setdefault(ident, {"id": ident, "phase": "prediction"})
    if options:
        phase, *params = options
        if phase != state["phase"] and not (phase == "validate" and state["phase"] in ("review", "close")):
            raise ValueError("expected phase " + state["phase"])
        if R.branch() != "version/" + rec["fields"].get("version", ""):
            raise ValueError("work on the matching version branch")
        if phase == "prediction":
            if len(params) != 1 or R.section(rec["body"], "Result"):
                raise ValueError("register a committed prediction SHA before computing a result")
            state["prediction_commit"] = _prediction(rec, params[0])
        else:
            _prediction(rec, state["prediction_commit"])
            if phase == "review":
                if len(params) != 2 or not all(p.strip() for p in params):
                    raise ValueError("provide reviewer name and review summary")
                if state["revision"] != _revision():
                    raise ValueError("project changed, repeat validate")
                state.update(reviewer=params[0], review=params[1])
            elif params:
                raise ValueError("unexpected iteration arguments")
            elif phase == "compute":
                if not R.section(rec["body"], "Result"):
                    raise ValueError("record the observed Result before marking computation complete")
            elif phase == "validate":
                if not R.section(rec["body"], "Result"):
                    raise ValueError("missing Result")
                _check(rebuild=True)
                _check()
                state.update(reviewer=None, review=None, revision=_revision())
            elif phase == "close":
                if state["revision"] != _revision():
                    raise ValueError("project changed, repeat validate and review")
                if rec["fields"]["status"] != "closed":
                    raise ValueError("record the decision and close the iteration, then repeat validate and review")
                _check()
                if state["revision"] != _revision():
                    raise ValueError("project changed during close")
            else:
                raise ValueError("iteration already handed to the author")
        state["phase"] = (phases + ["author"])[phases.index(phase) + 1]
        _save(data)
    step = state["phase"]
    action = {"prediction": "prediction SHA", "review": 'review "REVIEWER" "SUMMARY"'}.get(step, step)
    return {**state, "automatic_commit": False, "requires_human": step == "author",
            "next_command": ("python research.py readiness" if step == "author" else
                             f"python research.py iterate {ident} {action}")}


def run(argv):
    if argv and (argv[0] in ("execute", "record", "verify", "finish") or
                 (argv[0] == "iterate" and len(argv) > 2)):
        with R.writer_lock():
            return _run(argv)
    return _run(argv)


def _run(argv):
    if not argv:
        raise ValueError("missing command")
    cmd, *args = argv
    if cmd == "next" and not args:
        return _next()
    if cmd == "packet":
        return _packet(args)
    if cmd == "iterate":
        return _iterate(args)
    if cmd == "handoff" and not args:
        import delegation
        data = _state()
        rev = _revision()
        return {"next": _next(), "resources": delegation.summary(),
                "sessions": [{k: s[k] for k in ("id", "status", "next_step")} |
                             {"stale": s["revision"] != rev} for s in data["sessions"].values()
                             if s["status"] != "complete"],
                "iterations": {i: s["phase"] for i, s in data.get("iterations", {}).items()}}
    if cmd in ("handoff", "execute", "record", "verify", "finish") and args and (len(args) == 1 or cmd == "record"):
        return _work(cmd, args[0], args[1:])
    raise ValueError("use discover COMMAND for usage")
