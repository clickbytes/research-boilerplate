"""Local, bounded model routing for host-managed agent assignments.

This module prepares assignments only. A host LLM executes them and reports
the result through record_attempt; no provider or network is contacted here.
"""
import copy
import datetime
import json
import math
from pathlib import Path

import records as R
import settings

DEFAULT_POLICY = {
    "models": {"small": "small", "medium": "medium", "large": "large"},
    "prices_per_million": {
        "small": {"input": 0.20, "output": 0.80},
        "medium": {"input": 1.00, "output": 4.00},
        "large": {"input": 5.00, "output": 15.00},
    },
    "estimated_input_tokens": 4000, "max_output_tokens": 1500,
    "max_parallel": 3, "iteration_budget_usd": 2.0, "total_budget_usd": 10.0,
    "review": True, "sensitive_terms": ["decide", "publication", "publish", "external contact", "scope"],
}
STATE = ".researchgraph/delegation-state.json"


def _root(root=None):
    return Path(root or R.ROOT).resolve()


def _policy(root=None):
    path = _root(root) / "agent-policy.json"
    policy = copy.deepcopy(DEFAULT_POLICY)
    if path.exists():
        try:
            supplied = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"agent-policy.json: {exc}") from exc
        if not isinstance(supplied, dict) or set(supplied) - set(policy):
            raise ValueError("agent-policy.json has unknown policy keys")
        policy.update(supplied)
    for key in ("estimated_input_tokens", "max_output_tokens", "max_parallel"):
        if type(policy[key]) is not int or policy[key] <= 0:
            raise ValueError(f"agent policy {key} must be a positive integer")
    for key in ("iteration_budget_usd", "total_budget_usd"):
        if not isinstance(policy[key], (int, float)) or not math.isfinite(policy[key]) or policy[key] < 0:
            raise ValueError(f"agent policy {key} must be finite and nonnegative")
    if (not isinstance(policy["models"], dict) or not isinstance(policy["prices_per_million"], dict)
            or not isinstance(policy["review"], bool) or not isinstance(policy["sensitive_terms"], list)
            or not all(isinstance(t, str) for t in policy["sensitive_terms"])):
        raise ValueError("invalid agent policy")
    for tier in ("small", "medium", "large"):
        if tier not in policy["models"] or not isinstance(policy["models"][tier], str) or not policy["models"][tier]:
            raise ValueError("agent policy needs model names for small, medium and large")
        price = policy["prices_per_million"].get(tier, {})
        if not isinstance(price, dict) or any(not isinstance(price.get(k), (int, float)) or not math.isfinite(price[k]) or price[k] < 0
               for k in ("input", "output")):
            raise ValueError(f"agent policy prices for {tier} must be finite and nonnegative")
    return policy


def _state_path(root=None):
    return _root(root) / STATE


def _load_state(root=None):
    path = _state_path(root)
    if not path.exists():
        return {"schema": "researchgraph-delegation-state/1", "assignments": [], "receipts": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"delegation state: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != "researchgraph-delegation-state/1":
        raise ValueError("unsupported delegation state schema")
    return data


def _save_state(data, root=None):
    path = _state_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    if temp.is_symlink():
        raise ValueError("unsafe delegation state path")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def _charge(attempt):
    actual = attempt.get("actual_cost_usd")
    return actual if actual is not None else (attempt.get("estimated_cost_usd") or 0)


def _running_iteration(records):
    running = [ident for ident, rec in records.items()
               if rec.get("kind") == "iteration" and rec.get("fields", {}).get("status") == "running"]
    return sorted(running)[-1] if running else "none"


def _totals(state):
    attempts = [a for row in state["assignments"] for a in row.get("attempts", [])]
    return {"cost_usd": sum(_charge(a) for a in attempts),
            "input_tokens": sum(a.get("input_tokens", 0) or 0 for a in attempts),
            "output_tokens": sum(a.get("output_tokens", 0) or 0 for a in attempts)}


def summary(root=None, iteration=None):
    """Return budgets, reservations, active slots and accounted usage."""
    policy, state = _policy(root), _load_state(root)
    total = _totals(state)
    active = [a for a in state["assignments"] if a.get("status") == "reserved"]
    reserved = sum(a.get("reserved_cost_usd", 0) for a in active)
    current_iter = iteration if iteration is not None else (
        state["assignments"][-1].get("iteration") if state["assignments"] else None)
    iter_spent = sum(_charge(x)
                     for row in state["assignments"] if row.get("iteration") == current_iter
                     for x in row.get("attempts", []))
    iter_reserved = sum(row.get("reserved_cost_usd", 0) for row in active
                        if row.get("iteration") == current_iter)
    return {"used": total, "reserved_cost_usd": reserved, "active_assignments": len(active),
            "max_parallel": policy["max_parallel"], "remaining_parallel": max(0, policy["max_parallel"]-len(active)),
            "total_budget_usd": policy["total_budget_usd"],
            "remaining_total_usd": max(0, policy["total_budget_usd"]-total["cost_usd"]-reserved),
            "iteration": current_iter, "iteration_budget_usd": policy["iteration_budget_usd"],
            "remaining_iteration_usd": max(0, policy["iteration_budget_usd"]-iter_spent-iter_reserved)}


def _estimate(policy, tier, input_tokens=None, output_tokens=None):
    p = policy["prices_per_million"][tier]
    return ((input_tokens or policy["estimated_input_tokens"])*p["input"] +
            (output_tokens or policy["max_output_tokens"])*p["output"])/1_000_000


def run(argv, root=None):
    """Prepare and persist a small-first assignment; argv starts with delegate."""
    if len(argv) > 1 and argv[0] == "delegate" and argv[1] in ("summary", "retry", "settle", "import"):
        argv = argv[1:]
    if len(argv) == 2 and argv[0] == "import":
        return consume_panel_receipt(json.loads(Path(argv[1]).read_text(encoding="utf-8")), root)
    if argv == ["summary"]:
        return summary(root)
    if len(argv) == 2 and argv[0] == "retry":
        return retry(argv[1], root=root)
    if len(argv) == 2 and argv[0] == "settle":
        try:
            data = json.loads(argv[1])
        except json.JSONDecodeError as exc:
            raise ValueError("settle expects a JSON object") from exc
        if not isinstance(data, dict):
            raise ValueError("settle expects a JSON object")
        assignment_id = data.pop("assignment_id", None)
        keys = {"status", "input_tokens", "output_tokens", "actual_cost_usd", "result", "error"}
        if not isinstance(assignment_id, str) or "status" not in data or set(data) - keys:
            raise ValueError("settle needs assignment_id, status and supported usage fields")
        return record_attempt(assignment_id, root=root, **data)
    if len(argv) != 2 or argv[0] != "delegate":
        raise ValueError("usage: delegate TASK_ID | summary | retry ASSIGNMENT_ID | settle JSON")
    with R.writer_lock(root):
        return _reserve(argv[1], root)


def _eligible(task_id, policy, root):
    """Check current records and agent permissions on every reservation, including retries."""
    if _root(root) != _root():
        raise ValueError("delegate from the selected project checkout")
    try:
        import agentflow
    except ImportError as exc:
        raise ValueError("agentflow is unavailable") from exc
    packet = agentflow.run(["packet", task_id])
    if not isinstance(packet, dict):
        raise ValueError("agentflow packet must be a dictionary")
    records = R.load_all()
    rec = records.get(task_id)
    if rec is None:
        raise ValueError("unknown task: " + task_id)
    fields = rec.get("fields", {})
    if rec.get("kind") != "task":
        raise ValueError("delegate requires a task ID")
    flags = settings.load(root=root)["agents"]
    if not flags["delegation"] or not flags["track_costs"] or not flags["independent_review"]:
        raise ValueError("enable delegation, cost tracking and independent review first")
    sensitive_text = (fields.get("sort", "") + " " + fields.get("title", "")).lower()
    sensitive = fields.get("sort") == "decide" or any(x in sensitive_text for x in policy["sensitive_terms"])
    if sensitive:
        return packet, records, True
    from workqueue import classify
    item = next((x for x in classify(records) if x.ident == task_id), None)
    if item is None or item.state != "actionable":
        raise ValueError("only actionable tasks can be delegated")
    return packet, records, False


def _reserve(task_id, root):
    policy = _policy(root)
    packet, records, sensitive = _eligible(task_id, policy, root)
    if sensitive:
        return {"status": "escalated", "task_id": task_id,
                "reason": "sensitive or author decision task", "packet": packet}
    tier = "small"
    # Packet may explicitly state a required tier; honor only registered tiers.
    requested = packet.get("tier")
    if requested not in (None, "small", "medium", "large"):
        raise ValueError("packet tier must be small, medium or large")
    if requested:
        tier = requested
    cost = _estimate(policy, tier)
    model = policy["models"][tier]
    reviewer = None
    if policy["review"]:
        reviewer = next((policy["models"][t] for t in ("small", "medium", "large")
                         if policy["models"][t] != model), None)
        if reviewer is None:
            raise ValueError("reviewer must use a different model")
    state = _load_state(root)
    active = [a for a in state["assignments"] if a.get("status") == "reserved"]
    if len(active) >= policy["max_parallel"]:
        raise ValueError("maximum parallel assignments reached")
    if any(a["task_id"] == task_id for a in active):
        raise ValueError("task already reserved")
    snap = summary(root, _running_iteration(records))
    if cost > snap["remaining_total_usd"] or cost > snap["remaining_iteration_usd"]:
        raise ValueError("budget exhausted; assignment escalated for author review")
    iteration = task_id if task_id.startswith("I-") else _running_iteration(records)
    entry = {"id": "D-%s-%04d" % (datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S"),
                                 len(state["assignments"])+1),
         "task_id": task_id, "iteration": iteration, "status": "reserved",
         "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "tier": tier,
             "model": model, "reviewer_model": reviewer,
             "escalation_models": [policy["models"][tier_name]
                 for tier_name in ("small", "medium", "large")
                 if ("small", "medium", "large").index(tier_name) > ("small", "medium", "large").index(tier)],
             "reserved_cost_usd": cost,
         "estimated_input_tokens": policy["estimated_input_tokens"], "max_output_tokens": policy["max_output_tokens"],
             "attempts": []}
    state["assignments"].append(entry)
    _save_state(state, root)
    return {"status": "assigned", "assignment": entry, "packet": packet, "resources": summary(root)}


def record_attempt(assignment_id, *, status, input_tokens=0, output_tokens=0, actual_cost_usd=None,
                   result=None, error=None, root=None):
    """Persist a host LLM attempt and its measured usage, including failures."""
    if status not in ("completed", "failed", "cancelled"):
        raise ValueError("attempt status must be completed, failed or cancelled")
    if status == "cancelled" and (not isinstance(error, str) or not error.strip()):
        raise ValueError("cancellation requires a reason in error")
    for value, name in ((input_tokens, "input_tokens"), (output_tokens, "output_tokens")):
        if type(value) is not int or value < 0:
            raise ValueError(name + " must be a nonnegative integer")
    if actual_cost_usd is not None and (not isinstance(actual_cost_usd, (int, float)) or
                                         not math.isfinite(actual_cost_usd) or actual_cost_usd < 0):
        raise ValueError("actual cost must be finite and nonnegative")
    with R.writer_lock(root):
        state = _load_state(root)
        row = next((x for x in state["assignments"] if x["id"] == assignment_id), None)
        if row is None:
            raise ValueError("unknown assignment: " + assignment_id)
        if row.get("status") != "reserved":
            raise ValueError("assignment is already settled; use retry() for another attempt")
        attempt = {"model": row["model"], "status": status, "input_tokens": input_tokens, "output_tokens": output_tokens,
                   "actual_cost_usd": actual_cost_usd,
                   "estimated_cost_usd": row.get("reserved_cost_usd", 0) if actual_cost_usd is None else 0,
                   "result": result, "error": error,
                   "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
        row["attempts"].append(attempt)
        row["status"] = status
        row["reserved_cost_usd"] = 0
        _save_state(state, root)
    return {"assignment": row, "resources": summary(root)}


def retry(assignment_id, root=None):
    """Reserve another bounded attempt after a failed execution."""
    with R.writer_lock(root):
        policy = _policy(root)
        state = _load_state(root)
        row = next((x for x in state["assignments"] if x["id"] == assignment_id), None)
        if row is None or row.get("status") != "failed":
            raise ValueError("only a failed assignment can be retried")
        packet, records, sensitive = _eligible(row["task_id"], policy, root)
        if sensitive:
            raise ValueError("task now requires author review")
        if row.get("iteration") != _running_iteration(records):
            raise ValueError("iteration changed, request a new assignment")
        active = sum(x.get("status") == "reserved" for x in state["assignments"])
        if active >= policy["max_parallel"]:
            raise ValueError("maximum parallel assignments reached")
        if "tier" not in row:
            raise ValueError("panel attempts are managed by panel review")
        if any(a["task_id"] == row["task_id"] and a["status"] == "reserved" for a in state["assignments"]):
            raise ValueError("task already reserved")
        tiers = ("small", "medium", "large")
        if row["tier"] == "large":
            raise ValueError("escalate to the author after the large tier")
        tier = tiers[tiers.index(row["tier"]) + 1]
        model = policy["models"][tier]
        reviewer = next((m for m in policy["models"].values() if m != model), None)
        if not reviewer:
            raise ValueError("no independent reviewer")
        row.update(model=model, reviewer_model=reviewer, tier=tier,
                   escalation_models=[policy["models"][t] for t in tiers[tiers.index(tier)+1:]])
        cost = _estimate(policy, tier)
        snap = summary(root, row.get("iteration"))
        if cost > snap["remaining_total_usd"] or cost > snap["remaining_iteration_usd"]:
            raise ValueError("budget exhausted; retry escalated for author review")
        row["status"] = "reserved"
        row["reserved_cost_usd"] = cost
        row["attempt_number"] = len(row.get("attempts", [])) + 1
        row["retry_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        _save_state(state, root)
    return {"assignment": row, "packet": packet, "resources": summary(root)}


def consume_panel_receipt(receipt, root=None):
    """Import panel attempts into cost accounting without changing the receipt."""
    if not isinstance(receipt, dict) or receipt.get("schema") != "researchgraph-panel-receipt/1":
        raise ValueError("expected a researchgraph-panel-receipt/1 dictionary")
    with R.writer_lock(root):
        state = _load_state(root)
        fingerprint = receipt.get("created_at")
        if not isinstance(fingerprint, str) or not fingerprint:
            raise ValueError("missing panel receipt timestamp")
        if fingerprint in state["receipts"]:
            raise ValueError("panel receipt already accounted")
        imported = 0
        for attempt in receipt.get("attempts", []):
            if attempt.get("status") not in ("completed", "failed"):
                continue
            cost = attempt.get("cost")
            if type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
                raise ValueError("panel import requires priced attempts")
            if any(type(attempt.get(k)) is not int or attempt[k] < 0 for k in ("input_tokens", "output_tokens")):
                raise ValueError("invalid panel token usage")
            state["assignments"].append({"id": "panel-" + str(len(state["assignments"])+1),
            "task_id": "panel", "iteration": _running_iteration(R.load_all()), "status": attempt["status"],
            "attempts": [{"status": attempt["status"], "input_tokens": attempt.get("input_tokens", 0),
                "output_tokens": attempt.get("output_tokens", 0), "actual_cost_usd": attempt.get("cost"),
                "estimated_cost_usd": attempt.get("cost"), "result": attempt.get("text"),
                "error": attempt.get("error"), "recorded_at": receipt.get("created_at")}],
            "reserved_cost_usd": 0})
            imported += 1
        if fingerprint:
            state["receipts"].append(fingerprint)
        _save_state(state, root)
    return {"imported_attempts": imported, "resources": summary(root)}
