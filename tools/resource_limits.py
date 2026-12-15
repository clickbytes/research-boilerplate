"""OS containment for a gated experiment and its descendants."""
import ctypes as c
from contextlib import contextmanager
import os
from pathlib import Path
import sys
import time
import uuid


@contextmanager
def windows(cpu=None, memory=None, cores=None):
    from ctypes import wintypes as w
    kernel = c.WinDLL("kernel32", use_last_error=True)

    def call(name, result, types, *args):
        fn = getattr(kernel, name)
        fn.restype, fn.argtypes = result, types
        value = fn(*args)
        if not value:
            raise c.WinError(c.get_last_error())
        return value

    class Basic(c.Structure):
        _fields_ = [("times", c.c_longlong * 2), ("flags", w.DWORD),
                    ("working", c.c_size_t * 2), ("active", w.DWORD),
                    ("affinity", c.c_size_t), ("priority", w.DWORD), ("schedule", w.DWORD)]

    class Extended(c.Structure):
        _fields_ = [("basic", Basic), ("io", c.c_ulonglong * 6),
                    ("process", c.c_size_t), ("job", c.c_size_t), ("peak", c.c_size_t * 2)]

    job = call("CreateJobObjectW", w.HANDLE, [c.c_void_p, w.LPCWSTR], None, None)
    port = None
    try:
        limits = Extended()
        limits.basic.flags = 0x2000  # kill on close, including soft runs
        settings = [(9, limits)]
        if cpu is not None:
            limits.basic.flags |= 0x200
            limits.job = memory
            rate = int(cpu * 10000 / cores)
            if not 1 <= rate <= 10000 or limits.job != memory:
                raise ValueError("unrepresentable Job Object limit")
            settings.append((15, (w.DWORD * 2)(0x1 | 0x4, rate)))
            # Associate before attaching the first process. A worker can catch
            # an allocation failure and its parent can still exit successfully.
            port = call("CreateIoCompletionPort", w.HANDLE,
                        [w.HANDLE, w.HANDLE, c.c_size_t, w.DWORD], w.HANDLE(-1), None, 0, 1)
            settings.append((7, (w.HANDLE * 2)(1, port)))
        for kind, data in settings:
            call("SetInformationJobObject", w.BOOL, [w.HANDLE, c.c_int, c.c_void_p, w.DWORD],
                 job, kind, c.byref(data), c.sizeof(data))

        def attach(proc):
            call("AssignProcessToJobObject", w.BOOL, [w.HANDLE, w.HANDLE], job, int(proc._handle))

        def memory_limit_hit():
            get = kernel.GetQueuedCompletionStatus
            get.restype = w.BOOL
            get.argtypes = [w.HANDLE, c.POINTER(w.DWORD), c.POINTER(c.c_size_t),
                            c.POINTER(c.c_void_p), w.DWORD]
            message, key, process = w.DWORD(), c.c_size_t(), c.c_void_p()
            while get(port, c.byref(message), c.byref(key), c.byref(process), 0):
                if message.value == 10:  # JOB_OBJECT_MSG_JOB_MEMORY_LIMIT
                    return True
            if c.get_last_error() != 258:  # WAIT_TIMEOUT, queue drained
                raise c.WinError(c.get_last_error())
            return False

        if port:
            attach.memory_limit_hit = memory_limit_hit
        yield attach
    finally:
        try:
            call("CloseHandle", w.BOOL, [w.HANDLE], job)
        finally:
            if port:
                call("CloseHandle", w.BOOL, [w.HANDLE], port)


@contextmanager
def linux(cpu, memory, cores):
    base = os.getenv("RESEARCHGRAPH_CGROUP")
    if not base:
        raise ValueError("set RESEARCHGRAPH_CGROUP to a delegated cgroup v2 directory")
    group = Path(base) / ("research-" + uuid.uuid4().hex)
    group.mkdir()
    try:
        def write(name, value):
            with (group / name).open("r+") as stream:
                stream.write(str(value))
        quota = int(cpu * 100000)
        if quota < 1000 or not (group / "cgroup.kill").exists():
            raise ValueError("need >=0.01 CPU and cgroup.kill")
        write("cpu.max", f"{quota} 100000")
        write("memory.max", memory)
        write("memory.swap.max", 0)
        def attach(proc):
            write("cgroup.procs", proc.pid)

        def memory_limit_hit():
            events = dict(row.split() for row in (group / "memory.events").read_text().splitlines())
            return int(events["oom_kill"]) > 0

        attach.group_path = group
        attach.memory_limit_hit = memory_limit_hit
        yield attach
    finally:
        if (group / "cgroup.kill").exists():
            (group / "cgroup.kill").write_text("1")
        for attempt in range(50):
            try:
                group.rmdir()
                break
            except OSError:
                if attempt == 49:
                    raise
                time.sleep(.02)


def backend():
    if os.name == "nt":
        return windows
    if sys.platform.startswith("linux"):
        return linux
    raise ValueError("no hard limits available on this platform")
