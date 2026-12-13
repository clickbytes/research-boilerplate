# Research Boilerplate

<!-- fork:start -->
## Start a research project

This branch contains the reusable template and the [local ResearchGraph CLI](docs/CLI.md). To try the tools on a populated project first, open the [Newton walkthrough](https://github.com/clickbytes/research-boilerplate/blob/research/newton/docs/WALKTHROUGH.md).

Fork this repository on GitHub with **all branches**. With Git and Python `3.10+` installed, clone the template branch of **your fork**. Substitute your GitHub owner and repository name.

```sh
git clone --branch research/fork-bootstrap https://github.com/OWNER/REPOSITORY.git
cd REPOSITORY
```

<details>
<summary>My fork has only main</summary>

In a clean clone of your fork, fetch the template directly. This keeps `origin` pointing at your fork.

```sh
git fetch https://github.com/clickbytes/research-boilerplate.git research/fork-bootstrap
git switch -c research/fork-bootstrap FETCH_HEAD
```

</details>

Run the setup command once from the clone root.

```sh
python init.py --fork
```

The command reads the GitHub owner and repository name from `origin`, creates a local `version/0.Y` branch, removes the worked example, installs the commit check and builds the project. It leaves the changes for you to review and commit. Existing branches and tags stay in place. Nothing is pushed.

The repository name becomes the title and the owner becomes the credited author. To choose another title or byline, pass `--name "Project title" --author "Author name"` on the same command. Use `--keep-examples` to retain the demonstration. See [the fork guide](docs/FORK.md) for the first iteration and release.

**Contributing to an existing project?** Run `python init.py` without `--fork`. The records below demonstrate the workflow.

<!-- fork:end -->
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

## What the project proposes

<!-- statement -->

The full formulation, with what is assumed and what would refute it, is in [`HYPOTHESIS.md`](HYPOTHESIS.md).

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
