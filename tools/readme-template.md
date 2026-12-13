# Newton in the making

**[Try ResearchGraph on this example](docs/WALKTHROUGH.md)** · [Start your own project](https://github.com/clickbytes/research-boilerplate/tree/research/fork-bootstrap)

This branch uses Newton as a known-answer example for local retrieval. Start with `python research.py start` in the clone. The historical questions below belong to the test data. See [the scope decision](decisions/D-0004.md).

[CLI and MCP reference](docs/CLI.md) · [Optimization roadmap](docs/OPTIMIZATION.md) · [Development plan](docs/RESEARCHGRAPH.md) · [Measurements and limitations](benchmarks/README.md)

**[Read the opening chapter](build/paper.md#from-woolsthorpe-to-trinity)** · [Follow the grid proof](proofs/grid.md) · [Check the admission date](questions/Q-0004.md)

Open [the interactive timeline](build/timeline.html) in a browser from your local clone. Select a year to see which dated accounts survive the cutoff.

This is a chronological study of Isaac Newton's work. Follow a document from the problem it poses through the argument it can support. Keep the date of the account beside the date of the event. Read the modern proofs separately from the evidence about Newton.

![Two ways of copying the same marked diameter](analysis/results/grid.svg)

## Navigate the evidence

```sh
python research.py timeline
python research.py timeline --as-of 1661
python research.py context C-0008#argument
python research.py check C-0014
```

The cutoff requires a date for the event and a date for its witness. Missing or open upper bounds exclude an entry from this view. The complete timeline keeps those entries visible. [Reading rules](decisions/D-0002.md)

## Future chapters

These are proposed reading windows. The finished chapters will follow the evidence, including uncertain or overlapping dates.

<!-- itinerary -->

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

Nothing needs installing: the framework runs on the Python standard library. Anyone, human or agent, who changes anything here reads [`AGENTS.md`](AGENTS.md) first. The reasons for the rules are in [`docs/FRAMEWORK.md`](docs/FRAMEWORK.md).

## Citing

[`CITATION.cff`](CITATION.cff). Cite the tag you read, not the branch.

## Licence

Public domain. Everything written for this project (text, data and code) is dedicated to the public domain under [CC0 1.0](LICENSE): no rights are claimed, and anyone may copy, change and use it for any purpose without asking. Third-party material keeps its own licence; it is listed in [`CREDITS.md`](CREDITS.md) and marked file by file in [`REUSE.toml`](REUSE.toml).

If you think I deserve a contribution, please put my name somewhere in credits list. That should warm my heart <3
