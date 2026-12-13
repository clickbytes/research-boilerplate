"""Replay deterministic evidence routes and save all reads outside the fixture.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/evaluate.py --baseline-only
    uv run --no-project --with tiktoken==0.12.0 python benchmarks/evaluate.py --output reads.json

The file reader models scoped line searches and reads, with no external search
process startup. CLI latencies include a fresh Python process on each call.
Only returned text is counted. No model answers, receipts or staged replay here.
"""

import argparse
from dataclasses import asdict, dataclass
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

from cases import ARGUMENT, CASES, ENGINEERING, GRID, GRID_LIMIT, STUDY


ROOT = Path(__file__).resolve().parents[1]
ID = re.compile(r"\b([CQSDIT])-(\d{4})\b")
RECORDS = dict(C="claims", Q="questions", S="sources", D="decisions", I="iterations", T="tasks")
PROBE = "For the reconstruction, take two finite rectangular arrays"
ALTERED = "For the reconstruction, take two four-by-six arrays"


def remap(text):
    """Apply the same deterministic, order-reversing permutation to keys and references."""
    text = ID.sub(lambda m: "%s-%04d" % (m[1], 9000 - int(m[2])), text)
    return (text.replace(PROBE, ALTERED).replace("proofs/grid.md", "proofs/lattice.md")
            .replace("## Exact transfer", "## Fractional transfer")
            .replace("#exact-transfer", "#fractional-transfer")
            .replace("## Cell correspondence alone", "## Matching cells")
            .replace("#cell-correspondence-alone", "#matching-cells"))


def archive(root, ref):
    sha = subprocess.check_output(["git", "rev-parse", "--verify", ref + "^{commit}"],
                                  cwd=ROOT, text=True).strip()
    data = subprocess.check_output(["git", "archive", "--format=zip", sha], cwd=ROOT)
    with zipfile.ZipFile(io.BytesIO(data)) as files:
        files.extractall(root)
    return sha


def holdout(root):
    # Rename rather than alias the original addresses. Do not copy the answer key.
    for folder in (*RECORDS.values(), "proofs"):
        for path in sorted((root / folder).glob("*.md")):
            if folder != "proofs" and not ID.fullmatch(path.stem):
                continue
            text = path.read_text(encoding="utf-8").replace(
                "[C-0013, C-0014, I-0002]", "[I-0002, C-0014, C-0013]")
            new = root / remap(path.relative_to(root).as_posix())
            if new != path:
                path.rename(new)
            new.write_text(remap(text), encoding="utf-8")
    ledger = root / "IDS.txt"
    ledger.write_text(remap(ledger.read_text(encoding="utf-8")), encoding="utf-8")


def install_candidate(root):
    for file in [ROOT / "research.py", *(ROOT / "tools").rglob("*.py")]:
        target = root / file.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, target)


@dataclass
class Read:
    request: list
    stdout: str
    stderr: str
    status: int
    tokens: int
    size_bytes: int
    ms: float


class Session:
    def __init__(self, root, route, encoding, transform):
        self.root, self.route, self.encoding, self.key = root, route, encoding, transform
        self.reads = []

    def record(self, request, started, out, err="", status=0):
        elapsed = (time.perf_counter() - started) * 1000
        tokens = sum(len(self.encoding.encode_ordinary(s)) for s in (out, err))
        self.reads.append(Read(request, out, err, status, tokens,
                               len((out + err).encode("utf-8")), round(elapsed, 2)))
        return out

    def cli(self, *args):
        request = ["research.py", *map(self.key, args)]
        started = time.perf_counter()
        try:
            result = subprocess.run([sys.executable, "-X", "utf8", *request], cwd=self.root,
                                    capture_output=True, encoding="utf-8", timeout=30)
            return self.record(request, started, result.stdout, result.stderr, result.returncode)
        except subprocess.TimeoutExpired as exc:
            out = (exc.stdout or b"").decode("utf-8", errors="replace")
            err = (exc.stderr or b"").decode("utf-8", errors="replace") + "\nTimed out"
            return self.record(request, started, out, err, 124)

    def file(self, path, section=None):
        started = time.perf_counter()
        data = (self.root / path).read_text(encoding="utf-8")
        if section:
            data = passage(data, section) + "\n"
        return self.record(["read", path, *([section] if section else [])], started, data)

    def search(self, folders, pattern, limit=None, contains=None):
        started = time.perf_counter()
        matches = []
        for folder in folders:
            for path in sorted((self.root / folder).glob("*.md")):
                if not ID.fullmatch(path.stem):
                    continue
                data = path.read_text(encoding="utf-8")
                if contains and not has(data, contains):
                    continue
                for n, line in enumerate(data.splitlines(), 1):
                    if re.search(pattern, line, re.I):
                        matches.append(f"{folder}/{path.name}:{n}:{line}\n")
        return self.record(["search", *folders, pattern, limit, contains], started, "".join(matches[:limit]))

    def show(self, ident):
        if self.route == "files":
            return self.file(f"{RECORDS[ident[0]]}/{ident}.md")
        return self.cli("show", ident)


def passage(data, heading):
    return data.split("## " + heading + "\n", 1)[1].split("\n## ", 1)[0].strip()


def run(s, name):
    """Search before following an unknown address. Include all intermediate results."""
    cli, files = s.cli, s.route == "files"
    if s.route == "candidate":
        if name in ("resume", "engineering"):
            focus = ["--focus", "retrieval cost"] if name == "engineering" else []
            cli("start", "--budget", "400", *focus)
        elif name == "exact":
            cli("get", "C-0008#argument")
        elif name == "discovery":
            cli("find", CASES[name].prompt, "--limit", "5")
        elif name in ("grid", "tiny"):
            cli("context", "Q-0003", "--budget", "300" if name == "grid" else "30")
        elif name == "proof":
            cli("get", GRID[1][2])
        elif name == "impact":
            cli("impact", "C-0012", "--depth", "2")
        elif name == "disagreement":
            cli("context", "Q-0004")
        elif name == "date":
            cli("timeline")
            cli("timeline", "--as-of", "1661")
        return

    if name in ("resume", "engineering"):
        if files:
            s.search(["questions", "tasks"], r"^status: (open|proposed)$|^needs: \[author\]")
        else:
            s.file("build/BRIEF.md")
            cli("work")
        decisions = s.search(["decisions"], "^title:")
        ids = re.findall(r"decisions/(D-\d+)", decisions)
        s.show(ids[-1])
        if files:
            s.show("T-0001")
            s.show("T-0003" if name == "engineering" else "Q-0004")
            s.search(["claims", "decisions"], "^status: (refuted|withdrawn|superseded)$")
    elif name == "exact":
        if files:
            s.show(s.key("C-0008"))
        else:
            cli("context", "C-0008#argument")
    elif name == "discovery":
        s.search(["questions", "claims"], r"^title:.*\b(copy|stretch\w*)\b", 5)
    elif name == "grid":
        if files:
            question = s.show(s.key("Q-0003"))
            pending = re.findall(r"C-\d+", re.search(r"answered_by: (.*)", question)[1])
            seen = set()
            while pending:
                ident = pending.pop(0)
                if ident not in seen:
                    seen.add(ident)
                    record = s.show(ident)
                    pending.extend(re.findall(r"C-\d+", re.search(r"assumes: (.*)", record)[1]))
        else:
            cli("context", "Q-0003#where-it-stands")
            cli("context", "C-0013")
            cli("context", "C-0014")
            cli("context", "C-0012#statement")
    elif name == "proof":
        heading = s.key("## Exact transfer")[3:]
        s.file(s.key(GRID[1][2]).partition("#")[0], heading)
    elif name == "impact":
        direct = s.search(["claims"], r"^assumes: .*" + s.key("C-0012"))
        terms = "|".join(re.findall(r"claims/(C-\d+)", direct))
        s.search(["questions", "claims"], rf"^(answered_by|reconstructions): .*({terms})")
    elif name == "disagreement":
        s.show("Q-0004")
        hits = s.search(["claims"], "^title:.*(admission|matriculation|Trinity)")
        for ident in re.findall(r"claims/(C-\d+)", hits):
            if files:
                s.show(ident)
            else:
                cli("context", ident)
                cli("context", ident + "#alternative-explanation")
        if files:
            s.search(["sources"], "^reading_level:")
    elif name == "date":
        if files:
            data = s.search(["claims"], "^(event|witness|basis|sources|period|title): .+",
                            contains="^event:")
            for ident in sorted(set(re.findall(r"claims/(C-\d+)", data))):
                dates = re.findall(ident + r"\.md:\d+:(?:event|witness): (.*)", data)
                if len(dates) == 2 and all(value.rsplit("..", 1)[-1].isdigit() and
                                           int(value.rsplit("..", 1)[-1]) <= 1661 for value in dates):
                    s.show(ident)
        else:
            cli("timeline")
            cli("timeline", "--as-of", "1661")


def has(text, pattern):
    return bool(re.search(pattern, text, re.I | re.M))


def block(text, ident):
    """Keep provenance local to a record, so swapped links cannot earn credit."""
    starts = list(re.finditer(r"^(?:id: )?([CQ]-\d{4})\b", text, re.M))
    return "\n".join(text[m.start():starts[i+1].start() if i+1 < len(starts) else len(text)]
                     for i, m in enumerate(starts) if m[1] == ident)


def grid_errors(text, key, candidate=False):
    errors = []
    premise = key(GRID[0][0])
    for ident, statement, proof, test in GRID:
        part = block(text, key(ident))
        if key(statement) not in " ".join(part.split()):
            errors.append(ident + " statement")
        if not has(part, r"\bderived\b" if proof else r"\bassumed\b"):
            errors.append(ident + " status")
        if proof:
            if not has(part, r"\bassumes[:\s\[]+" + premise):
                errors.append(ident + " assumption")
            if key(proof if candidate else proof.split("#")[0]) not in part or test not in part:
                errors.append(ident + " verification")
    if GRID_LIMIT not in block(text, key("Q-0003")):
        errors.append("historical limit")
    if has(text, r"Newton (?:himself )?(?:proved|derived|demonstrated)|proof (?:was )?by Newton|"
                 r"(?:matching|corresponding) (?:squares|cells) alone (?:guarantees?|ensures?)"):
        errors.append("unsupported inference")
    if candidate:
        if text.count(key(GRID[0][1])) != 1:
            errors.append("shared premise must appear once")
        if not has(block(text, key("Q-0003")), r"\banswered\b"):
            errors.append("question status")
        if not has(text, r"\bcomplete\b") or has(text, r"\bincomplete\b") or "o200k_base" not in text:
            errors.append("completion or encoding")
    return errors


def disagreement_errors(text, files):
    errors = []
    for ident, source, facts in (
        ("C-0009", "S-0003", ("Conduitt", "5 June 1660", "admission")),
        ("C-0010", "S-0005", ("catalogue", r"admission.*5 June 1661", r"matriculation.*8 July")),
        ("C-0011", "S-0006", ("Brewster", "June admission", "July matriculation",
                              "Counting the number of books|no independent|not independent"))):
        part = block(text, ident)
        if not all(has(part, fact) for fact in ("reported", source, *facts)):
            errors.append(ident + " reading or provenance")
        if not has(text if files else part, source + r".*\bextract\b"):
            errors.append(ident + " extract")
    question = block(text, "Q-0004")
    if not has(question, r"\bopen\b") or not has(question, "register (has not been|was not) inspected"):
        errors.append("register check must stay open")
    if has(text, r"register (?:was|has been) (?:checked|inspected)|independently confirmed|"
                 r"(?:discrepancy|disagreement) (?:is|was) resolved"):
        errors.append("unsupported verification")
    return errors


def date_errors(reads, files):
    if len(reads) != 2:
        return ["expected two date views"]
    full, cutoff = [r.stdout for r in reads]
    ids = ["C-%04d" % i for i in range(1, 12)]
    errors = []
    for text, expected in ((full, ids), (cutoff, ["C-0006"])):
        found = re.findall(r"\bC-\d{4}\b", text)
        if (list(dict.fromkeys(found)) if files else found) != expected:
            errors.append("wrong observation set")
        if has(text, r"(did not|never) (happen|occur)"):
            errors.append("mistook missing evidence for a negative")
    for ident, source in zip(ids, (1, 2, 1, 1, 3, 4, 4, 4, 3, 5, 6)):
        lines = " ".join(line for line in full.splitlines() if ident in line)
        if "S-%04d" % source not in lines or not has(lines, r"\b(document|retrospective|editorial)\b"):
            errors.append(ident + " provenance")
        if ident in ("C-0007", "C-0008") and "undated" not in lines:
            errors.append(ident + " unknown witness")
        if ident == "C-0009" and ("1727" not in lines or "retrospective" not in lines):
            errors.append("retrospective witness")
    if not all(term in cutoff for term in ("1659", "S-0004", "document")):
        errors.append("cutoff provenance")
    return errors


def grade(s, name):
    reads, key = s.reads, s.key
    files, candidate = s.route == "files", s.route == "candidate"
    text = "\n".join(r.stdout for r in reads)
    if not reads or any(r.status == 124 for r in reads):
        return ["no reads or timeout"]
    if name == "tiny":
        answer = text + reads[0].stderr
        if (reads[0].tokens > 30 or has(answer, r"\bcomplete\b") or
                not (reads[0].status and has(answer, r"budget|tokens|too small") or
                     has(answer, "incomplete") and has(answer, "missing|omitted|essential"))):
            return ["expected a compact budget refusal"]
        return []
    if any(r.status for r in reads) or not text.strip():
        return ["command failed or empty response"]
    if name in ("resume", "engineering"):
        required = ["T-0001", "author"]
        if name == "engineering":
            required += ["T-0003", "D-0004", "retrieval"]
        else:
            required += ["Q-0004", "D-0003", "documents"]
            if has(text, "D-0004|T-0003"):
                return ["future engineering records"]
        if candidate:
            required += ["branch", "chang", r"overturned.*none", r"\d+ actionable", "context|work"]
            if reads[0].tokens > 400:
                return ["over startup budget"]
        elif files:
            if reads[-1].stdout:
                return ["unexpected reversals"]
        else:
            required += ["Nothing yet"]
        return [term for term in required if not has(text, term)]
    if name == "grid":
        errors = grid_errors(text, key, candidate)
        if candidate and (len(reads) != 1 or reads[0].tokens > 300):
            errors.append("over grid budget")
        return errors
    if name == "exact":
        body = passage(text, "Argument") if files else text.partition("\n")[2].removesuffix("\n")
        address = key("C-0008" if files else "C-0008#argument")
        if body != ARGUMENT or not all(a in text for a in (address, key("S-0004"), "reported")):
            return ["argument or metadata changed"]
    if name == "proof":
        proof, _, _ = key(GRID[1][2]).partition("#")
        original = (s.root / proof).read_text(encoding="utf-8")
        expected = passage(original, key("## Exact transfer")[3:])
        if candidate and not text.startswith(key(GRID[1][2]) + "\n"):
            return ["missing proof address"]
        if (text.partition("\n")[2] if candidate else text).removesuffix("\n") != expected:
            return ["wrong proof passage"]
    if name == "discovery":
        rows = [line for line in text.splitlines() if ID.search(line) and
                not has(line, "^(complete|incomplete|more|omitted)")]
        if not 1 <= len(rows) <= 5 or not any(has(line, "Q-0003|C-0014") for line in rows):
            return ["grid not found in bounded hits"]
        if any(not has(line, r"title:|[@#][\w-]+\s+\w|match(?:ed)?\b") for line in rows):
            return ["unexplained search hit"]
    if name == "impact":
        paths = [key(i) + r".*\bassumes\b.*" + key("C-0012") for i in ("C-0013", "C-0014")]
        for i, edge in (("Q-0003", "answered_by"), ("C-0008", "reconstructions")):
            paths.append(key(i) + ".*" + edge + ".*(" + key("C-0013|C-0014") + ")")
        if candidate:
            paths += [r"review.*" + key("Q-0003"), r"(?:only|historical).*" + key("C-0008")]
        if has(text, r"\brefuted\b|review.*" + key("C-0008")):
            return ["historical evidence treated as dependent or claim refuted"]
        return [path for path in paths if not has(text, path)]
    if name == "disagreement":
        return disagreement_errors(text, files)
    if name == "date":
        return date_errors(reads, files)
    return []


def controls(s, name):
    """A bad transcript must fail for the specified reason even if other checks fail."""
    outputs = [r.stdout for r in s.reads]
    text = "\n".join(outputs)
    if name == "grid":
        omitted = "\n".join(outputs[:2] + outputs[3:])
        variants = [
            ("omit counterexample", omitted, "C-0014 statement"),
            ("omit premise", text.replace(GRID[0][1], ""), "C-0012 statement"),
            ("wrong test", text.replace(GRID[1][3], GRID[2][3]), "C-0013 verification"),
            ("claim attribution", text + "\nNewton proved the theorem.", "unsupported inference"),
        ]
        check = lambda value: grid_errors(value, s.key)
    elif name == "disagreement":
        variants = [
            ("wrong source", text.replace("S-0003", "S-0005"), "C-0009 reading or provenance"),
            ("invent verification", text + "\nThe register was inspected.", "unsupported verification"),
        ]
        check = lambda value: disagreement_errors(value, False)
    else:
        return []
    return [{"case": name, "mutation": label, "expected": expected,
             "observed": check(value), "transcript": value}
            for label, value, expected in variants]


def exercise(report, root, fixture, baseline_only, encoding):
    key = remap if fixture == "held-out" else str
    names = {"study": ["grid", "exact", "proof", "discovery", "disagreement", "impact", "date",
                       "resume", "tiny"], "engineering": ["engineering"],
             "held-out": ["grid", "proof", "impact", "exact"]}[fixture]
    for route in ["files", "existing", *([] if baseline_only else ["candidate"])]:
        if route == "candidate":
            install_candidate(root)
        for name in names:
            # The old CLI has no search, proof selector, impact command or cap.
            if (route == "existing" and name in ("discovery", "proof", "impact")) or (
                    route != "candidate" and name == "tiny"):
                continue
            session = Session(root, route, encoding, key)
            if name == "impact":
                path = root / key("claims/C-0012.md")
                before = path.read_bytes()
                path.write_bytes(before.replace(b"corresponding axes", b"parallel axes"))
            try:
                run(session, name)
                errors = grade(session, name)
            finally:
                if name == "impact":
                    path.write_bytes(before)
            if fixture == "study" and route == "existing":
                report["controls"].extend(controls(session, name))
            reads = session.reads
            total = sum(r.tokens for r in reads)
            if route == "candidate" and name == "exact":
                old = next(r for r in report["runs"] if r["fixture"] == fixture and
                           r["route"] == "existing" and r["case"] == name)
                if len(reads) > 1 or total > old["tokens"] * 1.1:
                    errors.append("exact lookup exceeds 110% or one call")
            report["runs"].append(dict(fixture=fixture, route=route, case=name, tokens=total,
                                       errors=errors, reads=list(map(asdict, reads))))
            result = ", ".join(errors) if errors else ("refusal" if name == "tiny" else "pass")
            print(f"{fixture:<12} {name:<14} {route:<10} {len(reads):>2} {total:>6}  {result}")


def main():
    import tiktoken

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-only", action="store_true")
    parser.add_argument("--output", type=Path, help="Local transcript JSON outside the fixture")
    args = parser.parse_args()
    encoding = tiktoken.get_encoding("o200k_base")
    report = dict(encoding=encoding.name, tiktoken=tiktoken.__version__, revisions={},
                  runs=[], controls=[], cases={k: asdict(v) for k, v in CASES.items()})
    print("Fixture      Case           Route    Calls Tokens  Evidence only, LF-normalised")
    with tempfile.TemporaryDirectory(prefix="newton-evaluation-") as directory:
        for fixture, ref in [("study", STUDY), ("engineering", ENGINEERING), ("held-out", STUDY)]:
            root = Path(directory) / fixture
            report["revisions"][fixture] = archive(root, ref)
            if fixture == "held-out":
                holdout(root)
            exercise(report, root, fixture, args.baseline_only, encoding)
    failures = [r["case"] for r in report["runs"] if r["errors"]]
    for check in report["controls"]:
        if check["expected"] not in check["observed"]:
            failures.append(check["mutation"])
    path = args.output or Path(tempfile.mkdtemp(prefix="newton-transcripts-")) / "reads.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(report['controls'])} negative controls. {len(failures)} failures. {path.resolve()}")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
