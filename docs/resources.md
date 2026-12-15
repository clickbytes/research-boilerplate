# Resource management

Run from the checkout. Inspect capacity first. The doctor actually attaches a
short-lived interpreter to the hard backend. A successful status sample alone
does not establish that enforcement is available.

```sh
python research.py resources --json
python research.py resources doctor --json
python research.py resources watch
python research.py resources profile desktop
python research.py resources set --cpu 40% --ram 8GB --workers 3
python research.py resources run --wait 60 --timeout 900 -- python experiment.py
python research.py resources host --cpu 75% --ram 80%
python research.py resources host --reset
python research.py resources set --cpu 1.5 --workers auto --notify
```

Only run trusted local commands. The runner inherits output and exit status,
uses no interactive input and provides no security sandbox. Wait is an
admission retry window in seconds. There is no persistent queue. Timeout
applies after admission. Each invocation manages one command. Multiple
invocations can run concurrently. No remote agent is throttled.

## Policy

Profile resets local settings. Set merges individual fields. Both save
`.researchgraph/resources.json` in this checkout and activate the runner
for trusted reproduction commands and evidence tests. A host budget also
opts unconfigured checkouts into managed reproduction with balanced hard
limits. Without either setting reproduction uses supervision for cleanup,
deadlines and bounded output only. Explicit resources run defaults to balanced
hard limits even without a file. Changes apply to new commands.

| Profile | CPU | RAM |
|---|---|---|
| quiet | 15% | 20% |
| desktop | 35% | 40% |
| balanced | 60% | 60% |
| night | 90% | 80% |
| server | 85% | 85% |

```json
{
  "profile": "custom",
  "cpu": {"limit": "60%", "reserve": "20%", "sample_interval_sec": 3},
  "memory": {"limit": "12GB", "reserve": "4GB"},
  "execution": {"max_workers": 4, "adaptive": true, "enforcement": "hard"},
  "notifications": {"enabled": false, "cooldown_sec": 300}
}
```

Percentages use OS-reported logical CPUs and physical memory. Linux also
applies affinity and visible cgroup v2 CPU and memory ceilings. A CPU number
is a core equivalent, memory numbers are bytes and GB means 1024 cubed.
Host CPU activity can include unrelated work in containers. The project
budget excludes the reserve (default 5% each) and splits evenly into slots.
Auto uses up to four slots based on whole cores and 512 MiB per slot.
A single worker can use the entire project budget with --workers 1.
Adaptive admission requires enough idle CPU and available RAM for another
slot plus reserves. HOLD defers launches. Existing limits stay fixed.
Use --no-adaptive to disable headroom checks only.

The host command sets an additional aggregate admission ceiling across
participating checkouts for this OS user. Reset with `resources host --reset`.
Setting both limits to 100% keeps managed reproduction enabled.
SQLite transactions in ~/.researchgraph/resources.sqlite serialize reservations.
RESEARCHGRAPH_HOME can select another shared local directory. Heartbeats
refresh within 20 seconds under normal conditions. Stale leases expire after
90 seconds only after checking owner identity and group exit. Live owners and
uncertain groups retain capacity. A supervisor crash can leave Linux work alive.
Use one local ledger per user and PID namespace. Avoid mixing older clients with
these leases. A missing or replaced database with an existing resources.identity
marker blocks new reservations. Check processes and groups before restoring a
matching database and identity from backup. Losing both files defeats detection.
Legacy rows lacking ownership data need manual review.
A host ceiling below one slot holds that project until its settings change.

## Enforcement and measurements

Windows uses Job Objects with CPU rate and committed memory limits.
Completion port memory notifications are best effort. A missing event
does not establish that every allocation succeeded. Linux checks the
group's OOM kill count. A detected memory event invalidates a successful
parent exit. A plain MemoryError alone cannot establish the cause.
Linux requires RESEARCHGRAPH_CGROUP pointing at a delegated cgroup v2
subtree with cpu and memory controllers enabled, swap control and cgroup.kill.
The supervisor creates one child group per invocation. Hard mode fails before
starting the requested command if containment cannot be installed.
The gated Python helper counts toward memory. A memory failure may end a job.
Use --enforcement soft only when best-effort scheduling is sufficient.
Soft mode uses Windows kill-on-close jobs or POSIX process groups for cleanup.
It cannot guarantee CPU or RAM bounds or contain detached POSIX sessions.
Both managed modes set
OMP, MKL, OpenBLAS and NumExpr thread counts to whole slot cores (minimum one).
An explicit incompatible reproduction setting stops the run before launch.
Check the resources object in the verification report for declared and
effective thread settings, backend, source, outcome and output truncation.
Treat hold, timeout and memory failures as execution outcomes. Revalidate
controls after a change of policy. The local policy file participates in
the session fingerprint. Recheck shared host settings separately.

Use `resources run --json -- COMMAND` for JSON output. Captured streams keep
the last 64 KiB each with a truncation flag. Verification reports retain a
shorter tail. A nonzero exit from the command is propagated by the CLI.

Watch and managed runs append local samples to .researchgraph/telemetry.jsonl
with one rotated backup around 5 MB. Optional psutil adds approximate process
counts, summed RSS and CPU percentage for active project trees. Shared pages
may count twice. Without psutil these fields are null. Host CPU is sampled
over 150 ms. Elapsed times are seconds. Memory and disk fields are bytes.
Optional [voice alerts](skill-audio.md) report blocked admission with a cooldown.
Use --no-notify to disable them. Keep telemetry out of scientific findings.

## Acceptance

Run `python -X utf8 tests/resource_acceptance.py --seconds 32` on Windows
or a Linux test host with delegated controllers and at least two logical
CPUs. Omit the seconds option for the one-hour test. This intentionally
triggers one allocation failure inside a 192 MiB group. It uses two disposable
projects, their own shared ledger and an independent sibling process. See the
[review and test plan](RESOURCE-REVIEW.md).
