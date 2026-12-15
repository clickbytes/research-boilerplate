# Resource manager review and acceptance plan

Scope covers the working tree based on c5fb7d6, including local changes to
the [runner](../tools/resources.py), [policy](../tools/resource_policy.py),
[OS backends](../tools/resource_limits.py), [monitor](../tools/resource_monitor.py),
[verification](../tools/verification.py) and [lead skill](../.agents/skills/lab-research/SKILL.md).
These are maintenance tasks. Keep them out of study records.

## Corrective work

The original review below documents the failing baseline. The corrections
and executable checks supersede the original behavior.

| Work | Implemented checks |
|---|---|
| A1, A4, A8, A9 | [Runner tests](../tests/test_resource_runner.py) cover slow telemetry, deadlines, late grants, descendant cleanup, bounded dual streams, log failure and alert cooldown. |
| A2, A7 | [Verification receipts](../tests/test_resource_receipt.py) cover explicit thread conflicts and effective settings in both reproduction paths, including shared host opt-in. |
| A3, A6 | [Ledger tests](../tests/test_resource_ledger.py) cover concurrent clients, stale live leases, terminated supervisors, lost storage and identity changes. |
| A5, A10 | [CLI tests](../tests/test_resource_cli.py) cover profiles, policy changes on resume, watch reload, JSON, container limits and interrupt cleanup. [Backend tests](../tests/test_resources.py) exercise failure before release of the command gate. |
| A11 | [Acceptance harness](../tests/resource_acceptance.py) uses two project directories and a third admission probe with a disposable shared budget. |

### Platform checks

Each project received half a logical CPU and 192 MiB. Two CPU-bound children
per project ran for 30 seconds with a combined ceiling of 18 CPU seconds per
project including 20% measurement tolerance. The host ceiling was one CPU
and 384 MiB. No user policy was installed. A separate 240 MiB allocation
triggered a memory limit while another project survived. No leases remained.

| Platform | CPU seconds per project | Third project holds | Memory result |
|---|---|---|---|
| Windows Job Objects | 12.89 and 12.67 | 15 | memory_limit, exit 1 |
| Linux 6.12 QEMU guest with delegated cgroups v2 | 17.16 and 17.43 | 19 | memory_limit, exit 247 |

The Linux guest reported an OOM kill and no remaining test cgroups. A separate
guest run passed interrupt cleanup and a zero-exit parent hiding a child OOM.
An offline Linux container without delegation covered refusal to start.
The independent reviewer reproduced a late admission and identified an
unreported child allocation failure. A second review confirmed the fixes
and found stale watch configuration, now covered by a regression test.
The reviewer did not repeat the platform runs.

### Endurance and final validation

The corrected Windows run took 3605.63 seconds. Four children were active
for at least an hour. They burned CPU for the first 30 seconds, then slept
in short intervals to exercise lease retention. Aggregate child CPU time
per project was 14.44 and 14.59 seconds. Peak sampled project RSS was
51,372,032 bytes. All 1,785 probes of the third project returned HOLD.
The memory test reported memory_limit with exit 1 and its sibling survived.
Zero leases remained and all four load process IDs were gone. An earlier
run before the admission and memory reporting fixes also completed an hour.
Only the corrected run counts for final acceptance.

Windows build.py --test passed with 251 tests discovered, one Linux-only
skip, plus release and both initialization cases. The offline Linux selection
passed 42 of 47 with five platform or delegation skips. The separate Linux
VM checks above used real controllers. The hour-long test ran on Windows.

### Limits

Soft POSIX supervision cannot contain processes that leave the process group.
Windows job messages can be missed. Never infer absence of resource pressure
from an empty notification queue. See [policy and recovery](resources.md).

## Original evidence before corrections

Run `python -X utf8 -m unittest tests.test_resources`. Windows passed all six.
Linux in an offline Python 3.13 container passed five and skipped real containment
without a delegated cgroup. The following additional probes used disposable
checkout and RESEARCHGRAPH_HOME directories. They are manual observations.
Convert them into permanent tests before changing behavior.

| ID | Priority | Reproduction and observation | Required change and acceptance |
|---|---|---|---|
| A1 | P0 | resources.py 102–119. Set one 1-core, 128 MiB slot, adaptive off, sampling 0.1 s. Delay non-reserving status calls by 1.6 s. A child sleeping 1 s with timeout 0.5 s returned success on Windows in both modes. | Separate deadline supervision from samples, SQLite and speech. Force slow telemetry while a child writes a late marker. Require timeout, no marker, cleanup and no verified result. A fast child must still pass. |
| A2 | P0 | resources.py 80–86 and verification.py 410–420. In a trusted command set OMP_NUM_THREADS=8 and print the actual value. One core gave 1 while the successful report said 8 in both modes. | Preserve explicit scientific settings or surface a conflict before launch. Report declared and effective thread variables, slot limits and backend. Never dump arbitrary environment values. Test all four overrides and changed settings on resume. |
| A3 | P0 | resource_policy.py 83–120. Reserve one slot, simulate a missed heartbeat by setting beat=0 with the supervisor alive, then reserve again. The second call returned RUN. This tests bookkeeping, not a real crash. | Track process identity including start time and group. Reconcile stale work before returning capacity. Test suspend, clock jump, PID reuse, lost ledger and a killed supervisor. Require no double allocation and eventual recovery after confirmed exit. |
| A4 | P1 | resources.py 120–132. On Windows soft mode a parent slept 3 s and its child wrote a marker after 1.7 s. After timeout 0.7 s the marker appeared with zero reservations. This limitation is documented. | Use a cleanup job where possible or mark descendants unconfirmed and retain accounting. Test normal exit, timeout and interrupt with children and grandchildren in both modes. Check inherited output pipes for hangs. |
| A5 | P1 | resource_limits.py 12–83. Current hard-tree test checks a print and a timeout. It does not assert aggregate CPU, memory or descendant exit. | On Windows and delegated Linux run two CPU-bound children for at least 30 s. Compare group CPU time to quota with documented tolerance. Exceed a small memory limit in an isolated group. Check denial, sibling survival, empty group and released reservation. Also test missing controllers, read-only cgroup and nested limits. |

## Original inspection backlog

| ID | Priority | Acceptance test |
|---|---|---|
| A6 | P1 | Race separate processes from two checkouts against a shared SQLite ceiling. Eight threads in one checkout yielded one RUN and seven HOLD for one slot. Extend to different slot sizes, concurrent cold starts, lock contention, wait expiry and lowered budgets. Check that synchronized launches cannot consume the requested reserve twice. |
| A7 | P1 | Test unconfigured reproduction with a host budget. Currently resources.reproduce bypasses admission without local configuration. Expose unmanaged execution in status and receipts. Define how a host opts into universal admission. Verify HOLD, timeout, memory failure and missing backend are distinguishable from scientific results in both reproduction paths. |
| A8 | P1 | Bound captured output in the supervisor outside the child memory limit. Exercise large stdout and stderr together, silent descendants and full disk. Require bounded supervisor memory, explicit truncation and clean release. |
| A9 | P2 | Race telemetry rotation and notification cooldown with two runners and watch. Test mute, failing speech, read-only log, missing psutil, disappearing processes and repeated alerts. Ensure no partial JSON lines or failed experiments from optional logging. |
| A10 | P2 | Exercise CLI JSON success and errors, invalid amounts, fractional slots, all profiles, Unicode paths, and host vs container capacity. Verify the lead checks configured state and backend before compute and continues evidence review on HOLD. |
| A11 | Release | Run focused tests on both platforms, then build.py --check and build.py --test, fresh and upgraded forks, and a one-hour two-project soak. Record OS, effective policy, peak memory, CPU time, exit causes and remaining groups. Request a separate review of the final diff. |

## Dependency graph

Arrows represent prerequisites for final acceptance. Write failing tests first.
A1, A2, A3, A8 and A9 can start independently. Coordinate edits in resources.py.

```mermaid
flowchart TD
  A1 --> A4
  A3 --> A4
  A4 --> A5
  A3 --> A6
  A2 --> A7
  A6 --> A7
  A7 --> A10
  A5 --> A11
  A8 --> A11
  A9 --> A11
  A10 --> A11
```

The original probes predate the platform checks and independent review above.
