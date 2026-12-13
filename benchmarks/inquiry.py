"""Paired local reader trials. The host chooses reads. An independent reviewer grades answers.

    uv run --no-project --with tiktoken==0.12.0 python benchmarks/inquiry.py --dry-run --route baseline

For live trials replace --dry-run with --server PATH --model PATH --output PATH.jsonl.
Use --route all to rotate all routes in one run. Individual routes permit a frozen
baseline before implementation. Each request starts a new conversation without retries.
"""

import argparse
from contextlib import nullcontext
from pathlib import Path
import sys
import tempfile

import tiktoken

from evaluate import ROOT, Session, archive, install_candidate
from live import compact, local_model


SNAPSHOT = "8aaa41308f5cb6878607934543713dada994e21c"
SEEDS = (110, 111, 112)
ROUTES = ("files", "baseline", "candidate")
SYSTEM = ("Use only the supplied evidence. Give a concise answer with concrete record IDs for "
          "each conclusion. State uncertainties. End with a reason to stop or the specific "
          "missing evidence that prevents a decision.")
PROMPTS = {
    "grid": "Challenge Q-0003. Does matching squares guarantee an undistorted copy? State the "
            "model and any extra condition. Check the argument at shared edges. Test the weaker "
            "claim with a construction and quantify the outcome. Cite the proof sections by "
            "file and fragment. What does this establish about Newton?",
    "disagreement": "Review Q-0004. Which Trinity dates belong to which events? Pair each account "
                    "with its claim ID, source ID and reading level. Assess independence and say "
                    "what would resolve the disagreement.",
    "reverse": "Suppose C-0012 changes. Which records need review within three links? Cite the "
               "parent and relation at each step. Explain which apparent mentions warrant a "
               "stronger classification. Distinguish other links. What happens to recorded statuses?",
}
FILES = {
    "grid": ("questions/Q-0003.md", "claims/C-0012.md", "claims/C-0013.md", "claims/C-0014.md"),
    "disagreement": ("questions/Q-0004.md", "claims/C-0009.md", "claims/C-0010.md", "claims/C-0011.md",
                     "sources/S-0003.md", "sources/S-0005.md", "sources/S-0006.md"),
    "reverse": ("claims/C-0012.md", "claims/C-0013.md", "claims/C-0014.md",
                "questions/Q-0003.md", "iterations/I-0002.md", "claims/C-0008.md"),
}


def evidence(root, route, case, enc):
    session = Session(root, route, enc, str)
    if route == "files":
        for path in FILES[case]:
            session.file(path)
        if case == "grid":
            session.file("proofs/grid.md", "Exact transfer")
            session.file("proofs/grid.md", "Cell correspondence alone")
    elif case == "reverse":
        session.cli("impact", "C-0012", "--depth", "3")
    elif route == "candidate":
        session.cli("review", "Q-0003" if case == "grid" else "Q-0004")
    elif case == "grid":
        session.cli("context", "Q-0003")
        session.cli("get", "proofs/grid.md#exact-transfer", "proofs/grid.md#cell-correspondence-alone")
    else:
        session.cli("context", "Q-0004")
        session.cli("get", "S-0003#limits", "S-0005#limits", "S-0006#limits")
    return session.reads


def trial(api, case, route, seed, reads, max_tokens):
    item = dict(snapshot=SNAPSHOT, case=case, route=route, seed=seed, calls=len(reads),
                reads=[dict(request=r.request, tokens=r.tokens, status=r.status) for r in reads],
                max_tokens=max_tokens, evidence_o200k=sum(r.tokens for r in reads))
    if any(r.status or r.stderr or not r.stdout.strip() for r in reads):
        return dict(item, error="evidence retrieval failed")
    if api is None:
        return dict(item, dry_run=True)
    packet = "\n".join(compact(r.request) + "\n" + r.stdout for r in reads)
    messages = [dict(role="system", content=SYSTEM),
                dict(role="user", content=PROMPTS[case] + "\n\nEvidence\n" + packet)]
    try:
        reply = api("/v1/chat/completions", dict(model="local", messages=messages, seed=seed,
                    temperature=0.15, max_tokens=max_tokens, cache_prompt=False,
                    chat_template_kwargs={"enable_thinking": False}))
        usage, choice = reply["usage"], reply["choices"][0]
        item.update(prompt=usage["prompt_tokens"], output=usage["completion_tokens"],
                    cached=(usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0),
                    tokens=usage["total_tokens"], answer=choice["message"]["content"],
                    finish=choice["finish_reason"])
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        item["error"] = type(exc).__name__
    return item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("server", "model", "output"):
        parser.add_argument("--" + key, type=Path)
    parser.add_argument("--route", choices=(*ROUTES, "all"), default="all")
    parser.add_argument("--case", choices=PROMPTS)
    parser.add_argument("--seed", type=int, choices=SEEDS)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-tokens", type=int, default=800)
    args = parser.parse_args()
    if not args.dry_run and not (args.server and args.model and args.output):
        parser.error("live trials require --server, --model and --output")
    if args.output and args.output.resolve().is_relative_to(ROOT):
        parser.error("store answers outside the repository")
    routes = ROUTES if args.route == "all" else (args.route,)
    enc = tiktoken.get_encoding("o200k_base")
    failed = False
    with tempfile.TemporaryDirectory(prefix="inquiry-") as directory:
        roots = {route: Path(directory) / route for route in routes}
        for route, root in roots.items():
            archive(root, SNAPSHOT)
            if route == "candidate":
                install_candidate(root)
        output = args.output.open("x", encoding="utf-8") if args.output else nullcontext(sys.stdout)
        model = nullcontext(None) if args.dry_run else local_model(args.server, args.model)
        with output as log, model as api:
            cases = list(PROMPTS)
            seeds = (args.seed,) if args.seed is not None else (SEEDS[:1] if args.dry_run else SEEDS)
            for seed in seeds:
                i = SEEDS.index(seed)
                for case in cases[i:] + cases[:i]:
                    if args.case is not None and case != args.case:
                        continue
                    for route in routes[i:] + routes[:i]:
                        reads = evidence(roots[route], route, case, enc)
                        row = trial(api, case, route, seed, reads, args.max_tokens)
                        print(compact(row), file=log, flush=True)
                        failed |= "error" in row
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
