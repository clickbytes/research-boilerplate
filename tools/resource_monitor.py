"""Host samples and optional process-tree accounting."""
import ctypes as c
import os
from pathlib import Path
import shutil
import sys
import time

try:
    import psutil
except ImportError:
    psutil = None


def native():
    if sys.platform.startswith("linux"):
        ticks = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
        mem = {line.split(":")[0]: int(line.split()[1]) * 1024
               for line in Path("/proc/meminfo").read_text().splitlines()}
        return sum(ticks), sum(ticks[3:5]), mem["MemTotal"], mem["MemAvailable"]
    if os.name == "nt":
        k = c.windll.kernel32
        idle, kernel, user = (c.c_ulonglong() for _ in range(3))
        mem = (c.c_ulonglong * 8)(64)
        if not k.GetSystemTimes(c.byref(idle), c.byref(kernel), c.byref(user)) or not k.GlobalMemoryStatusEx(mem):
            raise c.WinError()
        return kernel.value + user.value, idle.value, mem[1], mem[2]
    raise ValueError("install psutil for this platform")


def tree(pids):
    result = {}
    if psutil:
        for pid in pids:
            try:
                root = psutil.Process(pid)
                for proc in root.children(recursive=True):
                    t = proc.cpu_times()
                    result[(proc.pid, proc.create_time())] = (t.user + t.system, proc.memory_info().rss)
            except psutil.Error:
                continue
    return result


def container_limits(cores, total, available, group=Path("/sys/fs/cgroup")):
    """Apply visible v2 ancestor ceilings and remaining memory headroom."""
    try:
        relative = next(x[3:] for x in Path("/proc/self/cgroup").read_text().splitlines()
                        if x.startswith("0::"))
        parts = Path(relative.lstrip("/")).parts
        if ".." in parts:
            parts = ()
    except (OSError, StopIteration):
        parts = ()
    for depth in range(len(parts) + 1):
        folder = group.joinpath(*parts[:depth])
        try:
            quota, period = (folder / "cpu.max").read_text().split()
            if quota != "max":
                cores = min(cores, int(quota) / int(period))
        except (OSError, ValueError, ZeroDivisionError):
            pass
        try:
            ceiling = int((folder / "memory.max").read_text())
            total = min(ceiling, total)
            available = min(available, max(0, ceiling - int((folder / "memory.current").read_text())))
        except (OSError, ValueError):
            pass
    return cores, total, min(available, total)


def sample(root, pids=()):
    cores = os.cpu_count() or 1
    start = time.monotonic()
    before = tree(pids)
    if psutil:
        percent = psutil.cpu_percent(interval=.15)
        info = psutil.virtual_memory()
        total, available = info.total, info.available
    else:
        t, i, _, _ = native()
        time.sleep(.15)
        t2, i2, total, available = native()
        percent = 100 * (1 - (i2 - i) / max(1, t2 - t))
    if sys.platform.startswith("linux"):
        if hasattr(os, "sched_getaffinity"):
            cores = min(cores, len(os.sched_getaffinity(0)))
        cores, total, available = container_limits(cores, total, available)
    after = tree(pids)
    elapsed = time.monotonic() - start
    delta = sum(max(0, v[0] - before[k][0]) for k, v in after.items() if k in before)
    return dict(cores=cores, sampled_at=start, cpu_percent=round(percent, 2), ram_total=total, ram_available=available,
                disk_free=shutil.disk_usage(root).free, processes=len(after) if psutil else None,
                lab_cpu_percent=round(100 * delta / elapsed / cores, 2) if psutil else None,
                lab_rss=sum(v[1] for v in after.values()) if psutil else None, timestamp=time.time())
