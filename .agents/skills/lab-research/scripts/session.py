#!/usr/bin/env python3
"""Persist and resume a timed research goal in the current checkout."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys

STATE = ".researchgraph/session.json"
SCHEMA = "lab-research-session/1"


def utc(value=None):
    if value is None:
        return datetime.now(timezone.utc)
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("time must include a UTC offset")
    return dt.astimezone(timezone.utc)


def revision(root):
    """Use agentflow's checkout-local input fingerprint without requiring goal tools."""
    tools = root / "tools"
    if tools.is_dir():
        sys.path.insert(0, str(tools))
        try:
            import agentflow
            old = agentflow.R.ROOT
            agentflow.R.ROOT = str(root)
            try:
                return agentflow._revision()
            finally:
                agentflow.R.ROOT = old
        except (ImportError, AttributeError):
            pass
        finally:
            if sys.path[0] == str(tools):
                sys.path.pop(0)
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file() and ".researchgraph" not in p.parts and ".git" not in p.parts):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def load(root):
    path = root / STATE
    if not path.exists():
        return {"schema": SCHEMA, "goal": None}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA:
        raise ValueError("unsupported session checkpoint schema")
    return data


def save(root, data):
    path = root / STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def start(root, goal, task, minutes, next_action, now=None):
    if not goal.strip() or not task.strip() or not next_action.strip() or minutes <= 0:
        raise ValueError("goal, task and next action are required; minutes must be positive")
    started = utc(now)
    end = started + timedelta(minutes=minutes)
    value = {"goal": goal, "task": task, "started_utc": started.isoformat().replace("+00:00", "Z"),
             "deadline_utc": end.isoformat().replace("+00:00", "Z"), "minutes": minutes,
             "revision": revision(root), "next_action": next_action, "status": "active",
             "goal_tools": "local checkpoint only, host goal managed separately"}
    data = load(root)
    if data.get("goal") and started < utc(data["goal"]["deadline_utc"]):
        raise ValueError("active checkpoint exists, use resume to keep its deadline")
    data["goal"] = value
    save(root, data)
    return report(root, started)


def record(root, next_action, now=None):
    data = load(root)
    if not data.get("goal"):
        raise ValueError("no timed goal checkpoint exists")
    data["goal"]["next_action"] = next_action
    data["goal"]["updated_utc"] = utc(now).isoformat().replace("+00:00", "Z")
    save(root, data)
    return report(root, utc(now))


def report(root, now=None):
    goal = load(root).get("goal")
    if not goal:
        raise ValueError("no timed goal checkpoint exists")
    current = utc(now)
    stale = revision(root) != goal["revision"]
    deadline = utc(goal["deadline_utc"])
    remaining = max(0, int((deadline - current).total_seconds()))
    expired = current >= deadline
    return {**goal, "status": "expired" if expired else "active",
            "remaining_seconds": remaining, "stale_inputs": stale,
            "expired": expired, "action": "handoff" if expired else ("recheck inputs" if stale else "resume")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("start", "resume", "record"))
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--goal")
    parser.add_argument("--task")
    parser.add_argument("--minutes", type=int)
    parser.add_argument("--next")
    parser.add_argument("--now", help="ISO-8601 timestamp for deterministic recovery")
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            if args.minutes is None:
                raise ValueError("--minutes is required")
            result = start(args.root.resolve(), args.goal or "", args.task or "", args.minutes, args.next or "", args.now)
        elif args.command == "record":
            if not args.next:
                raise ValueError("--next is required")
            result = record(args.root.resolve(), args.next, args.now)
        else:
            result = report(args.root.resolve(), args.now)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
