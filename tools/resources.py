"""Resource-aware experiment runner. All state is local."""
import argparse
from contextlib import ExitStack, closing, nullcontext
import json
import math
import os
import signal
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import time
import uuid

if __package__:
    from . import resource_limits as backend, resource_monitor as monitor, resource_policy as policy
else:
    import resource_limits as backend
    import resource_monitor as monitor
    import resource_policy as policy

ROOT = Path(__file__).resolve().parents[1]
# A clean interpreter blocks until the supervisor has installed containment.
GATE = """import sys, subprocess
if sys.stdin.buffer.read(1) != b'1':
    sys.exit(125)
sys.exit(subprocess.call(sys.argv[1:], stdin=subprocess.DEVNULL))
"""


def status(root, cfg, reserve=False):
    with policy.ledger() as db:
        pids = [r[0] for r in db.execute("SELECT pid FROM jobs WHERE project=?", (str(root.resolve()),))]
    sampled_at = time.monotonic()
    host = monitor.sample(root, pids)
    host["sampled_at"] = sampled_at
    with policy.ledger() as db:
        plan = policy.decide(db, root, cfg, host, reserve)
    return dict(host, **plan, profile=cfg["profile"], enforcement=cfg["execution"]["enforcement"],
                configured=policy.path(root).exists())


def _append_sample(file, data):
    if file.exists() and file.stat().st_size > 5_000_000:
        file.replace(file.with_suffix(".previous.jsonl"))
    line = json.dumps({k: v for k, v in data.items() if k != "token"}).encode() + b"\n"
    with file.open("ab", buffering=0) as stream:
        offset = stream.tell()
        try:
            if stream.write(line) != len(line):
                raise OSError("incomplete sample")
        except OSError:
            stream.truncate(offset)
            raise


def telemetry(root, cfg, data):
    """Serialize rotation and cooldown across runners without locking the host ledger."""
    try:
        folder = policy.path(root).parent
        folder.mkdir(exist_ok=True)
        notify = cfg["notifications"]
        stamp = folder / "resource-alert"
        script = root / ".agents/skills/lab-research/scripts/notify.py"
        with closing(sqlite3.connect(folder / "resource-telemetry.sqlite", timeout=.25)) as lock:
            lock.execute("BEGIN IMMEDIATE")
            _append_sample(folder / "telemetry.jsonl", data)
            if (not notify["enabled"] or data["decision"] != "HOLD" or not script.exists()
                    or os.getenv("LAB_RESEARCH_NOTIFY_MUTE", "").lower() in {"1", "true", "yes", "on"}
                    or (stamp.exists() and time.time()-stamp.stat().st_mtime < notify["cooldown_sec"])):
                return
            stamp.touch()
        state = folder / ("resource-event-" + uuid.uuid4().hex + ".json")
        try:
            subprocess.run([sys.executable, str(script), "New research jobs on hold for " + data["reason"]],
                           env=dict(os.environ, LAB_RESEARCH_NOTIFY_STATE=str(state)),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        finally:
            state.unlink(missing_ok=True)
    except (OSError, sqlite3.Error, subprocess.TimeoutExpired):
        # Logs and speech are optional. A full volume must not alter a result.
        return


TAIL_BYTES = 64 * 1024


class _Tail:
    """Drain a pipe continuously with fixed memory, including binary or malformed output."""
    def __init__(self, stream):
        self.data = bytearray()
        self.truncated = False
        self.reader = threading.Thread(target=self._drain, args=(stream,), daemon=True)
        self.reader.start()

    def _drain(self, stream):
        try:
            with stream:
                while block := os.read(stream.fileno(), TAIL_BYTES):
                    self.data.extend(block)
                    if len(self.data) > TAIL_BYTES:
                        del self.data[:-TAIL_BYTES]
                        self.truncated = True
        except OSError:
            self.truncated = True

    def finish(self, text):
        self.reader.join(2)
        if self.reader.is_alive():
            self.truncated = True
        data = bytes(self.data)
        if self.truncated:
            data = b"[earlier output truncated]\n" + data
        return data.decode(errors="replace").replace("\r\n", "\n") if text else data


def _observe(root, cfg, token, stop, errors):
    """Never put sampling, speech, or SQLite waits on the deadline path."""
    while not stop.wait(min(20, cfg["cpu"]["sample_interval_sec"])):
        try:
            with policy.ledger() as db:
                if not db.execute("UPDATE jobs SET beat=? WHERE id=?", (time.time(), token)).rowcount:
                    raise ValueError("lost resource reservation")
        except (sqlite3.Error, OSError, ValueError) as exc:
            if not stop.is_set():
                errors.append(exc)
            return
        try:
            current = status(root, cfg)
            if current["reason"] == "project budget":
                current.update(decision="FULL", reason=None)
            if not stop.is_set():
                telemetry(root, cfg, current)
        except (sqlite3.Error, OSError, ValueError):
            continue


def _wait(proc, argv, timeout, started, errors):
    deadline = None if timeout is None else started + timeout
    while True:
        if errors:
            raise errors[0]
        remaining = None if deadline is None else deadline - time.monotonic()
        if remaining is not None and remaining <= 0:
            raise subprocess.TimeoutExpired(argv, timeout)
        try:
            proc.wait(timeout=.25 if remaining is None else min(remaining, .25))
        except subprocess.TimeoutExpired:
            continue
        if deadline is not None and time.monotonic() > deadline:
            raise subprocess.TimeoutExpired(argv, timeout)
        if errors:
            raise errors[0]
        return


def _stop(proc):
    if os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif proc.poll() is None:
        proc.kill()
    proc.wait()


def supervised(argv, *, cwd=None, env=None, timeout=None, capture_output=False, text=False,
               root=None, cfg=None, plan=None, receipt=None, before_start=None):
    """Apply cleanup even to soft runs. Ship the command past the gate only after binding."""
    hard = plan and plan["enforcement"] == "hard"
    if hard:
        guard = backend.backend()(plan["cpu_per_worker"], plan["bytes_per_worker"], plan["cores"])
    elif os.name == "nt":
        guard = backend.windows()
    else:
        guard = nullcontext(None)
    pipe = subprocess.PIPE if capture_output else None
    gated = bool(plan) or os.name == "nt"
    cmd = [sys.executable, "-I", "-S", "-c", GATE, *argv] if gated else argv
    tails = []
    errors = []
    stop = threading.Event()
    observer = None
    try:
        with ExitStack() as cleanup:
            attach = cleanup.enter_context(guard)
            started = time.monotonic()
            proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=pipe, stderr=pipe,
                                    start_new_session=os.name == "posix",
                                    stdin=subprocess.PIPE if gated else subprocess.DEVNULL)
            try:
                if capture_output:
                    tails = [_Tail(proc.stdout), _Tail(proc.stderr)]
                if attach:
                    attach(proc)
                if receipt is not None and plan:
                    receipt["backend"] = backend.backend().__name__ if hard else (
                        "soft-windows" if os.name == "nt" else "soft-posix")
                group = getattr(attach, "group_path", None)
                if plan:
                    policy.bind(plan["token"], proc.pid, group)
                    plan["clean"] = False
                    observer = threading.Thread(target=_observe, daemon=True,
                                                args=(root, cfg, plan["token"], stop, errors))
                    observer.start()
                if gated:
                    if before_start is not None:
                        before_start()
                    started = time.monotonic()
                    proc.stdin.write(b"1")
                    proc.stdin.close()
                _wait(proc, argv, timeout, started, errors)
                memory_limit_hit = hasattr(attach, "memory_limit_hit") and attach.memory_limit_hit()
                if receipt is not None and hard:
                    receipt["memory_limit_hit"] = memory_limit_hit
            finally:
                stop.set()
                _stop(proc)
                if proc.stdin and not proc.stdin.closed:
                    proc.stdin.close()
                cleanup.close()
                if plan:
                    plan["clean"] = True
    finally:
        values = [tail.finish(text) for tail in tails]
        if observer and observer.ident is not None:
            observer.join(.25)
    returncode = 125 if memory_limit_hit and proc.returncode == 0 else proc.returncode
    result = subprocess.CompletedProcess(argv, returncode, *values)
    result.memory_limit_hit = memory_limit_hit
    result.output_truncated = any(tail.truncated for tail in tails)
    return result


def experiment(root, argv, *, timeout=None, cwd=None, env=None, capture_output=False, text=False,
               wait=0, receipt=None, declared_threads=None):
    root = Path(root)
    end = time.monotonic() + wait if wait else None

    def check_deadline():
        if end is not None and time.monotonic() >= end:
            if receipt is not None:
                receipt.update(decision="HOLD", reason="admission deadline")
            raise ValueError("HOLD: admission deadline")

    while True:
        check_deadline()
        cfg = policy.read(root)
        plan = status(root, cfg, True)
        if receipt is not None:
            receipt.update({k: plan[k] for k in ("decision", "reason", "cpu_per_worker",
                                                   "bytes_per_worker", "enforcement")})
        if plan["decision"] == "RUN":
            break
        telemetry(root, cfg, plan)
        if end is None:
            raise ValueError("HOLD: " + plan["reason"])
        remaining = max(0, end - time.monotonic())
        time.sleep(min(remaining, cfg["cpu"]["sample_interval_sec"]))
    try:
        # A contended ledger or a slow sample can return a late reservation.
        check_deadline()
        telemetry(root, cfg, plan)
        child_env = dict(os.environ if env is None else env)
        keys = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")
        threads = {key: str(max(1, math.floor(plan["cpu_per_worker"]))) for key in keys}
        for key in keys:
            if declared_threads and key in declared_threads and declared_threads[key] != threads[key]:
                raise ValueError("thread conflict: " + key)
        child_env.update(threads)
        if receipt is not None:
            receipt.update(effective_threads=threads, backend="unavailable")
        check_deadline()
        result = supervised(argv, cwd=cwd, env=child_env, timeout=timeout, capture_output=capture_output,
                            text=text, root=root, cfg=cfg, plan=plan, receipt=receipt, before_start=check_deadline)
        telemetry(root, cfg, dict(decision="EXIT", timestamp=time.time(), returncode=result.returncode,
                                  output_truncated=result.output_truncated))
        return result
    finally:
        policy.release(plan["token"], confirmed=plan.get("clean", True))


def reproduce(root, argv, **kwargs):
    if __package__:
        from . import resource_receipt
    else:
        import resource_receipt
    return resource_receipt.reproduce(root, argv, **kwargs)


class ResourceParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main(argv, root=ROOT):
    parser = ResourceParser(prog="research.py resources")
    parser.add_argument("--json", action="store_true")
    sub = parser.add_subparsers(dest="action")
    for action in ("status", "watch", "profile", "set", "doctor", "host", "run"):
        p = sub.add_parser(action)
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        if action == "profile":
            p.add_argument("name", choices=policy.PROFILES)
        if action in ("set", "host"):
            p.add_argument("--cpu")
            p.add_argument("--ram")
        if action == "host":
            p.add_argument("--reset", action="store_true")
        if action == "set":
            p.add_argument("--workers")
            p.add_argument("--enforcement", choices=("hard", "soft"))
            p.add_argument("--adaptive", action=argparse.BooleanOptionalAction)
            p.add_argument("--notify", action=argparse.BooleanOptionalAction)
        if action == "run":
            p.add_argument("--wait", type=float, default=0)
            p.add_argument("--timeout", type=float)
            p.add_argument("cmd", nargs=argparse.REMAINDER)
    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        if "--json" in argv:
            print(json.dumps({"error": str(exc)}))
        else:
            print(str(exc), file=sys.stderr)
        return 2
    try:
        action = args.action
        if action == "run":
            cmd = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
            if not cmd or not 0 <= args.wait < math.inf or (args.timeout is not None and not 0 < args.timeout < math.inf):
                raise ValueError("expected finite durations and a command after --")
            result = experiment(root, cmd, timeout=args.timeout, wait=args.wait,
                                capture_output=args.json, text=args.json)
            if args.json:
                print(json.dumps(dict(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr,
                                      output_truncated=getattr(result, "output_truncated", False))))
            return result.returncode
        cfg = policy.profile(args.name) if action == "profile" else policy.read(root)
        if action == "host" and args.reset:
            if args.cpu is not None or args.ram is not None:
                raise ValueError("--reset cannot be combined with limits")
            policy.reset_host()
        elif action == "host":
            if args.cpu is None or args.ram is None:
                raise ValueError("specify both --cpu and --ram or use --reset")
            host = monitor.sample(root)
            policy.amount(args.cpu, host["cores"])
            policy.amount(args.ram, host["ram_total"], True)
            with policy.ledger() as db:
                db.execute("DELETE FROM budget")
                db.execute("INSERT INTO budget VALUES (?,?)", (args.cpu, args.ram))
        if action == "set":
            cfg["profile"] = "custom"
            for section, key, value in (("cpu", "limit", args.cpu), ("memory", "limit", args.ram),
                                        ("execution", "enforcement", args.enforcement),
                                        ("execution", "adaptive", args.adaptive),
                                        ("notifications", "enabled", args.notify)):
                if value is not None:
                    cfg[section][key] = value
            if args.workers is not None:
                cfg["execution"]["max_workers"] = "auto" if args.workers == "auto" else int(args.workers)
        if action in ("set", "profile"):
            policy.limits(cfg, monitor.sample(root))
            target = policy.path(root)
            target.parent.mkdir(exist_ok=True)
            tmp = target.with_suffix("." + uuid.uuid4().hex)
            tmp.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
            tmp.replace(target)
        while True:
            if action == "watch":
                cfg = policy.read(root)
            data = status(root, cfg)
            data["host_configured"] = policy.host_configured()
            if action == "doctor":
                with backend.backend()(data["cpu_per_worker"], data["bytes_per_worker"], data["cores"]) as attach:
                    with subprocess.Popen([sys.executable, "-I", "-S", "-c", "import sys;sys.stdin.read()"],
                                          stdin=subprocess.PIPE) as probe:
                        attach(probe)
                        probe.communicate(timeout=5)
                        if probe.returncode:
                            raise ValueError("probe failed")
                data["hard_backend"] = backend.backend().__name__
            if args.json:
                print(json.dumps(data), flush=True)
            else:
                print(" | ".join(f"{k}={v}" for k, v in data.items()), flush=True)
            if action != "watch":
                return 0
            telemetry(root, cfg, data)
            time.sleep(cfg["cpu"]["sample_interval_sec"])
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}))
        else:
            print(str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
