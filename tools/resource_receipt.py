"""Resource provenance for verification. Expose only thread settings from env."""
import os
import re
import sqlite3
import subprocess

if __package__:
    from . import resource_policy as policy, resources
else:
    import resource_policy as policy
    import resources

THREAD_KEYS = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")


def _threads(env):
    return {key: env[key] for key in THREAD_KEYS if key in env}


def _outcome(proc, receipt):
    if receipt.get("memory_limit_hit"):
        return "memory_limit"
    if not proc.returncode:
        return "completed"
    # A Python allocation failure alone cannot identify the cause as a quota.
    stderr = proc.stderr or ""
    if isinstance(stderr, bytes):
        stderr = stderr.decode(errors="replace")
    if (re.search(r"^MemoryError(?:$|:)", stderr, re.MULTILINE)
            or (os.name == "nt" and proc.returncode in (0xC0000017, 0xC000012D))):
        return "memory_failure"
    return "command_failed"


def reproduce(root, argv, *, declared_env=None, **kwargs):
    """Attach the actual execution policy to both successes and failed attempts."""
    receipt = {"source": "unknown", "managed": None, "backend": None,
               "effective_threads": {}, "declared_threads": {}}
    try:
        # Windows environment names are case-insensitive. Reject conflicting
        # aliases before passing a potentially ambiguous environment block.
        declared = {}
        for name, value in (declared_env or {}).items():
            key = name.upper() if os.name == "nt" else name
            if key in THREAD_KEYS:
                if key in declared and value != declared[key]:
                    raise ValueError("thread conflict: " + key)
                declared[key] = value
        receipt["declared_threads"] = declared
        source = ("project" if policy.path(root).exists() else
                  "host" if policy.host_configured() else "unmanaged")
        receipt.update(source=source, managed=source != "unmanaged")
        if receipt["managed"]:
            proc = resources.experiment(root, argv, receipt=receipt, declared_threads=declared, **kwargs)
        else:
            env = kwargs.get("env")
            receipt.update(backend="unmanaged", effective_threads=_threads(os.environ if env is None else env))
            proc = resources.supervised(argv, **kwargs)
        outcome = _outcome(proc, receipt)
        if outcome == "memory_limit" and not proc.returncode:
            # A sibling may have been OOM-killed even if the group leader exited zero.
            proc.returncode = 125
    except subprocess.TimeoutExpired as exc:
        outcome = "timeout"
        proc = subprocess.CompletedProcess(argv, 124, "", "execution timeout after %s seconds" % exc.timeout)
    except (OSError, sqlite3.Error, ValueError, subprocess.SubprocessError) as exc:
        if receipt.get("decision") == "HOLD":
            outcome = "hold"
        elif str(exc).startswith("thread conflict:"):
            outcome = "thread_conflict"
        elif receipt.get("backend") == "unavailable":
            outcome = "backend_unavailable"
            receipt["effective_threads"] = {}
        else:
            outcome = "execution_error"
        proc = subprocess.CompletedProcess(argv, 125, "", str(exc))
    receipt.update(outcome=outcome, output_truncated=getattr(proc, "output_truncated", False))
    proc.resources = receipt
    return proc
