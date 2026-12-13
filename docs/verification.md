# Reproduction and integrity reports

`python research.py audit` and `python research.py reproduce` are routed to
`tools/verification.py`. Direct use is also available:

```text
python tools/verification.py audit [--json] [--no-history]
python tools/verification.py reproduce [--json] [--timeout SECONDS]
```

Both commands return a nonzero exit code when a check fails. The default output
is a concise human summary. `--json` prints the complete machine-readable report
to standard output. Report schema names are `research-verification/audit-1`
and `research-verification/reproduce-1`. Audit does not execute project code.

## Audit coverage

The audit checks claim premise references and dependency cycles, refuted
premises, claim falsifiers, evidence paths and test selectors, citations to
source records and bibliography keys, and claim titles/statuses in
`build/paper.md`. Unconfirmed assumed/open premises, citations marked
`not compared`, and source records not cited by claims appear as warnings.
Files named as inline
code paths in an iteration Method are checked against Git history for changes
after the recorded close date. Git history is also inspected for a change to an
iteration's prediction after its first result-bearing revision, through later
commits and the current working tree. Missing Git history is reported as a
warning where a history check is needed.

Citation checks follow `research.toml`'s `verification.check_citations` setting
(default `true`). Invalid settings are reported and citation checks remain
enabled.

The generated manuscript check compares claim rows in `build/paper.md` with
rows rendered from current claim records. The audit does not establish that a
citation supports a claim, infer semantic contradictions, or validate
arbitrary analysis outputs.

## Reproduction configuration

Projects may place a `reproduction.json` at the repository root. The command
copies the project into a temporary directory, excluding `.git`, environments,
cache directories and `dist`, then runs each listed argv command from that
copy. Commands run only when the spec explicitly sets `trusted` to `true`.
Review every command before trusting it; this flag is an author assertion, not
a sandbox or signature. Commands have a timeout and cannot use shell expansion
because arguments are passed as an argv array. They can still access the host
with the current user's permissions.

Example:

```json
{
  "schema": "research-reproduction/1",
  "commands": [
    {
      "name": "regenerate example table",
      "trusted": true,
      "command": ["python", "analysis/example_estimate.py", "--write"],
      "cwd": ".",
      "seed": 20261203,
      "env": {},
      "inputs": ["analysis/example_estimate.py"],
      "input_sha256": {},
      "outputs": ["analysis/results/example.csv"],
      "output_sha256": {}
    }
  ]
}
```

`inputs` and `outputs` are project-relative file paths. Input checksums are
recorded before execution and optional `input_sha256` values enforce expected
versions. Existing declared outputs are checksummed, removed in the temporary
copy, and must be generated again. Their original hashes are the default
expected results; `output_sha256` can override or add expected hashes. Missing
declared outputs fail. This catches no-op commands that leave a checked-in
output untouched.
The seed is recorded and exported as `PYTHONHASHSEED`; commands that use another
random generator must pass its seed explicitly in `command`. The `env` object
sets additional string-valued environment variables. Paths escaping the project
root are rejected.

Without a reproduction spec, the command runs only the exact unittest method
named by claim evidence entries of the form
`tests/test_name.py::test_function`. It runs in a temporary project copy and
checks only paths inside `tests/`. Missing files, missing selectors and runs
that execute zero or multiple tests fail. This default mode does not infer a
command from prose or run unlisted scripts.

Reproduction compares declared files and checksums; it does not determine
whether the selected analysis answers the research question or whether its
interpretation is sound. Linked figures and tables should be declared as output
paths in `reproduction.json` so they are captured and compared alongside data.
