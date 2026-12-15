"""Opt-in real hard limits and two-project endurance check. No study inputs."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import resource_policy as policy, resources  # noqa: E402

LOAD = """
import sys, time, json, os
start = time.monotonic()
stop = start + float(sys.argv[1])
while time.monotonic() < stop:
    if time.monotonic() - start > 30:
        time.sleep(.5)
print(json.dumps([os.getpid(), time.process_time(), time.monotonic()-start]))
"""

PAIR = """
import json, sys, subprocess
workers = [subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2]],
                            stdout=subprocess.PIPE) for _ in range(2)]
results = [json.loads(p.communicate()[0]) for p in workers]
if any(p.returncode for p in workers):
    sys.exit(1)
print(json.dumps(results))
"""


def worker(folder, seconds):
    result = resources.experiment(Path(folder), [sys.executable, "-c", PAIR, LOAD, str(seconds)],
                                  timeout=seconds+90, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr)
    print(result.stdout.strip())


def check_memory(projects):
    # A separate group must survive while the first one exceeds its limit.
    ready = projects[1] / "ready"
    done = projects[1] / "done"
    sentinel = """import time, pathlib
pathlib.Path('ready').touch()
while not pathlib.Path('done').exists():
    time.sleep(.1)
print('alive')
"""
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        sibling = pool.submit(resources.experiment, projects[1], [sys.executable, "-c", sentinel],
                              cwd=projects[1], timeout=90, capture_output=True, text=True)
        try:
            end = time.monotonic() + 45
            while not ready.exists():
                if sibling.done() or time.monotonic() > end:
                    raise RuntimeError("sibling did not start")
                time.sleep(.1)
            memory = resources.reproduce(projects[0], [sys.executable, "-c", "a=bytearray(240*1024**2)"],
                                         timeout=30, capture_output=True, text=True)
            if not memory.returncode or memory.resources["outcome"] not in ("memory_failure", "memory_limit"):
                raise RuntimeError("expected memory denial: " + str(memory.resources))
            if sys.platform.startswith("linux") and not memory.resources.get("memory_limit_hit"):
                raise RuntimeError("no cgroup OOM event")
        finally:
            done.touch()
        survivor = sibling.result()
        if survivor.returncode or survivor.stdout.strip() != "alive":
            raise RuntimeError("sibling failed")
    return memory


def check(seconds):
    if seconds < 30:
        raise ValueError("use at least 30 seconds")
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        os.environ["RESEARCHGRAPH_HOME"] = str(base / "shared")
        cfg = policy.profile("balanced")
        cfg["execution"].update(adaptive=False, max_workers=1)
        cfg["cpu"].update(limit="0.5", sample_interval_sec=10)
        cfg["memory"]["limit"] = "192MB"
        projects = [base / name for name in ("Łódź", "Study B", "Third")]
        for root in projects:
            policy.path(root).parent.mkdir(parents=True)
            policy.path(root).write_text(json.dumps(cfg), encoding="utf-8")
        with policy.ledger() as db:
            db.execute("INSERT INTO budget (cpu,ram) VALUES ('1','384MB')")
        started = time.monotonic()
        checks = 0
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(subprocess.run, [sys.executable, __file__, "--worker", str(root),
                                "--seconds", str(seconds)], capture_output=True, text=True,
                                timeout=seconds+150) for root in projects[:2]]
            while not any(job.done() for job in jobs):
                with policy.ledger() as db:
                    count = db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
                    if count == 2:
                        plan = policy.decide(db, projects[2], cfg,
                                             dict(cores=2, ram_total=1024**3), True)
                        if plan["decision"] != "HOLD" or plan["reason"] != "host budget":
                            raise RuntimeError(plan)
                        checks += 1
                    elif checks and time.monotonic() - started < seconds - 2:
                        raise RuntimeError("reservation disappeared early")
                time.sleep(2)
            results = []
            for job in jobs:
                proc = job.result()
                if proc.returncode:
                    raise RuntimeError(proc.stderr)
                results.append(json.loads(proc.stdout))
        if not checks:
            raise RuntimeError("no concurrent reservations observed")
        cpu = [sum(row[1] for row in pair) for pair in results]
        if any(value > 18 or value <= 0 for value in cpu):
            raise RuntimeError(f"30s burn, half a core plus 20% tolerance: {cpu}")
        if any(row[2] < seconds for pair in results for row in pair):
            raise RuntimeError("short run")
        memory = check_memory(projects)
        with policy.ledger() as db:
            if db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]:
                raise RuntimeError("unreleased jobs")
        samples = [json.loads(line) for root in projects[:2] for line in
                   (policy.path(root).parent/"telemetry.jsonl").read_text(encoding="utf-8").splitlines()]
        print(json.dumps(dict(system=platform.system(), duration=time.monotonic()-started,
                              cpu_seconds=cpu, checks=checks, workers=results,
                              peak_sampled_rss=max((s.get("lab_rss") or 0 for s in samples), default=0) or None,
                              memory_exit=memory.returncode, memory_outcome=memory.resources["outcome"],
                              sibling="survived", remaining_leases=0)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=3600)
    parser.add_argument("--worker")
    args = parser.parse_args()
    if args.worker:
        worker(args.worker, args.seconds)
    else:
        check(args.seconds)
