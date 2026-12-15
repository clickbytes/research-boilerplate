"""Per-project settings and atomic per-user host reservations."""
from contextlib import closing, contextmanager
import ctypes
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
import uuid

PROFILES = {"quiet": (15, 20), "desktop": (35, 40), "balanced": (60, 60),
            "night": (90, 80), "server": (85, 85)}


def profile(name):
    cpu, ram = PROFILES[name]
    return {"profile": name, "cpu": {"limit": f"{cpu}%", "reserve": "5%", "sample_interval_sec": 3},
            "memory": {"limit": f"{ram}%", "reserve": "5%"},
            "execution": {"max_workers": "auto", "adaptive": True, "enforcement": "hard"},
            "notifications": {"enabled": False, "cooldown_sec": 300}}


def path(root):
    return Path(root) / ".researchgraph" / "resources.json"


def read(root):
    if not path(root).exists():
        return profile("balanced")
    raw = json.loads(path(root).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("expected resources object")
    name = raw.get("profile", "custom")
    if name not in (*PROFILES, "custom"):
        raise ValueError("unknown resource profile")
    cfg = profile("balanced" if name == "custom" else name)
    for key in raw.keys() - {"profile"}:
        if key not in cfg or not isinstance(raw[key], dict) or raw[key].keys() - cfg[key].keys():
            raise ValueError("invalid resource section " + key)
        cfg[key].update(raw[key])
    cfg["profile"] = name
    return cfg


def amount(value, total, memory=False, reserve=False):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(%|[KMGT]I?B)?", str(value).upper())
    if not match:
        raise ValueError(f"invalid resource amount {value}")
    num, unit = float(match[1]), match[2]
    if unit == "%":
        num = total * num / 100
    elif unit and memory:
        num *= 1024 ** ("KMGT".index(unit[0]) + 1)
    elif unit or memory and not num.is_integer():
        raise ValueError("use CPU cores or memory bytes")
    if not 0 <= num <= total or (not reserve and num < (1 if memory else .0001)):
        raise ValueError(f"amount outside capacity: {value}")
    return int(num) if memory else num


def limits(cfg, host):
    execution, notify = cfg["execution"], cfg["notifications"]
    if execution["enforcement"] not in ("soft", "hard") or type(execution["adaptive"]) is not bool:
        raise ValueError("invalid execution policy")
    if type(notify["enabled"]) is not bool:
        raise ValueError("invalid notification policy")
    for v in (notify["cooldown_sec"], cfg["cpu"]["sample_interval_sec"]):
        if type(v) not in (int, float) or not .1 <= v <= 86400:
            raise ValueError("invalid sample interval or cooldown")
    cpu, ram = host["cores"], host["ram_total"]
    cap = min(amount(cfg["cpu"]["limit"], cpu), cpu - amount(cfg["cpu"]["reserve"], cpu, reserve=True))
    mem = min(amount(cfg["memory"]["limit"], ram, True),
              ram - amount(cfg["memory"]["reserve"], ram, True, True))
    n = execution["max_workers"]
    if n == "auto":
        n = max(1, min(4, int(cap), mem // (512 * 1024**2)))
    if type(n) is not int or n < 1 or cap <= 0 or mem < n:
        raise ValueError("invalid worker count or empty budget")
    return cap, mem, n


def _identity(pid):
    """Return a creation stamp, None for confirmed exit, or '?' if inaccessible."""
    if os.name == "nt":
        from ctypes import wintypes as w
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        kernel.OpenProcess.restype = w.HANDLE
        handle = kernel.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not handle:
            return None if ctypes.get_last_error() == 87 else "?"
        try:
            times = [ctypes.c_ulonglong() for _ in range(4)]
            if not kernel.GetProcessTimes(w.HANDLE(handle), *(ctypes.byref(t) for t in times)):
                return "?"
            return None if times[1].value else str(times[0].value)
        finally:
            kernel.CloseHandle(w.HANDLE(handle))
    if sys.platform.startswith("linux"):
        try:
            fields = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b") ", 1)[1].split()
            if fields[0] == b"Z":
                return None
            boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
            return boot + ":" + fields[19].decode("ascii")
        except (IndexError, OSError):
            pass
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except OSError:
        pass
    return "?"


def _gone(pid, stamp):
    current = _identity(pid)
    return current is None or (current != "?" and stamp not in (None, "?", current))


def _empty(child, stamp, group):
    if child is None:
        return True  # no gate released
    if group:
        try:
            return "populated 0" in (Path(group) / "cgroup.events").read_text().splitlines()
        except FileNotFoundError:
            if not Path(group).parent.is_dir():
                return False
        except OSError:
            return False
    if not _gone(child, stamp):
        return False
    if os.name == "posix":
        try:
            os.killpg(child, 0)
        except ProcessLookupError:
            return True
        except OSError:
            pass
        return False
    # Windows supervisors use a private kill-on-close Job Object.
    return True


def _reconcile(db):
    now = time.time()
    stale = db.execute(
        "SELECT id,pid,owner,child,child_stamp,cgroup,abandoned "
        "FROM jobs JOIN ownership USING(id) WHERE beat < ? OR beat > ? OR abandoned",
        (now - 90, now)).fetchall()
    for token, pid, owner, child, stamp, group, abandoned in stale:
        if (abandoned or _gone(pid, owner)) and _empty(child, stamp, group):
            db.execute("DELETE FROM jobs WHERE id=?", (token,))


def _folder():
    return Path(os.getenv("RESEARCHGRAPH_HOME", Path.home() / ".researchgraph"))


def _initialize(db, marker):
    # Commit the ledger identity before client transactions. A replacement
    # database must not silently erase the active budget or reservations.
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS ledger_id(value)")
    ident = db.execute("SELECT value FROM ledger_id").fetchone()
    if marker.exists():
        if not ident or ident[0] != marker.read_text(encoding="ascii"):
            raise ValueError("resource ledger replaced, inspect active jobs before recovery")
    else:
        if not ident:
            ident = (uuid.uuid4().hex,)
            db.execute("INSERT INTO ledger_id VALUES (?)", ident)
        marker.write_text(ident[0], encoding="ascii")
    db.execute("CREATE TABLE IF NOT EXISTS jobs(id PRIMARY KEY, project, pid, cpu, ram, beat, started)")
    db.execute("CREATE TABLE IF NOT EXISTS budget(cpu, ram)")
    db.execute("CREATE TABLE IF NOT EXISTS ownership("
               "id PRIMARY KEY,owner,child,child_stamp,cgroup,bound,abandoned DEFAULT 0)")
    db.execute("CREATE TRIGGER IF NOT EXISTS forget_owner AFTER DELETE ON jobs "
               "BEGIN DELETE FROM ownership WHERE id=old.id; END")
    db.commit()


@contextmanager
def ledger():
    folder = _folder()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "resources.sqlite"
    marker = folder / "resources.identity"
    if marker.exists() and not path.exists():
        raise ValueError("resource ledger missing, inspect active jobs before recovery")
    with closing(sqlite3.connect(path, timeout=10)) as db:
        _initialize(db, marker)
        db.execute("BEGIN IMMEDIATE")
        _reconcile(db)
        yield db
        db.commit()


def host_configured():
    if not any((_folder() / name).exists() for name in ("resources.sqlite", "resources.identity")):
        return False
    with ledger() as db:
        return db.execute("SELECT 1 FROM budget").fetchone() is not None


def reset_host():
    with ledger() as db:
        db.execute("DELETE FROM budget")


def bind(token, pid, group_path=None):
    """Record the gated child before allowing the experiment to start."""
    with ledger() as db:
        stamp = _identity(pid)
        if stamp is None:
            raise ValueError("resource gate exited before binding")
        updated = db.execute("UPDATE ownership SET child=?,child_stamp=?,cgroup=?,bound=? "
                             "WHERE id=? AND child IS NULL",
                             (pid, stamp, str(group_path) if group_path else None, time.monotonic(), token))
        if updated.rowcount != 1:
            raise ValueError("missing or already bound resource reservation")


def release(token, confirmed=True):
    with ledger() as db:
        if confirmed:
            db.execute("DELETE FROM jobs WHERE id=?", (token,))
        else:
            db.execute("UPDATE ownership SET abandoned=1 WHERE id=?", (token,))


def decide(db, root, cfg, host, reserve=False):
    cap, mem, n = limits(cfg, host)
    cpu, ram = cap / n, mem // n
    budget = db.execute("SELECT * FROM budget").fetchone() or ("100%", "100%")
    cores, total = host["cores"], host["ram_total"]
    hc, hm = amount(budget[0], cores), amount(budget[1], total, True)
    jobs = db.execute("SELECT project,cpu,ram,started,bound FROM jobs LEFT JOIN ownership USING(id)").fetchall()
    key = str(Path(root).resolve())
    own = [j for j in jobs if j[0] == key]
    reason = None
    if len(own) >= n or sum(j[1] for j in own) + cpu > cap + 1e-9 or sum(j[2] for j in own) + ram > mem:
        reason = "project budget"
    elif sum(j[1] for j in jobs) + cpu > hc + 1e-9 or sum(j[2] for j in jobs) + ram > hm:
        reason = "host budget"
    elif cfg["execution"]["adaptive"]:
        # A concurrent slot can be admitted after this sample started. Debit
        # pending launches until a fresh sample can include their consumption.
        sampled = host.get("sampled_at", time.monotonic())
        pending = [j for j in jobs if j[4] is None or j[4] + 1 >= sampled]
        free = min(cores * (1 - host["cpu_percent"] / 100) - sum(j[1] for j in pending),
                   cores - sum(j[1] for j in jobs))
        available = min(host["ram_available"] - sum(j[2] for j in pending),
                        total - sum(j[2] for j in jobs))
        if free + 1e-9 < cpu + amount(cfg["cpu"]["reserve"], cores, reserve=True):
            reason = "CPU headroom"
        elif available < ram + amount(cfg["memory"]["reserve"], total, True, True):
            reason = "RAM headroom"
    result = dict(decision="HOLD" if reason else "RUN", reason=reason, workers=len(own),
                  host_workers=len(jobs), host_budget=budget, max_workers=n, cpu_per_worker=cpu,
                  bytes_per_worker=ram, elapsed_seconds=[round(max(0, time.time()-j[3]), 1) for j in own])
    if reserve and not reason:
        token = uuid.uuid4().hex
        now = time.time()
        db.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?)", (token, key, os.getpid(), cpu, ram, now, now))
        db.execute("INSERT INTO ownership(id,owner) VALUES (?,?)", (token, _identity(os.getpid())))
        result["token"] = token
    return result
