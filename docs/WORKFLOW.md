# From a question to a reproducible result

Use this guide with a [new fork](FORK.md) or an existing project. Read [AGENTS.md](../AGENTS.md) before editing. Run commands at the repository root. Replace example IDs with the IDs in your own records.

## Decide what to work on

```sh
python research.py start
git status --short --branch
python research.py work --state blocked
python research.py work --state actionable
```

Compare the branch and commit with the last handoff. Read intervening commits if it moved. If startup fails, run `python research.py validate` before trusting generated views. Use [the brief](../build/BRIEF.md) for all reversals and decisions.

A **question** records uncertainty and what would settle it. A **task** records work owed. Only unblocked work needing data alone can proceed unaided. Put author choices in a task of sort `decide` with options and costs. The author controls scope, formulation, external contact and publication.

## Write the test before the result

Suppose a team asks whether a new sampling schedule misses short events. Define a short event, the reference observation, the denominator and the tolerated miss rate. Agree on the criterion before inspecting outcomes. Specify what would count against the proposal and what would leave the comparison undecided.

- On the first version branch created by setup, use `python research.py new iteration "Compare sampling schedules" --question Q-NNNN --status running` with the chosen question. For later versions [open the next branch](ITERATIONS.md) from main. That command creates the iteration.
- Fill in the question, prediction and method. Record input versions or checksums, units, dates, command and random seed where applicable. Regenerate, check and **commit the prediction separately before computing results**.
- For parallel work reserve IDs on the version branch and follow the [delegation guide](DELEGATION.md). Merge topic branches back into the open version branch.

## Build the argument

Use `python research.py new KIND "TITLE"` for a new record. Fill in the generated sections and metadata. Follow the [record rules](RECORDS.md).

| Record | What belongs there in the sampling example |
| --- | --- |
| Source | Which reference log was inspected, its coverage and missing intervals |
| Claim | One observation about counted events, one assumption about clock alignment, or one derived miss rate per record |
| Question | The criterion and alternative explanations, with `answered_by` links when settled |
| Iteration | Prediction, method, result, decision and what the result opens |
| Decision | An adopted definition or change in formulation and the reason for it |
| Task | A missing input to recover or a choice for the author |

Link claims to sources with `sources` and to premises with `assumes`. A missing interval cannot count as zero missed events. Keep the numerator and denominator together. Record the reading level and compare statements against the portion inspected. Mark comparisons, record gaps and correct them in separate passes. Put executable steps in [analysis](../analysis/README.md) and link proofs or tests from the relevant claims.

## Review both directions

```sh
python research.py trace Q-NNNN
python research.py review Q-NNNN --details --limit 5
python research.py changes --since HEAD
python research.py review C-NNNN --reverse
```

Follow every returned `--resume` option for a full reading list. If the clock assumption changes, inspect the dependent rates and decisions. Check exact passages with `outline` and `get`. Run `python research.py check C-NNNN` only in a trusted clone. A passing test covers its assertions. Judge the argument, source limits and competing explanation separately.

Append evidence. If a statement fails, retain it with its new status and give a corrected statement a fresh ID. Use `python research.py set ID FIELD VALUE` for one field at a time. For linked changes edit the source records together, then validate. See [record rules](RECORDS.md) for rollback and [CLI](CLI.md) for budgets and repeated reads.

## Hand off or release

Complete the iteration and update the question. Record unresolved forks and obligations before switching threads. In the handoff give the decision, its effect on the hypothesis, the next question and why it has priority. Include the branch, commit, local edits, commands run and gaps left unchecked.

```sh
python research.py validate
python build.py
python build.py --check
python research.py stat
```

Edit manuscript sections, records and `tools/readme-template.md` at their source. Regenerate the paper, README, brief and indexes. For a publication follow the [release checklist](ITERATIONS.md#release-checklist). For framework changes see [framework changes](FRAMEWORK-CHANGES.md).
