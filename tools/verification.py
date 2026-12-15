"""Read-only research integrity audit and explicitly configured reproduction.

Reports are JSON serializable. Reproduction executes only commands listed in
the project's reproduction.json with ``trusted: true``; audit never executes
project code.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

try:
    from . import records
except ImportError:  # direct script invocation
    import records

try:
    from . import settings
except ImportError:  # settings.py uses the script-mode records import
    tools_dir = str(Path(__file__).resolve().parent)
    sys.path.insert(0, tools_dir)
    try:
        import settings
    finally:
        sys.path.remove(tools_dir)


ROOT = Path(records.ROOT).resolve()
REPRO_FILE = "reproduction.json"
REPORT_DIR = Path("dist") / "verification"


def _safe(root, rel, *, must_exist=False):
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError("unsafe project path: %s" % rel)
    resolved = (root / p).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError("path escapes project: %s" % rel)
    if must_exist and not resolved.is_file():
        raise ValueError("file does not exist: %s" % rel)
    return resolved


def _sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _records(root):
    found = {}
    issues = []
    for kind, spec in records.KINDS.items():
        folder = root / spec["folder"]
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            if path.name == "README.md":
                continue
            fields, body = records.parse(path.read_text(encoding="utf-8"))
            if fields is None:
                issues.append({"code": "record_unparseable", "path": path.relative_to(root).as_posix()})
                continue
            rid = fields.get("id", path.stem)
            found[rid] = {"id": rid, "kind": kind, "path": path.relative_to(root).as_posix(), "fields": fields, "body": body}
    return found, issues


def _test_reference(ref):
    """Split evidence path::test selector while preserving a safe relative path."""
    filepart, sep, selector = ref.partition("::")
    if not sep:
        filepart, _, selector = ref.partition("#")
    return filepart.strip().replace("\\", "/"), selector.strip()


def audit(root=ROOT, *, history=True):
    """Audit records and generated manuscript without running project code."""
    root = Path(root).resolve()
    records_by_id, issues = _records(root)
    warnings = []
    check_citations = True
    try:
        check_citations = settings.load(root)["verification"]["check_citations"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        # A malformed configuration must not silently disable the audit.
        issues.append({"code": "verification_settings_invalid", "detail": str(exc)})
    graph = {}
    for rid, rec in records_by_id.items():
        fields = rec["fields"]
        if rec["kind"] == "claim":
            deps = records.aslist(rec, "assumes")
            graph[rid] = [d for d in deps if d in records_by_id and records_by_id[d]["kind"] == "claim"]
            for dep in deps:
                premise = records_by_id.get(dep)
                if premise is None:
                    issues.append({"code": "missing_premise", "record": rid, "premise": dep})
                elif premise["fields"].get("status") in ("refuted", "withdrawn"):
                    issues.append({"code": "unsupported_premise", "record": rid, "premise": dep, "status": premise["fields"].get("status")})
                elif premise["fields"].get("status") in ("assumed", "open"):
                    warnings.append({"code": "unconfirmed_premise", "record": rid, "premise": dep, "status": premise["fields"].get("status")})
            falsifier = records.section(rec["body"], "What would end it")
            if not falsifier:
                issues.append({"code": "missing_falsifier", "record": rid})
            for ref in records.aslist(rec, "evidence"):
                filepart, selector = _test_reference(str(ref))
                if not filepart:
                    issues.append({"code": "invalid_evidence_reference", "record": rid, "reference": ref})
                    continue
                try:
                    p = _safe(root, filepart)
                    if not p.is_file():
                        issues.append({"code": "missing_evidence", "record": rid, "reference": ref})
                    elif selector and not _selector_exists(p, selector):
                        issues.append({"code": "missing_evidence_selector", "record": rid, "reference": ref})
                except ValueError:
                    issues.append({"code": "unsafe_evidence_reference", "record": rid, "reference": ref})
            if check_citations:
                for src in records.aslist(rec, "sources"):
                    source = records_by_id.get(src)
                    if source is None or source["kind"] != "source":
                        issues.append({"code": "missing_citation_source", "record": rid, "source": src})
                    elif fields.get("statement_check") == "not compared":
                        warnings.append({"code": "citation_not_compared", "record": rid, "source": src})
        elif rec["kind"] == "iteration":
            pred = records.section(rec["body"], "Prediction, written before the result")
            result = records.section(rec["body"], "Result")
            if not pred:
                issues.append({"code": "missing_prediction", "record": rid})
            if result:
                for finding in _prediction_history(root, rec, history):
                    (warnings if finding["code"].endswith("_unavailable") else issues).append(finding)
                for finding in _stale_result(root, rec, history):
                    (warnings if finding["code"].endswith("_unverifiable") else issues).append(finding)

    # Detect cycles with a three-color depth-first traversal.
    color, stack = {}, []
    def visit(node):
        if color.get(node) == 1:
            cycle = stack[stack.index(node):] + [node]
            issues.append({"code": "premise_cycle", "cycle": cycle})
            return
        if color.get(node) == 2:
            return
        color[node] = 1
        stack.append(node)
        for nxt in graph.get(node, []):
            visit(nxt)
        stack.pop()
        color[node] = 2
    for node in graph:
        visit(node)

    if check_citations:
        cited_sources = {src for rec in records_by_id.values() if rec["kind"] == "claim"
                         for src in records.aslist(rec, "sources")}
        for sid, source in records_by_id.items():
            if source["kind"] == "source" and sid not in cited_sources:
                warnings.append({"code": "orphan_source", "record": sid})

    issues.extend(_manuscript_check(root, records_by_id))
    if check_citations:
        issues.extend(_citation_check(root))
    issues.extend(_manuscript_freshness(root, records_by_id))
    return {"schema": "research-verification/audit-1", "root": str(root), "ok": not issues,
            "issue_count": len(issues), "issues": issues,
            "warning_count": len(warnings), "warnings": warnings}


def _selector_exists(path, selector):
    """Resolve an evidence selector against a real test method without executing it."""
    return _selector_target(path, selector) is not None


def _selector_target(path, selector):
    import ast
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeError):
        return None
    wanted = selector.rsplit(".", 1)[-1]
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == wanted:
            return wanted
        if isinstance(node, ast.ClassDef):
            if any(isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name == wanted
                   for child in node.body):
                return node.name + "." + wanted
    return None


def _manuscript_freshness(root, records_by_id):
    """Compare generated claim rows with current records instead of mtimes."""
    paper = root / "build" / "paper.md"
    if not paper.is_file():
        return [{"code": "manuscript_freshness_unavailable", "path": "build/paper.md"}]
    text = paper.read_text(encoding="utf-8")
    expected = []
    for rid, rec in sorted(records_by_id.items()):
        if rec["kind"] != "claim":
            continue
        fields = rec["fields"]
        title = records.one_line(re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", fields.get("title", ""))).replace("|", "\\|")
        expected.append("| [%s](../%s) | %s | %s | %s | %s | %s |" % (
            rid, rec["path"], title, fields.get("type", ""), fields.get("status", ""),
            fields.get("novelty", ""), fields.get("statement_check", "")))
    actual_rows = re.findall(r"^\| \[(C-\d{4})\]\(\.\./claims/[^)]+\) \|.*$", text, re.M)
    expected_ids = {rid for rid, rec in records_by_id.items() if rec["kind"] == "claim"}
    actual_ids = set(actual_rows)
    missing = [row for row in expected if row not in text]
    extra = sorted(actual_ids - expected_ids)
    if missing or extra:
        return [{"code": "stale_manuscript", "path": "build/paper.md", "missing_rows": missing,
                 "orphan_claim_rows": extra}]
    return []


def _prediction_history(root, rec, enabled):
    if not enabled:
        return []
    try:
        prior = subprocess.run(["git", "log", "--follow", "--reverse", "--format=%H", "--", rec["path"]], cwd=root,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
        if prior.returncode:
            return [{"code": "prediction_history_unavailable", "record": rec["id"], "detail": prior.stderr.strip()}]
        commits = [x for x in prior.stdout.splitlines() if x]
        if not commits:
            return []
        result_prediction = None
        result_commit = None
        later_change = None
        # Fork setup can remove the sample before the first real iteration reuses its path.
        inherited_sample = rec.get("fields", {}).get("example") != "yes"
        for commit in commits:
            old = subprocess.run(["git", "show", "%s:%s" % (commit, rec["path"])], cwd=root,
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
            if old.returncode:
                continue
            fields, body = records.parse(old.stdout)
            if inherited_sample and fields.get("example") == "yes":
                continue
            inherited_sample = False
            prediction = records.section(body, "Prediction, written before the result")
            if result_commit is None and records.section(body, "Result"):
                result_prediction, result_commit = prediction, commit
            elif result_commit is not None and prediction != result_prediction:
                later_change = commit
                break
        if result_commit:
            current = records.section(rec["body"], "Prediction, written before the result")
            if later_change or current != result_prediction:
                return [{"code": "prediction_edited_after_result", "record": rec["id"],
                         "result_commit": result_commit, "edit_commit": later_change or "working-tree"}]
    except (OSError, subprocess.TimeoutExpired):
        return [{"code": "prediction_history_unavailable", "record": rec["id"]}]
    return []


def _stale_result(root, rec, enabled):
    """Flag files named in a recorded method that changed after its result date."""
    if not enabled:
        return []
    closed = rec["fields"].get("closed", "")
    method = records.section(rec["body"], "Method") or ""
    # Only explicit inline-code paths are considered; ordinary prose is ambiguous.
    paths = []
    code_chunks = re.findall(r"`([^`]+)`", method)
    candidates = [token.strip(" ,;(){}").replace("\\", "/")
                  for chunk in code_chunks for token in chunk.split()]
    for candidate in candidates:
        if re.fullmatch(r"[\w./-]+\.(?:py|csv|tsv|json|txt|md)", candidate) and not candidate.startswith("-"):
            try:
                _safe(root, candidate, must_exist=True)
            except ValueError:
                continue
            paths.append(candidate)
    if not paths:
        return []
    if not closed:
        return [{"code": "stale_result_unverifiable", "record": rec["id"], "detail": "iteration has no closed date"}]
    try:
        result = subprocess.run(["git", "log", "--format=%ct", "--since=%s 23:59:59" % closed, "--"] + paths,
                                cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
        if result.returncode:
            return [{"code": "stale_result_unverifiable", "record": rec["id"]}]
        if result.stdout.strip():
            return [{"code": "stale_result", "record": rec["id"], "inputs": paths,
                     "latest_change_epoch": result.stdout.splitlines()[0]}]
    except (OSError, subprocess.TimeoutExpired):
        return [{"code": "stale_result_unverifiable", "record": rec["id"]}]
    return []


def _citation_check(root):
    issues = []
    bib = root / "references.bib"
    keys = set()
    if bib.is_file():
        keys = set(re.findall(r"^@\w+\{\s*([^,\s]+)\s*,", bib.read_text(encoding="utf-8", errors="replace"), re.M))
    for folder in ("manuscript", "HYPOTHESIS.md"):
        target = root / folder
        paths = [target] if target.is_file() else list(target.glob("*.md")) if target.is_dir() else []
        for path in paths:
            text = path.read_text(encoding="utf-8", errors="replace")
            for key in re.findall(r"\[@([^\]]+)\]", text):
                if key not in keys:
                    issues.append({"code": "missing_bibliography_key", "path": path.relative_to(root).as_posix(), "key": key})
    return issues


def _manuscript_check(root, by_id):
    issues = []
    paper = root / "build" / "paper.md"
    if not paper.is_file():
        return [{"code": "missing_manuscript", "path": "build/paper.md"}]
    text = paper.read_text(encoding="utf-8")
    for rid, rec in by_id.items():
        if rec["kind"] != "claim":
            continue
        # The generated claims table must show the live title and status.
        fields = rec["fields"]
        if rid not in text or str(fields.get("title", "")) not in text or str(fields.get("status", "")) not in text:
            issues.append({"code": "manuscript_mismatch", "record": rid, "detail": "claim title or status absent from generated paper"})
    return issues


def _copy_project(root, temp):
    ignored = {".git", ".venv", "venv", "__pycache__", ".researchgraph", "dist"}
    def ignore(directory, names):
        return [n for n in names if n in ignored or n.endswith(".pyc")]
    shutil.copytree(root, temp, dirs_exist_ok=True, ignore=ignore)


def reproduce(root=ROOT, *, timeout=300):
    """Run explicit trusted commands in an isolated temporary project copy."""
    root = Path(root).resolve()
    spec_path = root / REPRO_FILE
    if not spec_path.is_file():
        return _default_reproduce(root, timeout=timeout)
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": "research-verification/reproduce-1", "ok": False, "error": "invalid reproduction.json: %s" % exc}
    if spec.get("schema") != "research-reproduction/1" or not isinstance(spec.get("commands"), list):
        return {"schema": "research-verification/reproduce-1", "ok": False, "error": "expected schema research-reproduction/1 and commands array"}
    results = []
    with tempfile.TemporaryDirectory(prefix="research-reproduce-") as temp_name:
        temp = Path(temp_name) / "project"
        _copy_project(root, temp)
        for item in spec["commands"]:
            results.append(_run_command(temp, item, timeout, root))
    ok = bool(results) and all(x.get("ok") for x in results)
    return {"schema": "research-verification/reproduce-1", "ok": ok, "commands": results}


def _limited_run(root, argv, **kwargs):
    if __package__:
        from . import resources
    else:
        import resources
    return resources.reproduce(root, argv, **kwargs)


def _run_command(root, item, timeout, project=None):
    name = item.get("name", "unnamed")
    if item.get("trusted") is not True:
        return {"name": name, "ok": False, "error": "command is not explicitly trusted"}
    argv = item.get("command")
    if not isinstance(argv, list) or not argv or not all(isinstance(x, str) for x in argv):
        return {"name": name, "ok": False, "error": "command must be a non-empty argv array"}
    cwd_rel = item.get("cwd", ".")
    try:
        cwd = root if cwd_rel == "." else _safe(root, cwd_rel)
        inputs = _checksums(root, item.get("inputs", []))
        expected = item.get("input_sha256", {})
        mismatches = [p for p, digest in inputs.items() if p in expected and digest != expected[p]]
        if mismatches:
            return {"name": name, "ok": False, "error": "input checksum mismatch", "inputs": inputs, "mismatches": mismatches}
        env = os.environ.copy()
        declared = item.get("env", {})
        if not isinstance(declared, dict):
            raise ValueError("invalid environment")
        for key, value in declared.items():
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) or not isinstance(value, str):
                raise ValueError("invalid environment entry")
            env[key.upper() if os.name == "nt" else key] = value
        seed = item.get("seed")
        if seed is not None:
            env["PYTHONHASHSEED"] = str(seed)
        outputs_declared = item.get("outputs", [])
        _checksums(root, outputs_declared, allow_missing=True)  # validate all paths and list type
        overlap = set(item.get("inputs", [])) & set(outputs_declared)
        if overlap:
            raise ValueError("a path cannot be both an input and output: " + ", ".join(sorted(overlap)))
        # Remove pre-existing output files in the disposable copy. This proves
        # the command created each declared output rather than leaving a stale
        # checked-in file in place.
        baseline_outputs = _checksums(root, outputs_declared, allow_missing=True)
        for rel in outputs_declared:
            target = _safe(root, rel)
            if target.is_file():
                target.unlink()
        proc = _limited_run(project or root, argv, cwd=cwd, env=env, declared_env=declared,
                            capture_output=True, text=True, timeout=timeout)
        if len(proc.stdout) > 4000 or len(proc.stderr) > 4000:
            proc.resources["output_truncated"] = True
        outputs = _checksums(root, outputs_declared, allow_missing=True)
        output_expected = dict(baseline_outputs)
        output_expected.update(item.get("output_sha256", {}))
        output_mismatch = [p for p, digest in outputs.items() if p in output_expected and digest != output_expected[p]]
        missing_outputs = [p for p in item.get("outputs", []) if p not in outputs]
        return {"name": name, "ok": proc.returncode == 0 and not output_mismatch and not missing_outputs,
                "command": argv, "returncode": proc.returncode, "seed": seed,
                "environment": proc.resources["effective_threads"], "resources": proc.resources,
                "inputs": inputs, "outputs": outputs, "output_mismatches": output_mismatch,
                "missing_outputs": missing_outputs, "stdout": proc.stdout[-4000:], "stderr": proc.stderr[-4000:]}
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return {"name": name, "ok": False, "error": str(exc)}


def _checksums(root, paths, *, allow_missing=False):
    if not isinstance(paths, list):
        raise ValueError("input/output paths must be arrays")
    out = {}
    for rel in paths:
        p = _safe(root, rel)
        if not p.is_file():
            if allow_missing:
                continue
            raise ValueError("missing input: %s" % rel)
        out[Path(rel).as_posix()] = _sha(p)
    return out


def _default_reproduce(root, *, timeout):
    """Run only evidence tests explicitly listed by records, with safe paths."""
    by_id, _ = _records(root)
    refs = []
    out = []
    for rec in by_id.values():
        if rec["kind"] == "claim":
            for ev in records.aslist(rec, "evidence"):
                path, selector = _test_reference(str(ev))
                if path.startswith("tests/") and path.endswith(".py") and selector:
                    try:
                        _safe(root, path, must_exist=True)
                    except ValueError:
                        out.append({"claim": rec["id"], "path": path, "test": selector,
                                    "ok": False, "error": "unsafe or missing evidence test path"})
                        continue
                    refs.append((rec["id"], path, selector))
    with tempfile.TemporaryDirectory(prefix="research-evidence-") as tmp_name:
        tmp = Path(tmp_name) / "project"
        _copy_project(root, tmp)
        for rid, path, selector in sorted(set(refs)):
            module = path[:-3].replace("/", ".")
            target = _selector_target(tmp / path, selector)
            if target is None:
                out.append({"claim": rid, "path": path, "test": selector,
                            "ok": False, "error": "evidence selector does not name a test"})
                continue
            proc = _limited_run(root, [sys.executable, "-m", "unittest", module + "." + target], cwd=tmp,
                                  capture_output=True, text=True, timeout=timeout)
            transcript = proc.stdout + "\n" + proc.stderr
            if len(proc.stdout) > 2000 or len(proc.stderr) > 2000:
                proc.resources["output_truncated"] = True
            count = re.search(r"Ran (\d+) tests?", transcript)
            ran = int(count.group(1)) if count else 0
            out.append({"claim": rid, "path": path, "test": selector, "returncode": proc.returncode,
                        "resources": proc.resources,
                        "tests_run": ran, "ok": proc.returncode == 0 and ran == 1,
                        "stdout": proc.stdout[-2000:], "stderr": proc.stderr[-2000:]})
    return {"schema": "research-verification/reproduce-1", "ok": bool(out) and all(x["ok"] for x in out), "tests": out}


def _emit(report, as_json=False):
    if as_json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        if report.get("schema", "").endswith("audit-1"):
            print("Audit: %s (%d issues)" % ("PASS" if report["ok"] else "FAIL", report["issue_count"]))
            for item in report["issues"]:
                print("- %s: %s" % (item["code"], json.dumps(item, sort_keys=True)))
            for item in report.get("warnings", []):
                print("- warning %s: %s" % (item["code"], json.dumps(item, sort_keys=True)))
        else:
            print("Reproduction: %s" % ("PASS" if report.get("ok") else "FAIL"))
            for item in report.get("commands", report.get("tests", [])):
                resources = item.get("resources")
                detail = ""
                if resources:
                    detail = " (%s, %s)" % (resources["source"], resources["outcome"])
                print("- %s: %s%s" % (item.get("name", item.get("claim", "test")),
                                      "PASS" if item.get("ok") else "FAIL", detail))
            if report.get("error"):
                print(report["error"])


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("audit", "reproduce"))
    parser.add_argument("--json", action="store_true", help="print the complete JSON report")
    parser.add_argument("--no-history", action="store_true", help="skip Git prediction-history check")
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args(argv)
    report = audit(history=not args.no_history) if args.mode == "audit" else reproduce(timeout=args.timeout)
    _emit(report, args.json)
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
