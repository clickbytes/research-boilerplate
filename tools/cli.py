#!/usr/bin/env python3
"""Questions about the records, and the two ways to change them. Standard library only.

    python research.py discover [COMMAND]        list operations or open one command guide
    python research.py --json COMMAND [ARGS]     single-response agent protocol
    python research.py next                      select the next task or author decision
    python research.py doctor                    check this checkout and optional converters
    python research.py stat                      the state in counts
    python research.py show C-0001               one record, whole
    python research.py context C-0001            one record and what it rests on, short enough to paste
    python research.py context C-0001#argument   a single section with status and source IDs
    python research.py start [--focus TEXT]      resume with priorities and blockers
    python research.py find TEXT [--limit N]     ranked matching addresses
    python research.py outline ID [--fields]     available section keys and optional field names
    python research.py get ADDRESS ...           exact IDs, #sections, @fields or proof sections
    python research.py trace ID [--depth N]      follow evidence links without the prose
    python research.py review ID [--limit N]     read proofs and challenges, or --reverse for full impact
    python research.py impact ID [--depth N]     trace review paths
    python research.py changes [--since HEAD]    changed passages and affected records
    python research.py timeline [--as-of YEAR]   date filter, also --from YEAR and --to YEAR
    python research.py status | sync | validate  inspect, refresh or validate the local index
    python research.py mcp                       read-only MCP over stdio
    python research.py work [--state blocked]    actionable, active and blocked records, optional --limit and --offset
    python research.py new claim "TITLE"         a new record from its template, with the next identifier
    python research.py set T-0001 status done    change one field; undone if the validator refuses it
    python research.py check C-0001              run the tests a claim names as its evidence
    python research.py export [all|FORMAT]       compile the validated paper to dist/exports
    python research.py bibliography COMMAND      import, compare and export bibliographic metadata
    python research.py panel review ID ...       prepare a local independent review
    python research.py audit [--json]            inspect evidence and prediction history
    python research.py reproduce [--json]        rerun trusted analysis in a disposable copy
    python research.py editions                  prepare audience summaries and presentation
    python research.py translation ACTION LANG   start, check, refresh, approve or export a translation
    python research.py publish --dry-run         assemble the site, archive and release locally
    python research.py serve [--port N]          preview the static site on localhost
    python research.py zenodo                    preview deposit metadata without uploading
    python research.py graph [--format FORMAT]   export dependencies and shared premises
    python research.py contradictions | gaps     find candidates for manual review
    python research.py diff REV REV              compare records and dependencies
    python research.py impact ID --recursive     follow all recorded reverse paths

Queries support --json, --receipt, --since-receipt, --max-bytes or optional --budget.
Use context ID --legacy for the earlier summary. See docs/CLI.md.
"""

import datetime
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import records as R  # noqa: E402
import check  # noqa: E402
import generate  # noqa: E402
import query  # noqa: E402


def _get(ident):
    rec = R.load_all().get(ident)
    if rec is None:
        sys.exit("no record %s" % ident)
    return rec


def cmd_stat(args):
    k = generate._by_kind()
    for kind, records in k.items():
        for rec in records:
            for error in R.scalar_errors(kind, rec["fields"]):
                sys.exit(f"{rec['path']}: {error}")
    print(generate.version_line().replace("**", ""))
    for label, value in generate.status_rows(k):
        print("%-30s %s" % (label, value))
    return 0


def cmd_show(args):
    print(R.read_text(R.path(_get(args[0])["path"])))
    return 0


def cmd_context(args):
    ident, sep, key = args[0].partition("#")
    rec = _get(ident)
    f = rec["fields"]
    if sep:
        names = [name for name in re.findall(r"^## (.+)$", rec["body"], re.M)
                 if re.sub("[^a-z0-9]+", "-", name.lower()).strip("-") == key]
        if len(names) != 1:
            sys.exit("unknown or ambiguous section " + args[0])
        print("%s | %s | %s" % (args[0], f.get("status", f.get("reading_level", "")),
                                ", ".join(R.aslist(rec, "sources"))))
        print(R.section(rec["body"], names[0]) or "(empty)")
        return 0
    every = R.load_all()
    print("%s · %s · %s" % (rec["id"], rec["kind"], f.get("title", "")))
    print("status: %s" % f.get("status", ""))
    lead = R.KINDS[rec["kind"]]["sections"][0]
    print("%s: %s" % (lead.lower(), R.one_line(R.section(rec["body"], lead))))
    if rec["kind"] == "claim":
        for i in R.aslist(rec, "assumes"):
            t = every.get(i)
            print("assumes %s (%s): %s" % (i, t["fields"].get("status") if t else "?",
                                          t["fields"].get("title") if t else "missing"))
        for i in R.aslist(rec, "sources"):
            t = every.get(i)
            print("source %s: %s, read as: %s" % (i, t["fields"].get("bibkey") if t else "?",
                                                 t["fields"].get("reading_level") if t else "?"))
        print("against its source: %s" % f.get("statement_check", ""))
        for e in R.aslist(rec, "evidence"):
            print("evidence: %s" % e)
        if f.get("proof"):
            print("proof: %s" % f["proof"])
        print("what would end it: %s" % R.one_line(R.section(rec["body"], "What would end it")))
        if R.aslist(rec, "evidence"):
            print("reproduce: python research.py check %s" % rec["id"])
    if rec["kind"] == "question":
        print("needs: %s" % ", ".join(R.aslist(rec, "needs")))
        print("what would close it: %s" % R.one_line(R.section(rec["body"], "What would close it")))
        for key in ("blocked_by", "blocks", "answered_by"):
            if R.aslist(rec, key):
                print("%s: %s" % (key.replace("_", " "), ", ".join(R.aslist(rec, key))))
    if rec["kind"] == "iteration":
        print("question: %s" % f.get("question", ""))
        print("prediction: %s" % R.one_line(R.section(rec["body"], "Prediction, written before the result")))
    return 0


@R.writer_lock()
def cmd_new(args):
    if len(args) < 2 or args[0] not in R.KINDS:
        sys.exit('usage: python research.py new %s "TITLE" [--field value ...]' % "|".join(R.KINDS))
    kind, title, extra = args[0], args[1].replace('"', "'"), args[2:]
    if len(extra) % 2:
        sys.exit("each field needs a value")
    if not title.strip() or "\n" in title or "\r" in title:
        sys.exit("the title must be a non-empty single line")
    ident = R.next_id(kind)
    if not R.ID_RE.fullmatch(ident):
        sys.exit("no four-digit identifiers remain for " + kind)
    text = R.read_text(R.path("templates", kind + ".md"))
    values = {"id": ident, "title": title, "version": R.version(), "minor": R.minor_of(R.version()),
              "date": datetime.date.today().isoformat()}
    for key, value in values.items():
        text = text.replace("{{%s}}" % key, value)
    rel = "%s/%s.md" % (R.KINDS[kind]["folder"], ident)
    for i in range(0, len(extra), 2):
        if not re.fullmatch(r"--[a-z_]+", extra[i]) or extra[i + 1].startswith("--"):
            sys.exit("expected --field value")
        text = _with_field(text, extra[i].lstrip("-"), extra[i + 1], kind)
    fields, _ = R.parse(text)
    for error in R.scalar_errors(kind, fields):
        sys.exit(error)
    if not fields.get("title", "").strip():
        sys.exit("the title must be a non-empty single line")
    for key, allowed in R.KINDS[kind]["enums"].items():
        if key in fields and fields[key] not in allowed:
            sys.exit(f"invalid {key}, expected one of {', '.join(allowed)}")
    ledger = R.read_text(R.path(R.LEDGER)) if os.path.isfile(R.path(R.LEDGER)) else ""
    R.write_batch({rel: text, R.LEDGER: ledger.rstrip("\n") + "\n" + ident + "\n"}, create=rel)
    print("made %s" % rel)
    print("Fill its sections, then run `python build.py`. Until then `python build.py --check` refuses it.")
    return 0


def _with_field(text, key, value, kind):
    """Prepare the entire edit before writing a file or allocating a ledger entry."""
    if key in ("id", "kind"):
        sys.exit("the %s of a record is never changed" % key)
    if not re.fullmatch(r"[a-z_]+", key):
        sys.exit("a field name uses lowercase letters and underscores")
    if "\n" in value or "\r" in value:
        sys.exit("a field value must fit on one line")
    end = text.find("\n---\n", 3)
    if end < 0:
        sys.exit("missing frontmatter")
    head, rest = text[:end], text[end:]
    if key in R.KINDS[kind]["lists"]:
        items = [x.strip() for x in value.strip("[]").split(",") if x.strip()]
        value = "[%s]" % ", ".join(items)
    elif key == "title":
        value = '"%s"' % value.replace('"', "'")
    line = "%s: %s" % (key, value)
    if re.search(r"^%s:.*$" % re.escape(key), head, re.M):
        head = re.sub(r"^%s:.*$" % re.escape(key), lambda m: line, head, count=1, flags=re.M)
    else:
        head = head + "\n" + line
    return head + rest


@R.writer_lock()
def cmd_set(args):
    if len(args) != 3:
        sys.exit("usage: python research.py set ID FIELD VALUE")
    rec = _get(args[0])
    path = Path(R.path(rec["path"]))
    if path.resolve() != Path(R.ROOT).resolve() / rec["path"]:
        sys.exit("unsafe record path " + rec["path"])
    before = path.read_bytes()
    updated = _with_field(R.read_text(path), args[1], args[2], rec["kind"])
    accepted = False
    try:
        R.write_text(path, updated)
        state = check.run(generated=False)
        if not state.errors:
            regenerated = generate.write()
            accepted = True
    finally:
        if not accepted:
            path.write_bytes(before)
    if state.errors:
        for line in state.errors:
            print(line)
        print("\nrefused and undone: %s is as it was" % rec["path"])
        return 1
    for name in regenerated:
        print("wrote %s" % name)
    print("%s: %s is now %s" % (rec["id"], args[1], args[2]))
    return 0


def cmd_check(args):
    rec = _get(args[0])
    evidence = R.aslist(rec, "evidence") if rec["kind"] == "claim" else []
    if not evidence:
        sys.exit("%s names no evidence to run" % rec["id"])
    code = 0
    for item in evidence:
        rel, _, name = item.partition("::")
        if os.path.basename(rel).startswith("test_"):
            cmd = [sys.executable, "-m", "unittest", "-v", rel[:-3].replace("/", ".")] + (["-k", name] if name else [])
        else:
            cmd = [sys.executable, rel]
        print("$ " + " ".join(cmd[1:]))
        code = subprocess.run(cmd, cwd=R.ROOT).returncode or code
    return code


COMMANDS = {"stat": cmd_stat, "show": cmd_show,
            "new": cmd_new, "set": cmd_set, "check": cmd_check}


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "resources" or argv[:2] == ["--json", "resources"]:
        import resources
        return resources.main(argv[1:] if argv[0] == "resources" else ["--json", *argv[2:]])
    import assistant_cli
    if (argv[0] in assistant_cli.RUNNERS or argv[0] in ("discover", "init", "--json")
            or ("--json" in argv and (argv[0] not in assistant_cli.NATIVE or "--recursive" in argv))):
        return assistant_cli.main(argv)
    if argv == ["mcp"]:
        import protocol
        return protocol.serve()
    try:
        if argv[0] == "export":
            import editions
            return editions.main(argv[1:])
        if argv[0] == "bibliography":
            import bibliography
            return bibliography.main(argv[1:])
        if argv[0] == "panel":
            import panel
            return panel.main(argv[1:])
        if argv[0] in ("audit", "reproduce"):
            import verification
            return verification.main(argv)
        if argv[0] in ("editions", "translation"):
            import readers
            return readers.main(argv)
        if argv[0] in ("publish", "serve"):
            import package
            return package.main(argv)
        if argv[0] == "zenodo":
            import deposit
            return deposit.main(argv[1:])
        if argv[0] in ("graph", "contradictions", "gaps", "diff") or (
                argv[0] == "impact" and "--recursive" in argv):
            import explore
            return explore.main(argv)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if argv[0] == "context" and len(argv) == 3 and argv[2] == "--legacy":
        return cmd_context(argv[1:2])
    if argv[0] in query.READS:
        try:
            text = query.execute(argv[0], argv[1:])
        except (ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(text.encode("utf-8"))
        else:
            sys.stdout.write(text)
        return 0
    if argv[0] not in COMMANDS:
        print(__doc__)
        return 1
    if argv[0] in ("show", "check") and len(argv) < 2:
        sys.exit("usage: python research.py %s ID" % argv[0])
    try:
        return COMMANDS[argv[0]](argv[1:])
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
