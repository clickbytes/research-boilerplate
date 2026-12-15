#!/usr/bin/env python3
"""Offline checks for evidence transfers and trial outcome classification.

Input to evaluate_transfer is a mapping with owner {id, revision, evidence_root,
quantity, unit, regime} and consumers [{id, revision, evidence_root, quantity,
unit, regime}]. Trial outcomes are evaluated independently with evaluate_outcome.
This helper flags comparability; it does not judge claim truth or change records.
"""

import json
import sys


def evaluate_transfer(owner, consumers):
    """Return per-consumer issues and unique evidence roots, counting each once."""
    required = ("id", "revision", "evidence_root", "quantity", "unit", "regime")
    if not isinstance(owner, dict) or not isinstance(consumers, list):
        raise ValueError("expected an owner object and consumer list")
    for row in [owner, *consumers]:
        if not isinstance(row, dict) or any(not isinstance(row.get(k), str) or not row[k].strip() for k in required):
            raise ValueError("each evidence field must be a nonempty string")
    seen = {owner["evidence_root"]}
    rows = []
    for consumer in consumers:
        issues = []
        if consumer["revision"] != owner["revision"]:
            issues.append("revision_mismatch")
        if consumer["quantity"] != owner["quantity"] or consumer["unit"] != owner["unit"]:
            issues.append("incompatible_quantity_or_unit")
        if consumer["regime"] != owner["regime"]:
            issues.append("regime_mismatch")
        if consumer["evidence_root"] != owner["evidence_root"]:
            issues.append("different_evidence_root")
        seen.add(consumer["evidence_root"])
        rows.append({"consumer": consumer["id"], "issues": issues,
                     "disposition": "quarantine" if issues else "comparable"})
    return {"owner": owner["id"], "transfers": rows,
            "unique_evidence_roots": sorted(seen), "evidence_source_count": len(seen)}


def evaluate_outcome(*, inputs_present, controls_valid, discriminates,
                     prediction_favored=None):
    """Classify an attempt without promoting or changing any claim."""
    if any(type(value) is not bool for value in (inputs_present, controls_valid, discriminates)):
        raise ValueError("trial flags must be booleans")
    if not inputs_present:
        return "not-run"
    if not controls_valid:
        return "failed"
    if not discriminates:
        return "inconclusive"
    if prediction_favored is True:
        return "supports"
    if prediction_favored is False:
        return "refutes"
    raise ValueError("prediction_favored must be true or false when result discriminates")


def main(argv):
    if argv != ["transfer"]:
        print("usage: evidence.py transfer < transfer.json", file=sys.stderr)
        return 2
    try:
        payload = json.load(sys.stdin)
        result = evaluate_transfer(payload["owner"], payload["consumers"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
