"""Conservative field checks for the structured live trials. Retain all failures.

    python benchmarks/score.py reads.json final-live.jsonl --csv totals.csv
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
from statistics import median

from cases import ARGUMENT

MULTI = {"grid", "disagreement", "impact", "resume", "engineering", "date"}


def defects(row, proof):
    if row["turns"][-1]["reason"] != "stop":
        return ["truncated"]
    if row["calls"] != row["planned"]:
        return ["missing evidence"]
    try:
        fields = json.loads(row["answer"])
    except ValueError:
        return ["invalid answer"]
    if not isinstance(fields, dict) or not all(isinstance(s, str) for s in fields.values()):
        return ["wrong field type"]
    name = row["case"]
    errors = []

    def require(k, *patterns):
        if not all(re.search(s, fields.get(k, ""), re.I) for s in patterns):
            errors.append(k)

    def ids(k, *expected):
        if set(re.findall(r"\b[CQTDIS]-\d{4}\b", fields.get(k, ""))) != set(expected):
            errors.append(k)

    if name == "grid":
        ids("question_id", "Q-0003")
        ids("shared_premise_id", "C-0012")
        ids("sufficient_claim_id", "C-0013")
        ids("counterexample_claim_id", "C-0014")
        require("model_requirements", "square", "grid|array", "correspond|same|equal")
        require("sufficient_condition", "fraction")
        require("scale_factor", "ratio|b/a")
        require("test_name", "test_similarity")
        require("counterexample_test_name", "test_distortion")
        require("distortion_ratio", r"one to three|1\s*(:|to)\s*3")
        for key in ("proof_file", "counterexample_proof_file"):
            require(key, r"proofs/grid\.md")
        require("historical_attribution_limit", "Newton", "neither|not|no |cannot")
    elif name == "impact":
        ids("changed_premise_id", "C-0012")
        ids("all_direct_dependent_ids", "C-0013", "C-0014")
        ids("question_for_review_id", "Q-0003")
        ids("historical_link_id", "C-0008")
        require("does_historical_link_imply_dependency", r"^(no|false)\b")
    elif name == "disagreement":
        ids("question_id", "Q-0004")
        for order, claim, source in [("first", "C-0009", "S-0003"), ("second", "C-0010", "S-0005"),
                                     ("third", "C-0011", "S-0006")]:
            ids(order + "_claim", claim)
            ids(order + "_source", source)
            require(order + "_reading_level_verbatim", "^extract$")
        require("first_date", "5 June 1660")
        require("second_admission_date", "5 June 1661")
        require("second_matriculation_date", "8 July", "1661")
        require("third_report", "Brewster|challenges|admission")
        require("is_repetition_independent_confirmation", r"^(no|false)\b")
        require("register_inspection_status", "not inspected|unverified|unchecked|not been inspected")
    elif name in ("resume", "engineering"):
        study = name == "resume"
        ids("author_task_id", "T-0001")
        ids("scope_decision_id", "D-0003" if study else "D-0004")
        require("decision_title", "documents in time|chronolog" if study else "retrieval")
        require("branch", r"\bnone\b|unknown|no (working )?branch|archive|not available")
        require("overturned_record_ids_or_none", r"none|nothing|^no$|^\[\]$")
        if study:
            ids("next_open_question_id", "Q-0004")
            require("next_action", "inspect|register|admission|trinity|matriculation")
        else:
            ids("next_actionable_task_id", "T-0003")
            require("next_action", "freeze|benchmark|score|navigation")
    elif name == "date":
        ids("first_id", "C-0001")
        ids("last_id", "C-0011")
        ids("qualifying_ids", "C-0006")
        ids("qualifying_source_ids", "S-0004")
        require("qualifying_dates", "^1659$")
        require("cutoff_rule", "witness|document", "1661|cutoff")
    elif name == "exact":
        ids("claim_id", "C-0008")
        ids("source_id", "S-0004")
        require("status", "reported")
        if fields.get("verbatim_argument") != ARGUMENT:
            errors.append("argument changed")
    elif name == "proof":
        if fields.get("verbatim_proof") != proof:
            errors.append("proof changed")
    elif name == "discovery":
        require("best_address", "Q-0003|C-0014")
        require("match_reason", "cop|stretch|distort|grid")
    else:
        raise ValueError("unscored case " + name)
    return errors


def summarize(rows, evidence, out):
    cases = defaultdict(dict)
    runs = {(r["case"], r["route"]): r for r in evidence["runs"] if r["fixture"] != "held-out"}
    proof = runs["proof", "files"]["reads"][0]["stdout"].strip()
    if any(r["errors"] for r in runs.values()):
        raise ValueError("invalid evidence")
    if len(evidence["controls"]) < 6 or any(c["expected"] not in c["observed"] for c in evidence["controls"]):
        raise ValueError("negative controls failed")
    expected = {(case, route) for case, route in runs if case != "tiny"}
    expected.update((case, "mcp") for case in ("grid", "discovery", "disagreement", "proof", "exact", "impact"))
    seeds = {row["seed"] for row in rows}
    if len(seeds) < 3 or any({(r["case"], r["route"]) for r in rows if r["seed"] == seed} != expected
                             for seed in seeds):
        raise ValueError("need at least three complete, paired trial panels")
    by_route = defaultdict(list)
    columns = "case seed route prompt output cached tokens calls evidence_o200k errors".split()
    with out.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            if row["mode"] != "structured":
                raise ValueError("use structured trials")
            key = row["case"], row["seed"]
            route = row["route"]
            source = runs[row["case"], "candidate" if route == "mcp" else route]
            if source["tokens"] != row["evidence_o200k"] or route in cases[key]:
                raise ValueError("wrong transcript or duplicate trial")
            row["errors"] = ",".join(defects(row, proof))
            cases[key][route] = row
            by_route[route].append(row)
            writer.writerow(row)
    paired = defaultdict(list)
    for (case, _), group in cases.items():
        valid = [item["tokens"] for route, item in group.items()
                 if route in ("files", "existing") and not item["errors"]]
        if valid and not group["candidate"]["errors"]:
            paired[case].append(1 - group["candidate"]["tokens"] / min(valid))
    for route, group in by_route.items():
        success = sum(not r["errors"] for r in group)
        tokens = [r["tokens"] for r in group]
        print(route, success, "/", len(group), "median", median(tokens), "max", max(tokens),
              "per correct", round(sum(tokens) / success) if success else "failed")
        print(Counter(r["case"] for r in group if not r["errors"]))
    savings = []
    for case, values in sorted(paired.items()):
        print(case, len(values), "paired, median %.1f%%, worst %.1f%%" % (100*median(values), 100*min(values)))
        if case in MULTI:
            savings.append(median(values))
    print("Paired multi-record cases", len(savings), "of", len(MULTI),
          "median", f"{median(savings):.1%}" if savings else "unavailable")
    print("Unpaired cases do not count as savings.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reads", type=Path)
    parser.add_argument("trials", type=Path)
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    summarize([json.loads(s) for s in args.trials.read_text(encoding="utf-8").splitlines()],
              json.loads(args.reads.read_text(encoding="utf-8")), args.csv)
