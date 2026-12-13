"""Two-turn local model experiment after one known premise changes."""
import argparse
import json
from pathlib import Path
import re
import tempfile

import tiktoken

from evaluate import archive, install_candidate, PROBE, ALTERED, Session, STUDY
from live import compact, local_model, SPECS


def prompts(route, root):
    archive(root, STUDY)
    mode = route if route in ("files", "existing") else "candidate"
    if mode == "candidate":
        install_candidate(root)
    s = Session(root, mode, tiktoken.get_encoding("o200k_base"), str)
    if mode == "files":
        for ident in ("0012", "0013", "0014"):
            s.show("C-" + ident)
    elif mode == "existing":
        for ident in ("C-0012#statement", "C-0013", "C-0014"):
            s.cli("context", ident)
    else:
        s.cli("context", "Q-0003", *(["--receipt"] if route == "incremental" else []))

    def packet():
        if any(r.status for r in s.reads):
            raise ValueError("unsuccessful read")
        return "\n".join(compact(r.request) + "\n" + r.stdout for r in s.reads)

    initial = packet()
    s.reads.clear()
    file = root / "claims/C-0012.md"
    file.write_text(file.read_text(encoding="utf-8").replace(PROBE, ALTERED), encoding="utf-8")
    if route == "incremental":
        token = re.search(r"receipt ([0-9a-f]{20})", initial)[1]
        s.cli("context", "Q-0003", "--since-receipt", token)
    elif route == "files":
        s.show("C-0012")
    elif route == "existing":
        s.cli("context", "C-0012#statement")
    elif route == "exact":
        s.cli("get", "C-0012#statement")
    else:
        s.cli("context", "Q-0003")
    update = packet()
    if PROBE not in initial or ALTERED not in update or PROBE in update:
        raise ValueError("invalid or stale evidence")
    return SPECS[mode], initial, update


def run(api, packet, seed):
    spec, initial, update = packet
    messages = [dict(role="system", content="Use only supplied evidence. No prose. Available tools: " + spec)]
    result = {}
    for step, text, request in [
        ("initial", initial, "List only the two claim IDs that assume C-0012."),
        ("edit", update, "C-0012 just changed. Give the new array dimensions and both claim IDs to review.")]:
        messages.append(dict(role="user", content=text + "\n" + request))
        response = api("/v1/chat/completions", dict(model="local", messages=messages,
                       temperature=0.15, seed=seed, max_tokens=75, cache_prompt=False,
                       chat_template_kwargs={"enable_thinking": False}))
        choice = response["choices"][0]
        answer = choice["message"]["content"]
        messages.append(dict(role="assistant", content=answer))
        cited = set(re.findall(r"C-\d{4}", answer))
        if step == "edit":
            cited.discard("C-0012")  # Repeating the premise as a citation is allowed.
        correct = choice["finish_reason"] == "stop" and cited == {"C-0013", "C-0014"}
        if step == "edit":
            correct &= bool(re.search(r"(four|4)\s*[-x× ]\s*(by[- ]?)?\s*(six|6)", answer, re.I))
        result[step] = {"correct": correct, "answer": answer, "usage": response["usage"]}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("server", "model", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    routes = ["files", "existing", "full", "incremental", "exact"]
    with tempfile.TemporaryDirectory() as tmp:
        packets = {route: prompts(route, Path(tmp) / route) for route in routes}
    with local_model(args.server, args.model) as api, args.output.open("x", encoding="utf-8") as log:
        for i in range(3):
            for route in routes[i:] + routes[:i]:
                item = run(api, packets[route], 110+i)
                log.write(compact(dict(route=route, seed=110+i, **item)) + "\n")
                log.flush()
                print(route, [(s["correct"], s["usage"]["total_tokens"]) for s in item.values()])
