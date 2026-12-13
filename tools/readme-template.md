# Newton in the making

**[Try the worked example](docs/WALKTHROUGH.md)** · **[Start a new project](docs/FORK.md)** · [Framework changes](docs/FRAMEWORK-CHANGES.md)

This checkout contains a worked study. Use the [reusable template](https://github.com/clickbytes/research-boilerplate/tree/research/fork-bootstrap) for a new subject. The historical questions below are [test cases](decisions/D-0004.md).

ResearchGraph helps you answer three questions about a result. What supports it? What would overturn it? Which conclusions need another look if an input changes?

Each claim, question, decision, source, task and iteration lives in a Markdown file with a stable ID. Git keeps the history. The same records supply the [paper](build/paper.md), [brief](build/BRIEF.md) and status below. You can read them offline with Git and Python `3.10+`. The core tools use the standard library.

## Work through a question

| Goal | Start here | What to check |
| --- | --- | --- |
| Resume | `python research.py start` | Check the branch, reversals, active work and blockers. Use `work` for the whole queue. |
| Locate a passage | `python research.py find "words"` | Use `outline ID` to discover headings and `get ID#section` for the exact text. |
| Assess an answer | `python research.py trace ID` | Follow the links with `context ID`. Use `review ID --details` for proofs, objections and source limits. |
| Revisit a change | `python research.py changes` | Run `review ID --reverse` on a changed record. Check each dependency before changing its status. |
| Record a result | `python research.py new claim "TITLE"` | Separate assumptions from results. Append evidence and retain refuted statements. Rebuild with `python build.py`. |

Use IDs from your checkout. The [working guide](docs/WORKFLOW.md) follows a question from prediction to handoff. See [CLI and MCP](docs/CLI.md) for precise reads, [record rules](docs/RECORDS.md) for evidence and [iteration and release instructions](docs/ITERATIONS.md) for publication.

## Try it on a drawing problem

Can a copy match every square on a grid and still distort distances? Run these commands from the clone root.

```sh
python research.py start
python research.py trace Q-0003
python research.py review Q-0003 --details
python research.py review C-0012 --reverse
python research.py check C-0014
```

Look for the [shared assumption](claims/C-0012.md) and the [two mappings](proofs/grid.md). The last command runs project code. Use a trusted checkout. The mathematics tests a reconstruction. The [notebook extract](claims/C-0008.md) records the historical instruction.

![Two ways of copying the same marked diameter](analysis/results/grid.svg)

Read the [opening chapter](build/paper.md#from-woolsthorpe-to-trinity) or open the [interactive timeline](build/timeline.html) locally. Try `python research.py timeline --as-of 1661`. The [cutoff](decisions/D-0002.md) requires upper bounds for both the event and the witness. Compare the [unresolved admission date](questions/Q-0004.md).

[Measurements and limits](benchmarks/README.md) · [Development plan](docs/RESEARCHGRAPH.md) · [Optimization roadmap](docs/OPTIMIZATION.md)

<details>
<summary>Proposed chapters in the example</summary>

<!-- itinerary -->

</details>

## Programme hypothesis

<!-- statement -->

The author can choose a general thesis after reviewing the individual arguments. [Scope and open choices](HYPOTHESIS.md)

## State

<!-- state -->

## What is happening now

<!-- now -->

## What has been overturned

<!-- overturned -->

## What stands

<!-- standing -->

## What is open, and who has to move it

<!-- open -->

## Recent versions

<!-- versions -->

## What to read

| File | What it is |
| --- | --- |
| [`HYPOTHESIS.md`](HYPOTHESIS.md) | the current formulation |
| [`build/BRIEF.md`](build/BRIEF.md) | full review, leading with what was overturned. Resume with `python research.py start` |
| [`build/paper.md`](build/paper.md) | the paper, assembled from `manuscript/` and the records |
| [`claims/`](claims/README.md) | every claim with its type, status and evidence |
| [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md) | where the thinking forks, and what would close each fork |
| [`TODO.md`](TODO.md) | outstanding work |
| [`VERSIONS.md`](VERSIONS.md) | every released version, with its iteration and decision |
| [`CHANGELOG.md`](CHANGELOG.md) | what changed by version, and which way each change cut |

## Reproducing the numbers

Each number is produced by a command listed in the [analysis guide](analysis/README.md). `python research.py context ID` prints one record and what it rests on; `python research.py check ID` runs the tests a claim names as its evidence.

```sh
python init.py              # once per clone: installs the commit gate and validates
python build.py --check     # before a commit
python build.py --test      # before a version
```

Before editing, read [`AGENTS.md`](AGENTS.md) first. The reasons for the rules are in [`docs/FRAMEWORK.md`](docs/FRAMEWORK.md).

## Citing

[`CITATION.cff`](CITATION.cff). Cite the release tag or, for a draft, the commit you read.

## Licence

Public domain. Everything written for this project (text, data and code) is dedicated to the public domain under [CC0 1.0](LICENSE): no rights are claimed, and anyone may copy, change and use it for any purpose without asking. Third-party material keeps its own licence; it is listed in [`CREDITS.md`](CREDITS.md) and marked file by file in [`REUSE.toml`](REUSE.toml).

If you think I deserve a contribution, please put my name somewhere in credits list. That should warm my heart <3
