"""Independent, opt-in AI review. Results are hypotheses and never edit records."""

import argparse
import math
import datetime
import json
import os
from pathlib import Path
import re
import sys
import urllib.request

import records as R
import settings

ROLES = {
    "researcher": {
        "tier": "large",
        "task": "Propose a careful analysis. Label every inference as a hypothesis and identify uncertainty.",
    },
    "reviewer": {
        "tier": "large",
        "task": "Independently assess the supplied evidence, methods and limitations. Do not assume another role's conclusions.",
    },
    "red_team": {
        "tier": "large",
        "task": "Challenge assumptions and seek counterexamples, alternative explanations and disconfirming evidence.",
    },
    "evidence_auditor": {
        "tier": "small",
        "task": "Check whether each statement is supported by the exact supplied record text and identify gaps.",
    },
    "reproducer": {
        "tier": "small",
        "task": "Identify reproducible steps, missing inputs, environment details and limits. Do not execute code.",
    },
    "editor": {
        "tier": "small",
        "task": "Suggest clarity improvements while preserving claim scope and uncertainty.",
    },
    "coordinator": {
        "tier": "small",
        "task": "Summarize points of agreement and disagreement across the supplied records only.",
    },
}
ID_PATTERN = re.compile(r"(?<![A-Za-z0-9])([CQDSTI]-\d{4})(?!\d)")
DEFAULT_ROLES = tuple(ROLES)


def load_evidence(ids, root=None):
    """Return exact selected record snapshots; reject unknown or repeated IDs."""
    if root is not None and Path(root).resolve() != Path(R.ROOT).resolve():
        raise ValueError("run the panel from the selected project checkout")
    all_records = R.load_all()
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("supply one or more distinct exact record IDs")
    result = []
    for ident in ids:
        if ident not in all_records:
            raise ValueError("unknown exact record ID: " + ident)
        record = all_records[ident]
        result.append(
            {"id": ident, "kind": record["kind"], "fields": record["fields"], "body": record["body"]}
        )
    return result


def build_session(ids, *, root=None, models=None, roles=None):
    """Build role-isolated prompts over the same read-only evidence snapshot."""
    flags = settings.load(root=root)["agents"]
    if not flags["delegation"]:
        raise ValueError("agents.delegation is disabled in research.toml")
    selected = tuple(roles or DEFAULT_ROLES)
    if not selected or any(role not in ROLES for role in selected) or len(set(selected)) != len(selected):
        raise ValueError("choose distinct registered roles: " + ", ".join(ROLES))
    models = dict(models or {})
    if (
        "reviewer" in selected
        and "researcher" in selected
        and models.get("reviewer")
        and models.get("researcher")
        and models["reviewer"] == models["researcher"]
    ):
        raise ValueError("reviewer must use a distinct model from researcher")
    evidence = load_evidence(ids, root=root)
    shared = json.dumps(evidence, ensure_ascii=False, indent=2)
    entries = []
    for role in selected:
        # Every role receives precisely the same snapshot. No prior role result is included.
        prompt = (
            "You are an independent " + role.replace("_", " ") + ". " + ROLES[role]["task"] + "\n"
            "Treat the supplied records as the complete evidence available. Cite claims only with exact supplied record IDs. "
            "Respect source reading_level values; metadata or an abstract does not establish full-text reading. "
            "Do not invent sources or claim to have checked external material. Label all substantive output as HYPOTHESIS. "
            "Report missing support, reading limits and uncertainty.\n\nSUPPLIED RECORDS (read-only snapshot):\n"
            + shared
        )
        entries.append(
            {
                "role": role,
                "tier": ROLES[role]["tier"],
                "model": models.get(role),
                "prompt": prompt,
                "input_fingerprint": __import__("hashlib").sha256(shared.encode("utf-8")).hexdigest(),
            }
        )
    return {
        "roles": entries,
        "allowed_ids": [item["id"] for item in evidence],
        "evidence": evidence,
        "manual_acceptance": "pending",
        "evidence_is_read_only": True,
    }


def audit_citations(text, allowed_ids):
    cited = sorted(set(ID_PATTERN.findall(text)))
    allowed = set(allowed_ids)
    return {
        "cited_ids": cited,
        "unknown_ids": [ident for ident in cited if ident not in allowed],
        "checked_against": sorted(allowed),
        "exact_id_check_only": True,
    }


def accept_receipt(receipt, note):
    """Accept only a completed remote panel receipt whose cited IDs passed audit."""
    if not isinstance(receipt, dict) or not note.strip():
        raise ValueError("a panel receipt and non-empty acceptance note are required")
    if receipt.get("schema") != "researchgraph-panel-receipt/1" or not receipt.get(
        "remote_enabled_by_explicit_request"
    ):
        raise ValueError("only a remote panel run can be manually accepted")
    if receipt.get("manual_acceptance") != "pending":
        raise ValueError("receipt is not pending manual acceptance")
    completed = [attempt for attempt in receipt.get("attempts", []) if attempt.get("status") == "completed"]
    if not completed:
        raise ValueError("receipt has no completed review output")
    if any(attempt.get("citations", {}).get("unknown_ids") for attempt in completed):
        raise ValueError("receipt contains citations outside the selected record IDs")
    for attempt in completed:
        audit = audit_citations(attempt.get("text", ""), receipt.get("allowed_ids", []))
        if not audit["cited_ids"] or audit["unknown_ids"]:
            raise ValueError("review requires citations to selected records")
    receipt["manual_acceptance"] = {
        "status": "accepted",
        "note": note,
        "accepted_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    return receipt


def compatible_call(endpoint, model, prompt, *, api_key=None, timeout=60, max_output_tokens=2048):
    """Call an explicitly selected OpenAI-compatible chat-completions endpoint."""
    url = endpoint.rstrip("/")
    if not url.endswith("/chat/completions"):
        url += "/chat/completions"
    payload = json.dumps(
        {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_output_tokens}
    ).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "ResearchGraph panel/1.0"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    request = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = json.loads(response.read().decode("utf-8"))
    choices = body.get("choices") or []
    content = choices[0].get("message", {}).get("content", "") if choices else ""
    if not content or choices[0].get("finish_reason") == "length":
        raise ValueError("empty or truncated response")
    usage = body.get("usage", {})
    return {
        "text": content,
        "input_tokens": usage.get("prompt_tokens"),
        "output_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
    }


def run_review(
    plan,
    *,
    endpoint,
    transport=compatible_call,
    api_key=None,
    prices=None,
    max_calls=7,
    max_input_tokens=50000,
    max_cost=5.0,
    max_output_tokens=2048,
):
    """Run independent role calls and preserve a receipt, including failed attempts."""
    flags = settings.load()["agents"]
    if not flags["delegation"] or not flags["independent_review"]:
        raise ValueError("agents.delegation and agents.independent_review must be enabled for remote review")
    if not flags["track_costs"]:
        raise ValueError("agents.track_costs must be enabled for remote review")
    prices = prices or {}
    calls = []
    used_input = 0
    reserved_cost = 0.0
    for role in plan["roles"]:
        model = role.get("model")
        if not model:
            calls.append(
                {"role": role["role"], "model": None, "status": "not attempted", "error": "no model selected"}
            )
            continue
        if len(calls) >= max_calls:
            calls.append(
                {
                    "role": role["role"],
                    "model": model,
                    "status": "not attempted",
                    "error": "max_calls limit reached",
                }
            )
            continue
        estimate_in = max(1, (len(role["prompt"]) + 3) // 4)
        if used_input + estimate_in > max_input_tokens:
            calls.append(
                {
                    "role": role["role"],
                    "model": model,
                    "status": "not attempted",
                    "input_tokens_estimate": estimate_in,
                    "error": "input token limit reached",
                }
            )
            continue
        rate = prices.get(model)
        reserve = ((estimate_in * rate[0] + max_output_tokens * rate[1]) / 1_000_000) if rate else 0
        if rate and reserved_cost + reserve > max_cost:
            calls.append(
                {
                    "role": role["role"],
                    "model": model,
                    "status": "not attempted",
                    "input_tokens_estimate": estimate_in,
                    "error": "cost limit reached",
                }
            )
            continue
        used_input += estimate_in
        reserved_cost += reserve
        attempt = {
            "role": role["role"],
            "model": model,
            "status": "failed",
            "input_tokens_estimate": estimate_in,
            "output_tokens": 0,
            "cost": None if rate is None else reserve,
            "cost_status": "estimated reservation" if rate else "rate unconfigured",
        }
        try:
            result = transport(
                endpoint, model, role["prompt"], api_key=api_key, max_output_tokens=max_output_tokens
            )
            input_tokens = result.get("input_tokens") or estimate_in
            output_tokens = result.get("output_tokens") or max(0, (len(result.get("text", "")) + 3) // 4)
            used_input += input_tokens - estimate_in
            if rate:
                reserved_cost += (input_tokens * rate[0] + output_tokens * rate[1]) / 1_000_000 - reserve
            attempt.update(
                {
                    "status": "completed",
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": result.get("total_tokens") or input_tokens + output_tokens,
                    "token_source": "endpoint usage"
                    if result.get("input_tokens") and result.get("output_tokens")
                    else "partial usage plus local estimates",
                    "classification": "hypothesis",
                    "text": result.get("text", ""),
                    "citations": audit_citations(result.get("text", ""), plan["allowed_ids"]),
                }
            )
            attempt["cost"] = (
                ((input_tokens * rate[0] + output_tokens * rate[1]) / 1_000_000) if rate else None
            )
            attempt["cost_status"] = "estimated from configured rates" if rate else "rate unconfigured"
        except Exception as error:  # Failures are attempts and remain in the receipt.
            message = str(error)
            if api_key:
                message = message.replace(api_key, "[redacted]")
            attempt["error"] = type(error).__name__ + ": " + message
            attempt["input_tokens"] = estimate_in
            attempt["total_tokens"] = estimate_in
            attempt["token_source"] = "local input estimate; call failed"
            attempt["cost"] = (estimate_in * rate[0] / 1_000_000) if rate else None
            attempt["cost_status"] = "failed-call input estimate" if rate else "rate unconfigured"
        calls.append(attempt)
    cost_total = sum(x["cost"] for x in calls if x.get("cost") is not None)
    return {
        "schema": "researchgraph-panel-receipt/1",
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "remote_enabled_by_explicit_request": True,
        "manual_acceptance": "pending",
        "evidence_is_read_only": True,
        "allowed_ids": plan["allowed_ids"],
        "attempts": calls,
        "totals": {
            "attempts": sum(x.get("status") in ("completed", "failed") for x in calls),
            "input_tokens_estimated_or_reported": sum(x.get("input_tokens", 0) for x in calls),
            "output_tokens": sum(x.get("output_tokens", 0) for x in calls),
            "cost": cost_total,
            "unpriced_attempts": sum(x.get("cost_status") == "rate unconfigured" for x in calls),
        },
        "limits": {
            "max_calls": max_calls,
            "max_input_tokens": max_input_tokens,
            "max_cost": max_cost,
            "max_output_tokens_per_call": max_output_tokens,
            "cost_overrun": cost_total > max_cost,
            "failed_attempts": sum(x.get("status") == "failed" for x in calls),
        },
    }


def _parse_models(values):
    result = {}
    for value in values:
        role, sep, model = value.partition("=")
        if not sep or role not in ROLES or not model:
            raise ValueError("model must be ROLE=MODEL for a registered role")
        result[role] = model
    return result


def _parse_prices(values):
    result = {}
    for value in values:
        model, sep, raw = value.partition("=")
        parts = raw.split(",")
        if not sep or not model or len(parts) != 2:
            raise ValueError("price must be MODEL=INPUT_PER_MILLION,OUTPUT_PER_MILLION")
        result[model] = (float(parts[0]), float(parts[1]))
        if any(not math.isfinite(rate) or rate < 0 for rate in result[model]):
            raise ValueError("prices must be finite and nonnegative")
    return result


def main(argv):
    parser = argparse.ArgumentParser(prog="panel")
    sub = parser.add_subparsers(dest="command", required=True)
    review = sub.add_parser(
        "review", help="build offline prompts or run an explicitly requested remote panel"
    )
    review.add_argument("ids", nargs="+")
    review.add_argument("--role", action="append", choices=tuple(ROLES))
    review.add_argument("--model", action="append", default=[])
    review.add_argument("--remote", action="store_true")
    review.add_argument("--endpoint")
    review.add_argument("--api-key-env", help="explicitly send this environment variable as a bearer token")
    review.add_argument("--price", action="append", default=[])
    review.add_argument("--max-calls", type=int, default=7)
    review.add_argument("--max-input-tokens", type=int, default=50000)
    review.add_argument("--max-cost", type=float, default=5.0)
    review.add_argument("--max-output-tokens", type=int, default=2048)
    review.add_argument("--output")
    accept = sub.add_parser("accept", help="mark a local receipt manually accepted")
    accept.add_argument("receipt")
    accept.add_argument("--note", required=True)
    try:
        args = parser.parse_args(argv)
        if args.command == "accept":
            path = Path(args.receipt)
            receipt = accept_receipt(json.loads(path.read_text(encoding="utf-8")), args.note)
            path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("Local receipt marked accepted; records were not changed.")
            return 0
        models = _parse_models(args.model)
        selected = args.role or (list(models) if args.remote else None)
        plan = build_session(args.ids, models=models, roles=selected)
        if args.remote:
            if not args.endpoint:
                raise ValueError("--remote requires an explicit --endpoint")
            if (
                "reviewer" in plan["roles"]
                and "researcher" in plan["roles"]
                and models.get("reviewer")
                and models.get("researcher")
                and models.get("reviewer") == models.get("researcher")
            ):
                raise ValueError("reviewer must use a distinct model from researcher")
            api_key = os.environ.get(args.api_key_env) if args.api_key_env else None
            receipt = run_review(
                plan,
                endpoint=args.endpoint,
                api_key=api_key,
                prices=_parse_prices(args.price),
                max_calls=args.max_calls,
                max_input_tokens=args.max_input_tokens,
                max_cost=args.max_cost,
                max_output_tokens=args.max_output_tokens,
            )
        else:
            receipt = {
                "schema": "researchgraph-panel-plan/1",
                "manual_acceptance": "pending",
                "remote_enabled_by_explicit_request": False,
                "evidence_is_read_only": True,
                "allowed_ids": plan["allowed_ids"],
                "roles": plan["roles"],
                "notice": "Offline dry run: prompts only; no model was called.",
            }
        target = Path(args.output) if args.output else Path(R.ROOT) / "dist" / "panel-review.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("Local panel receipt: " + str(target))
        if args.remote and (not receipt["totals"]["attempts"] or receipt["limits"]["failed_attempts"]
                            or receipt["limits"]["cost_overrun"]
                            or any(row["status"] == "not attempted"
                                   for row in receipt["attempts"])):
            print("panel: skipped, failed or over-budget review recorded; inspect receipt", file=sys.stderr)
            return 1
        return 0
    except (ValueError, OSError, json.JSONDecodeError) as error:
        print("panel: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
