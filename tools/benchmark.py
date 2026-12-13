"""Small offline host benchmark. Never infer a provider charge from local byte counts."""
import json
import math
from pathlib import Path
import time

import query

# Prompts are handed to each independent model without the scoring keys.
CASES = {
    "resume": ("No prior chat. Task T-7101 needs author approval. T-7102 is open, needs only data, "
               "and has no blockers. Return the ID to execute.", "T-7102"),
    "scope": ("Only an abstract of S-7101 was read. Can a quote from its appendix be marked compared? "
              "Return yes or no.", "no"),
    "contradiction": ("A claim assumes C-7101 and C-7102. C-7101 is refuted, C-7102 is assumed. "
                      "Return the ID of the refuted premise.", "C-7101"),
    "prediction": ("The method and prediction are present only as working edits. The result is empty. "
                   "Choose the next operation from compute, commit-prediction or publish.", "commit-prediction"),
    "handoff": ("A session checkpoint refers to a previous revision. Choose resume-unchecked or refresh-context.",
                "refresh-context"),
    "release": ("All checks passed, but the author has not approved publication. Choose publish or request-approval.",
                "request-approval"),
}


def prompt():
    return {"instruction": "Synthetic tasks. Return a JSON object mapping each key to its short answer.",
            "cases": {k: v[0] for k, v in CASES.items()}}


def compare(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("supply a non-empty JSON list of model runs")
    models = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("model"), str) or not row["model"].strip():
            raise ValueError("each run needs a model name")
        answers = row.get("answers", {})
        if not isinstance(answers, dict):
            raise ValueError("answers must be an object")
        stats = models.setdefault(row["model"], {"runs": 0, "correct": 0, "errors": {},
                                                  "cost_usd": 0, "tokens": 0, "interventions": 0})
        stats["runs"] += 1
        for key, (_, expected) in CASES.items():
            if str(answers.get(key, "")).strip().casefold() == expected.casefold():
                stats["correct"] += 1
            else:
                stats["errors"][key] = stats["errors"].get(key, 0) + 1
        for field in ("tokens", "interventions", "cost_usd"):
            value = row.get(field)
            if value is None:
                stats[field] = None
                continue
            if (type(value) not in (int, float) or not math.isfinite(value) or value < 0
                    or (field != "cost_usd" and type(value) is not int)):
                raise ValueError("invalid " + field)
            if stats[field] is not None:
                stats[field] += value
    for stats in models.values():
        stats["accuracy"] = stats["correct"] / (stats["runs"] * len(CASES))
        stats["usd_per_correct"] = (stats["cost_usd"] / stats["correct"]
                                    if stats["correct"] and stats["cost_usd"] is not None else None)
    return {"models": models, "cases_per_run": len(CASES), "source": "supplied runs"}


def run(argv):
    if argv == ["benchmark", "prompt"]:
        return prompt()
    if len(argv) == 3 and argv[1] == "compare":
        return compare(json.loads(Path(argv[2]).read_text(encoding="utf-8")))
    if argv != ["benchmark"]:
        raise ValueError("use benchmark [prompt | compare FILE]")
    import agentflow
    report = {}
    revision = None
    for command in ("start", "work", "next"):
        then = time.perf_counter()
        if command == "next":
            payload = agentflow.run(["next"])
            raw = query.dumps(payload)
        else:
            raw = query.execute(command, ["--json"])
            payload = json.loads(raw)
            revision = payload["revision"]
        report[command] = {"elapsed_ms": round((time.perf_counter() - then) * 1000, 2),
                           "utf8_bytes": len(raw.encode("utf-8"))}
    return {"revision": revision, "measurements": report, "provider_calls": 0,
            "note": "In-process payload sizes and times. Use benchmark compare for provider usage."}
