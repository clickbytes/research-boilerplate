"""Live, local, paired reader trials over validated retrieval paths.

The host routes tools, the model writes the final answer. Read calls are batched
into one model input, even on the older routes. A second mode measures iterative
reads with the model requesting the next item and seeing prior messages again.
No shell commands, code or arbitrary paths from the model are executed.
"""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from cases import CASES, STUDY
from evaluate import archive, install_candidate


def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


@contextmanager
def local_model(binary, model):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    secret = secrets.token_hex(24)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def api(path, body=None):
        data = compact(body).encode() if body is not None else None
        headers = {"Authorization": "Bearer " + secret, "Content-Type": "application/json"}
        with opener.open(urllib.request.Request(url + path, data, headers), timeout=120) as f:
            return json.load(f)

    with tempfile.TemporaryFile() as logs:
        server = subprocess.Popen([str(binary.resolve()), "-m", str(model.resolve()), "-c", "8192",
                                   "-np", "1", "--host", "127.0.0.1", "--port", str(port),
                                   "--api-key", secret, "--no-webui", "--no-slots", "--reasoning", "off"],
                                  stdin=subprocess.DEVNULL, stdout=logs, stderr=logs, cwd=binary.resolve().parent)
        try:
            for _ in range(120):
                if server.poll() is not None:
                    logs.seek(0)
                    raise RuntimeError(logs.read().decode(errors="replace")[-1400:].replace(secret, "***"))
                try:
                    api("/health")
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                raise TimeoutError("local model did not start")
            yield api
        finally:
            server.terminate()
            server.wait(timeout=20)


def mcp_runs(runs):
    """Use the actual newline-delimited server and require identical evidence."""
    def message(i, method, **params):
        return compact(dict(jsonrpc="2.0", id=i, method=method, params=params))

    calls = [message(1, "initialize", protocolVersion="2025-06-18", capabilities={},
                     clientInfo={"name": "local-trial", "version": "1"}),
             compact(dict(jsonrpc="2.0", method="notifications/initialized")),
             message(2, "tools/list")]
    selected = []
    for run in runs:
        if run["fixture"] != "study" or run["route"] != "candidate" or run["case"] == "tiny":
            continue
        _, name, *params = run["reads"][0]["request"]
        if name not in ("get", "find", "context", "impact"):
            continue
        args = ({"addresses": params} if name == "get" else
                {"query": params[0]} if name == "find" else {"id": params[0]})
        if len(params) == 3:
            args[params[1][2:]] = int(params[2])
        calls.append(message(len(calls), "tools/call", name=name, arguments=args))
        selected.append((run, name, args))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        archive(root, STUDY)
        install_candidate(root)
        cli = subprocess.run([sys.executable, "-X", "utf8", "research.py", "mcp"], cwd=root,
                             input="\n".join(calls) + "\n", capture_output=True, check=True,
                             encoding="utf-8", timeout=60)
    results = [json.loads(line)["result"] for line in cli.stdout.splitlines()]
    if len(results) != len(selected) + 2:
        raise ValueError("unexpected number of MCP replies")
    for result, (run, name, args) in zip(results[2:], selected):
        if result["isError"] or result["content"][0]["text"] != run["reads"][0]["stdout"]:
            raise ValueError("MCP parity failed for " + name)
        read = dict(run["reads"][0], request={"name": name, "arguments": args})
        runs.append(dict(run, route="mcp", reads=[read]))
    return compact(results[1]["tools"])


# The prompts specify the response format and evidence standards, never answer keys.
INSTRUCTIONS = {
    "grid": "Cite the question and each claim ID, the shared assumptions, the two mathematical results, "
            "the exact ratio, verification file and test name for each result, and attribution limits.",
    "disagreement": "Give the three claim and source ID pairs with reading levels, both dates for admission, "
                    "the matriculation date, whether reports count as independent evidence and the open check.",
    "impact": "Cite all direct dependents, the affected question and the historical account. "
              "Distinguish review from mere links. Do not decide any new status.",
    "resume": "Cite the decision, one actionable open question and the author task. Mention reversals. "
              "This archive has no working branch.",
    "engineering": "Cite the governing decision and both the actionable task and the author task. "
                   "Mention reversals. This archive has no working branch.",
    "discovery": "Return one promising question or claim ID and why the title matched. No inference.",
    "exact": "Copy the exact requested prose verbatim and give the claim ID, status and source ID.",
    "date": "Cite the first and last IDs of the full view and list the qualifying IDs by the cutoff, "
            "with their dates and source IDs. Explain the exclusion rule.",
    "proof": "Return the exact proof section, including math, unchanged. No other section."
}
SPECS = {"files": "read(path,heading?), search(folders,pattern,limit?,contains?)",
         "existing": "read, search, research.py {work|context ID[#section]|show ID|timeline [--as-of YEAR]}",
         "candidate": "research.py {start [--focus TEXT]|find TEXT|get ADDRESS|context ID|impact ID|timeline [--as-of YEAR]}"}

# Identical response fields for every route. No required values are supplied.
FIELDS = {
    "grid": "question_id shared_premise_id model_requirements sufficient_claim_id sufficient_condition "
            "scale_factor proof_file test_name counterexample_claim_id distortion_ratio counterexample_proof_file "
            "counterexample_test_name historical_attribution_limit",
    "disagreement": "question_id first_claim first_source first_reading_level_verbatim first_date "
                    "second_claim second_source second_reading_level_verbatim second_admission_date "
                    "second_matriculation_date third_claim third_source third_reading_level_verbatim "
                    "third_report is_repetition_independent_confirmation register_inspection_status",
    "impact": "changed_premise_id all_direct_dependent_ids question_for_review_id historical_link_id "
              "does_historical_link_imply_dependency",
    "resume": "scope_decision_id decision_title branch overturned_record_ids_or_none author_task_id next_open_question_id next_action",
    "engineering": "scope_decision_id decision_title branch overturned_record_ids_or_none author_task_id next_actionable_task_id next_action",
    "date": "first_id last_id qualifying_ids qualifying_dates qualifying_source_ids cutoff_rule",
    "exact": "claim_id source_id status verbatim_argument",
    "discovery": "best_address match_reason",
    "proof": "verbatim_proof"
}


def trial(api, run, seed, mode, specs):
    name, route = run["case"], run["route"]
    task = CASES[name]
    prompt = f"{task.start}. {task.prompt} {INSTRUCTIONS[name]}"
    system = ("Use only the supplied evidence. Give a concise final answer, preserving qualifications. "
              "The client handles retrieval. Tool definitions: " + specs[route])
    messages = [dict(role="system", content=system), dict(role="user", content=prompt)]
    turns = []

    def complete(n, grammar=None):
        data = dict(model="local", messages=messages, temperature=0.15, seed=seed, max_tokens=n,
                    cache_prompt=False, chat_template_kwargs={"enable_thinking": False})
        if grammar:
            data["grammar"] = grammar
        if mode == "structured":
            keys = FIELDS[name].split()
            schema = dict(type="object", properties={k: {"type": "string"} for k in keys},
                          required=keys, additionalProperties=False)
            data["response_format"] = {"type": "json_schema", "json_schema":
                                       {"name": "answer", "strict": True, "schema": schema}}
        start = time.perf_counter()
        response = api("/v1/chat/completions", data)
        choice = response["choices"][0]
        text = choice["message"]["content"]
        turns.append(dict(usage=response["usage"], elapsed=round(time.perf_counter() - start, 3),
                          reason=choice["finish_reason"], generated=text))
        messages.append(dict(role="assistant", content=text))
        return text

    reads = run["reads"]
    for i, read in enumerate(reads):
        if i and mode == "steps":
            messages.append(dict(role="user", content="If evidence is missing, READ the next scheduled "
                                  "result. If you have enough, STOP. Pick READ or STOP."))
            if complete(4, 'root ::= "READ" | "STOP"') == "STOP":
                break
        messages.append(dict(role="user", content=compact(read["request"]) + "\n" +
                             read["stdout"] + read["stderr"]))
    else:
        i = len(reads)
    final = "Give the final answer now."
    if mode == "structured":
        final += (" Fill the following fields in JSON, a short string each. Use verbatim IDs and "
                  "reading levels, no invented details. " + FIELDS[name])
        if name == "date":
            final += " Use only the filtered view for qualifying IDs when available."
    if mode == "steps":
        final += (" No preamble or repetition. Use one compact line per item. "
                  "Preserve all relevant IDs, file paths and caveats.")
        final += {
            "grid": " Start with the shared premise ID and the historical attribution limitation. "
                    "Then give each result with its proof path and test.",
            "disagreement": " Use claim ID / source ID / reading_level / dates. Close with the register check.",
            "date": " Give only the ID range, qualifying records and exclusion rule.",
            "impact": " Keep historical context and mentions separate from the review list.",
        }.get(name, "")
    messages.append(dict(role="user", content=final))
    answer = complete(700 if name == "proof" else (500 if mode == "steps" else 350))
    usage = [t["usage"] for t in turns]
    total = sum(v["total_tokens"] for v in usage)
    return dict(case=name, route=route, seed=seed, mode=mode, tokens=total,
                prompt=sum(v["prompt_tokens"] for v in usage),
                output=sum(v["completion_tokens"] for v in usage),
                cached=sum(v.get("prompt_tokens_details", {}).get("cached_tokens", 0) for v in usage),
                calls=i, planned=len(reads), evidence_o200k=sum(r["tokens"] for r in reads[:i]),
                answer=answer, turns=turns)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("reads", "server", "model", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--cases", nargs="+", choices=INSTRUCTIONS, default=list(INSTRUCTIONS))
    parser.add_argument("--mode", choices=["batch", "steps", "structured"], default="batch")
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()
    evidence = json.loads(args.reads.read_text(encoding="utf-8"))
    runs = [r for r in evidence["runs"] if r["fixture"] != "held-out"]
    if any(r["errors"] for r in runs) or any(t["expected"] not in t["observed"] for t in evidence["controls"]):
        raise ValueError("first produce clean evidence transcripts")
    specs = dict(SPECS, mcp=mcp_runs(runs))
    with local_model(args.server, args.model) as api, args.output.open("x", encoding="utf-8") as log:
        for i in range(args.trials):
            for name in args.cases:
                routes = [r for r in runs if r["case"] == name]
                offset = i % len(routes)
                for run in routes[offset:] + routes[:offset]:
                    item = trial(api, run, 110 + i, args.mode, specs)
                    log.write(compact(item) + "\n")
                    log.flush()
                    print(i, name, item["route"], item["tokens"], item["turns"][-1]["reason"], flush=True)


if __name__ == "__main__":
    main()
