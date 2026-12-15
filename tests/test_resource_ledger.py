"""Resource accounting across isolated supervisors and shared workspaces."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from tools import resource_policy as policy

HOST = dict(cores=8, ram_total=8 * 1024**3, cpu_percent=10, ram_available=6 * 1024**3)
ROOT = Path(__file__).resolve().parents[1]
# Each worker commits its own reservation. Hold it until every decision
# arrives, so no successful worker can finish and make room for a second.
WORKER = """
from tools import resource_policy as p
import sys
cfg = p.profile('balanced')
cfg['execution'].update(adaptive=False, max_workers=1)
cfg['cpu']['limit'] = sys.argv[2]
cfg['memory']['limit'] = '1GB'
print('ready', flush=True)
sys.stdin.readline()
with p.ledger() as db:
    result = p.decide(db, sys.argv[1], cfg, {'cores':8, 'ram_total':8*1024**3}, True)
print(result['decision'], flush=True)
sys.stdin.readline()
"""


# The supervisor owns the job. The experiment it starts leaves a further
# descendant running so a gate PID check alone cannot prove cleanup.
SUPERVISOR = """
from tools import resources
import sys
resources.experiment(sys.argv[1], [sys.executable, '-c', *sys.argv[2:]], cwd=sys.argv[1])
"""
EXPERIMENT = """
import subprocess, sys, time
from pathlib import Path
subprocess.Popen([sys.executable, '-c', sys.argv[1]])
end = time.monotonic() + 45
while not Path('leave').exists() and time.monotonic() < end:
    time.sleep(.02)
"""
DESCENDANT = """
from pathlib import Path
import os, time
Path('pid.tmp').write_text(str(os.getpid()))
Path('pid.tmp').rename('ready')
end = time.monotonic() + 45
while not Path('finish').exists() and time.monotonic() < end:
    time.sleep(.02)
"""


class ReservationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, RESEARCHGRAPH_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.cfg = policy.profile("desktop")
        self.cfg["execution"].update(max_workers=1)
        self.cfg["cpu"]["limit"] = "1"
        self.cfg["memory"]["limit"] = "1GB"

    def reserve(self, name="first", host=HOST):
        with policy.ledger() as db:
            return policy.decide(db, self.root / name, self.cfg, host, True)

    def test_suspend_clock_jump_and_pid_reuse(self):
        token = self.reserve()["token"]
        for stamp in (0, time.time() + 3600):
            with policy.ledger() as db:
                db.execute("UPDATE jobs SET beat=?", (stamp,))
            self.assertEqual(self.reserve()["decision"], "HOLD")
        with policy.ledger() as db:
            db.execute("UPDATE ownership SET owner='previous-process' WHERE id=?", (token,))
        with patch.object(policy, "_identity", return_value="?"):
            self.assertEqual(self.reserve()["decision"], "HOLD")
        with patch.object(policy, "_identity", return_value="new-process"):
            self.assertEqual(self.reserve()["decision"], "RUN")

    def test_lost_ledger_fails_closed(self):
        self.assertFalse(policy.host_configured())
        self.assertFalse((self.root / "resources.sqlite").exists())
        self.reserve()
        old = self.root / "resources.sqlite"
        old.unlink()
        with self.assertRaisesRegex(ValueError, "ledger missing"):
            policy.host_configured()
        old.touch()
        with self.assertRaisesRegex(ValueError, "ledger replaced"):
            self.reserve("second")

    def test_unconfirmed_child_holds_until_exit(self):
        token = self.reserve()["token"]
        child = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(60)"],
                                 start_new_session=os.name == "posix")
        try:
            policy.bind(token, child.pid)
            with self.assertRaisesRegex(ValueError, "already bound"):
                policy.bind(token, child.pid)
            policy.release(token, confirmed=False)
            self.assertEqual(self.reserve()["decision"], "HOLD")
        finally:
            child.kill()
            child.wait()
        self.assertEqual(self.reserve()["decision"], "RUN")

    def eventually(self, condition, timeout=15):
        deadline = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > deadline:
                self.fail("timed out waiting for resource process state")
            time.sleep(.03)

    def crash_supervisor(self, mode):
        project = self.root / "first"
        self.cfg["execution"].update(adaptive=False, enforcement=mode)
        self.cfg["cpu"]["limit"] = "0.5"
        self.cfg["memory"]["limit"] = "256MB"
        policy.path(project).parent.mkdir(parents=True)
        policy.path(project).write_text(json.dumps(self.cfg))
        proc = subprocess.Popen([sys.executable, "-c", SUPERVISOR, str(project), EXPERIMENT, DESCENDANT],
                                cwd=ROOT)
        try:
            ready = project / "ready"
            self.eventually(lambda: ready.exists() or proc.poll() is not None, 30)
            self.assertIsNone(proc.poll())
            leaf = int(ready.read_text())
            stamp = policy._identity(leaf)
            self.assertIsNotNone(stamp)
            with policy.ledger() as db:
                gate, = db.execute("SELECT child FROM ownership").fetchone()
                self.assertIsNotNone(gate)
            proc.kill()
            proc.wait(timeout=10)
            with policy.ledger() as db:
                db.execute("UPDATE jobs SET beat=0")
            if os.name == "posix":
                # The kernel adopts the gate and the orphaned leaf. Reap only
                # our own children, even in a container without a reaping init.
                self.assertEqual(self.reserve()["decision"], "HOLD")
                (project / "leave").touch()
                self.eventually(lambda: os.waitpid(gate, os.WNOHANG)[0] == gate)
                self.assertFalse(policy._gone(leaf, stamp))
                self.assertEqual(self.reserve()["decision"], "HOLD")
                (project / "finish").touch()
                self.eventually(lambda: os.waitpid(leaf, os.WNOHANG)[0] == leaf)
            else:
                self.eventually(lambda: policy._gone(leaf, stamp))
                self.eventually(lambda: policy._identity(gate) is None)
            self.assertEqual(self.reserve()["decision"], "RUN")
        finally:
            (project / "leave").touch()
            (project / "finish").touch()
            proc.kill()
            proc.wait(timeout=10)

    @unittest.skipUnless(os.name == "nt", "requires Windows Job Objects")
    def test_windows_job_kills_bound_tree_on_crash(self):
        self.crash_supervisor("hard")

    @unittest.skipUnless(os.name == "nt", "requires Windows Job Objects")
    def test_windows_cleanup_job_kills_bound_tree_on_crash(self):
        self.crash_supervisor("soft")

    @unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux child subreaper")
    def test_linux_orphan_blocks_slot_beyond_gate_exit(self):
        # Adopt the killed supervisor's descendants for deterministic reaping.
        libc = ctypes.CDLL(None)
        old = ctypes.c_int()
        if libc.prctl(37, ctypes.byref(old), 0, 0, 0) or libc.prctl(36, 1, 0, 0, 0):
            self.skipTest("child subreaper unavailable")
        try:
            self.crash_supervisor("soft")
        finally:
            libc.prctl(36, old.value, 0, 0, 0)

    def test_populated_cgroup_and_missing_mount(self):
        group = self.root / "subtree" / "lab"
        group.mkdir(parents=True)
        events = group / "cgroup.events"
        token = self.reserve()["token"]
        policy.bind(token, os.getpid(), group)
        policy.release(token, confirmed=False)
        events.write_text("populated 1\nfrozen 0\n")
        self.assertEqual(self.reserve()["decision"], "HOLD")
        events.write_text("populated 0\nfrozen 0\n")
        self.assertEqual(self.reserve()["decision"], "RUN")
        self.assertFalse(policy._empty(os.getpid(), "old", self.root / "missing" / "lab"))

    def test_reservations_debit_identical_samples(self):
        for key, reading, reason in (("ram_available", 2 * 1024**3, "RAM headroom"),
                                     ("cpu_percent", 75, "CPU headroom")):
            host = {**HOST, key: reading, "sampled_at": time.monotonic()}
            first = self.reserve(host=host)
            policy.bind(first["token"], os.getpid())
            self.assertEqual(self.reserve("second", host)["reason"], reason)
            policy.release(first["token"])

    def test_host_lowering_lock_contention_and_reset(self):
        self.reserve()
        self.assertFalse(policy.host_configured())
        with policy.ledger() as db:
            db.execute("INSERT INTO budget VALUES ('0.75','100%')")
        self.assertTrue(policy.host_configured())
        decisions = []
        with policy.ledger():
            worker = threading.Thread(target=lambda: decisions.append(self.reserve("second")))
            worker.start()
            worker.join(.05)
            self.assertTrue(worker.is_alive())
        worker.join(timeout=15)
        self.assertEqual(decisions[0]["reason"], "host budget")
        policy.reset_host()
        self.assertFalse(policy.host_configured())
        self.assertEqual(self.reserve("second")["decision"], "RUN")

    def test_concurrent_cold_start_and_crashed_supervisors(self):
        workers = []
        try:
            for i, cpu in enumerate(("5", "6", "5", "6")):
                proc = subprocess.Popen([sys.executable, "-c", WORKER, str(self.root / str(i)), cpu],
                                        cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                workers.append(proc)
            for proc in workers:
                self.assertEqual(proc.stdout.readline().strip(), "ready")
            for proc in workers:
                proc.stdin.write("\n")
                proc.stdin.flush()
            decisions = sorted(proc.stdout.readline().strip() for proc in workers)
            self.assertEqual(decisions, ["HOLD"] * 3 + ["RUN"])
            with policy.ledger() as db:
                db.execute("UPDATE jobs SET beat=0")
            self.cfg["cpu"]["limit"] = "4"
            self.assertEqual(self.reserve("next")["reason"], "host budget")
        finally:
            for proc in workers:
                proc.kill()
                proc.communicate(timeout=10)
        self.assertEqual(self.reserve("next")["decision"], "RUN")


if __name__ == "__main__":
    unittest.main()
