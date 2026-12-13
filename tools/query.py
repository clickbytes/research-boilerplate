"""Shared CLI and MCP query interface. Limit the final serialized bytes, including LF."""
import argparse
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

import delta
from graph import Graph, is_proof_path, read_records
import records as R
import retrieve
import review
import session_state

SCHEMA = "researchgraph/1"
READS = ("get", "outline", "context", "find", "start", "work", "trace", "impact", "review", "timeline", "changes",
         "status", "sync", "validate")


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


@lru_cache(maxsize=1)
def tokenizer():
    """Never start a download from a query. Check the pinned vocabulary locally."""
    try:
        import tiktoken
        cache = os.getenv("TIKTOKEN_CACHE_DIR", os.getenv("DATA_GYM_CACHE_DIR",
                          os.path.join(tempfile.gettempdir(), "data-gym-cache")))
        url = b"https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken"
        data = (Path(cache) / hashlib.sha1(url).hexdigest()).read_bytes() if cache else b""
        if (tiktoken.__version__ != "0.12.0" or hashlib.sha256(data).hexdigest() !=
                "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"):
            raise ValueError
        return tiktoken.get_encoding("o200k_base")
    except (ImportError, OSError, AttributeError, ValueError) as exc:
        raise ValueError("--budget needs local tiktoken==0.12.0 and cached o200k_base. "
                         "See docs/CLI.md or use --max-bytes offline.") from exc


def positive(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return n


def year(value):
    if not value.isascii() or not value.isdecimal() or len(value) != 4 or int(value) == 0:
        raise argparse.ArgumentTypeError("expected YYYY")
    return int(value)


def nonnegative(value):
    n = int(value)
    if n < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return n


def parser(command):
    p = argparse.ArgumentParser(prog="researchgraph " + command, allow_abbrev=False)
    if command == "get":
        p.add_argument("addresses", nargs="+", help="ID, ID#section, ID@field or proof file#section")
        p.add_argument("--body", action="store_true", help="one section with no header, ready to quote")
    elif command == "outline":
        p.add_argument("addresses", nargs="+", help="record IDs or paths of cited proofs")
        p.add_argument("--fields", action="store_true", help="include field names on records")
    elif command == "find":
        p.add_argument("query")
        p.add_argument("--limit", type=positive, default=5)
        p.add_argument("--offset", type=nonnegative, default=0, help="skip already seen matches")
    elif command == "start":
        p.add_argument("--focus", default="")
    elif command == "work":
        p.add_argument("--state", choices=("actionable", "blocked", "active"))
        p.add_argument("--limit", type=positive, help="maximum number of work items")
        p.add_argument("--offset", type=nonnegative, default=0, help="skip already seen work items")
    elif command == "review":
        p.add_argument("ident")
        mode = p.add_mutually_exclusive_group()
        mode.add_argument("--reverse", action="store_true", help="full reverse review with additional parents")
        mode.add_argument("--details", action="store_true", help="include methods, extracts and history")
        p.add_argument("--limit", type=positive, help="maximum number of passages on this page")
        p.add_argument("--resume", help="resume this review with its returned cursor")
    elif command in ("context", "trace", "impact"):
        p.add_argument("ident")
        if command in ("trace", "impact"):
            p.add_argument("--depth", type=positive, default=2)
            if command == "impact":
                p.add_argument("--paths", action="store_true", default=argparse.SUPPRESS,
                               help="expand each path to the root (automatic for JSON and receipts)")
        else:
            p.add_argument("--details", action="store_true", help="include additional readings and falsifiers")
    elif command == "timeline":
        p.add_argument("--from", type=year, dest="first")
        p.add_argument("--to", type=year, dest="last")
        p.add_argument("--as-of", type=year, dest="cutoff")
    elif command == "changes":
        p.add_argument("--since", default="HEAD")
    bounds = p.add_mutually_exclusive_group()
    bounds.add_argument("--budget", type=positive, help="cap output in o200k_base tokens")
    bounds.add_argument("--max-bytes", type=positive, help="cap UTF-8 output without a tokenizer")
    p.add_argument("--json", action="store_true")
    if command == "review":
        return p
    receipt = p.add_mutually_exclusive_group()
    receipt.add_argument("--receipt", action="store_true", help="save a local receipt")
    receipt.add_argument("--since-receipt", metavar="TOKEN", help="reuse an earlier read")
    return p


def select(g, command, a):
    out = retrieve.Selection()
    if command in ("status", "sync", "validate"):
        errors = list(g.errors)
        if command == "validate" and not errors:
            import check
            errors.extend(check.run(generated=False, graph=g).errors)
        if errors:
            raise ValueError("\n".join(errors))
        out.add("index", f"{command} ok | in-memory {g.revision} | {len(g.records)} records, "
                f"{len(g.proofs)} proofs | refreshed from working tree")
    elif command == "changes":
        lines = delta.changes(g, a.since)
        out.required = {line: line for line in lines}
    elif command == "get" or (command == "context" and ("#" in a.ident or "@" in a.ident)):
        body = command == "get" and a.body
        for address in (a.addresses if command == "get" else [a.ident]):
            out.add(address, g.get(address, body=body))
    elif command == "outline":
        return retrieve.outline(g, a.addresses, fields=a.fields)
    elif g.errors:
        raise ValueError("invalid graph, run validate: " + g.errors[0])
    elif command == "find":
        return retrieve.find(g, a.query, a.limit, a.offset)
    elif command == "start":
        return session_state.start(g, a.focus)
    elif command == "work":
        return session_state.work(g, a.state, a.limit, a.offset)
    elif command == "context":
        return retrieve.context(g, a.ident)
    elif command == "trace":
        return retrieve.trace(g, a.ident, a.depth)
    elif command == "impact":
        # A receipt can return one changed row in isolation. Keep such rows
        # self-contained, and preserve the original JSON passage format.
        compact = not (getattr(a, "paths", False) or a.json or a.receipt or a.since_receipt is not None)
        frontier = set()
        lines = g.impact(a.ident, a.depth, compact=compact, frontier=frontier)
        out.required = {line.split(" | ")[1].split()[0]: line for line in lines}
        if frontier:
            out.omitted["unexpanded"] = len(frontier)
            out.more = f"--depth {a.depth + 1}"
    elif command == "timeline":
        return retrieve.events(g, a.first, a.last, a.cutoff)
    else:
        raise ValueError("unknown query")
    return out


def _text(command, args, unit, exact, passages, omitted, more, meta):
    lines = list(passages.values())
    if not lines and not meta:
        lines.append("No matches.")
    footer = []
    if not exact and command in ("context", "start"):
        footer.append("complete")
    if command in ("find", "work") and omitted:
        footer.append(f"more {sum(omitted.values())} {more}")
    elif set(omitted) == {"extra"}:
        footer.append(f"{omitted['extra']} optional sections available")
    elif omitted:
        footer.append("omitted " + ", ".join(f"{n} {reason}" for reason, n in omitted.items()))
    if more and command not in ("find", "work"):
        footer.append("more " + more)
    if args.budget and not getattr(args, "body", False):
        footer.append(unit)
    if footer:
        lines.append(" | ".join(footer))
    for key, value in meta.items():
        if key == "review":
            for cause, affected in value.items():
                lines.append("review " + cause + (" -> " + ", ".join(affected) if affected else ""))
        elif value:
            lines.append(key + " " + (value if isinstance(value, str) else ", ".join(value)))
    return "\n".join(lines)


def _pack(count, fits):
    """Use geometric probes so a small page never has to format a long tail."""
    if count <= 8:
        # Short replies may change footer size markedly as optional sections drop.
        return next((n for n in range(count, -1, -1) if fits(n)), None)
    low, high = -1, 1
    while high < count and fits(high):
        low, high = high, min(count, high * 2)
    # A complete page loses its continuation. Check it near the boundary.
    if count - high <= 8 and fits(count):
        return count
    while low + 1 < high:
        n = (low + high) // 2
        if fits(n):
            low = n
        else:
            high = n
    return low if low >= 0 else None


def render(g, command, args, selection):
    """Keep whole passages, measuring the final wire representation including LF."""
    limit = args.budget or args.max_bytes
    unit = "o200k_base" if args.budget else "bytes"
    encoder = tokenizer() if args.budget else None

    def fits(text):
        if not limit:
            return True
        size = len(encoder.encode_ordinary(text)) if encoder else len(text.encode("utf-8"))
        return size <= limit

    if command == "review":
        return review.page(g, args, fits, unit, dumps, _pack, SCHEMA)
    exact = command == "get" or (command == "context" and ("#" in args.ident or "@" in args.ident))
    optional = list(selection.optional.items())
    details = command != "context" or args.details
    count = len(optional) if details else 0
    tracked = command == "context" and not exact
    with_receipt = args.receipt or args.since_receipt is not None
    if with_receipt:
        branch = delta.checkout()
        scope = dumps([command, {k: v for k, v in vars(args).items() if k not in ("receipt", "since_receipt")}])

    def reply(keep, previous=None):
        passages = {**selection.required, **dict(optional[:keep])}
        omitted = dict(selection.omitted)
        more = selection.more
        if keep < len(optional):
            omitted["budget" if details else "extra"] = len(optional) - keep
            more = more or optional[keep][0]
        if command in ("find", "work") and omitted:
            more = f"--offset {args.offset + len(passages)}"
        passages = selection.grouped(passages)
        meta = {}
        receipt = None
        if with_receipt:
            receipt = delta.preview(g, scope, passages, previous, context=tracked,
                                    summary=dumps([omitted, more]), branch=branch)
            meta = {"receipt": receipt.token, "reused": receipt.reused, "invalidated": receipt.invalidated}
            if receipt.reordered and receipt.changed and receipt.reused:
                meta["order"] = list(passages)
            passages = receipt.changed
            if tracked:
                meta["review"] = receipt.review
        if args.json:
            result = dumps(dict(schema=SCHEMA, command=command, revision=g.revision, complete=True,
                                accounting=unit, passages=passages, omitted=omitted,
                                continuation=more or None, **meta))
        elif receipt and receipt.unchanged and (tracked or len(receipt.reused) > 1):
            result = f"unchanged | reused all {len(receipt.reused)}"
            if args.budget:
                result += " | " + unit
            result += "\nreceipt " + receipt.token
            # Two empty fields can cost less than the normal acknowledgement.
            if not fits(result + "\n"):
                result = result.removeprefix("unchanged | ")
        else:
            # The reader holds the previous ordered selection. In a context
            # each changed passage identifies its record or section. Never
            # abbreviate the address list when keys move, appear or disappear.
            if (receipt and not receipt.reordered and len(receipt.reused) > 1
                    and (tracked or not receipt.changed)):
                meta["reused"] = f"remaining {len(receipt.reused)}"
            result = _text(command, args, unit, exact, passages, omitted, more, meta)
        return result + "\n", receipt

    failure = (f"incomplete: budget {limit} {unit} cannot fit required evidence. "
               "Start a fresh read with a larger limit or get one section.")
    best = None

    def try_prefix(n):
        nonlocal best
        candidate = reply(n)
        if fits(candidate[0]):
            best = candidate
            return True
        return False

    keep = count
    if limit and (count or args.since_receipt is not None):
        # Pick the same prefix as a fresh read, never a larger one just because
        # the caller happens to have retained some of the passages.
        keep = _pack(count, try_prefix)
        if keep is None:
            raise ValueError(failure)
    if best is not None and args.since_receipt is None:
        result, receipt = best
    else:
        result, receipt = reply(keep, args.since_receipt)
        if not fits(result):
            # A long review or invalidation list cannot be truncated to fit.
            raise ValueError(failure)
    if receipt and receipt.token != args.since_receipt:
        receipt.save()
    return result

def _direct_ids(command, args):
    """Validate all exact requests before opening any files, even for JSON."""
    if command in ("get", "outline"):
        addresses = args.addresses
    elif command == "context" and ("#" in args.ident or "@" in args.ident):
        addresses = [args.ident]
    else:
        return []
    if command == "get" and args.body:
        if len(addresses) != 1 or args.receipt or args.since_receipt is not None or args.json:
            raise ValueError("--body takes one section, without JSON or receipts")
        if "#" not in addresses[0]:
            raise ValueError("--body requires an exact section address")
    ids = []
    for address in addresses:
        match = re.fullmatch(r"([^#@\s]+)(?:([#@])([\w-]+))?", address)
        if not match or (command == "outline" and match[2]):
            raise ValueError("invalid address " + address)
        name, selector, _ = match.groups()
        if R.ID_RE.fullmatch(name):
            ids.append(name)
        elif not is_proof_path(name) or (command != "outline" and selector != "#"):
            raise ValueError("invalid address " + address)
    return ids if len(ids) == len(addresses) else []


def execute(command, argv, graph=None):
    if command not in READS:
        raise ValueError("unknown query")
    args = parser(command).parse_args(argv)
    ids = _direct_ids(command, args)
    if graph is not None:
        g = graph
    elif ids and not (args.json or args.receipt or args.since_receipt is not None):
        g = read_records(ids, proofs=command == "outline")
    else:
        g = Graph()
    return render(g, command, args, None if command == "review" else select(g, command, args))
