# Research Boilerplate

<!-- fork:start -->
A Git repository for research you can check. Follow a question from prediction to decision, inspect the evidence behind each claim and see which conclusions depend on a changed assumption.

**[Start a project](docs/FORK.md)** · [Publish a paper](docs/PUBLICATION.md) · [Working guide](docs/WORKFLOW.md) · [ResearchGraph CLI and MCP](docs/CLI.md) · [Try the Newton example](https://github.com/clickbytes/research-boilerplate/blob/research/newton/docs/WALKTHROUGH.md)

## Start a research project

Fork this repository on GitHub. **Copying only `main` is enough.** With Git and Python `3.10+`, clone your fork and run setup once. Replace OWNER and REPOSITORY with your own names.

```sh
git clone https://github.com/OWNER/REPOSITORY.git
cd REPOSITORY
python init.py --fork
python research.py start
python build.py --check
```

Setup reads the title and author from your fork, opens a local version branch and installs the commit check. It leaves the setup changes uncommitted. Review them with `git status --short --branch`. The first open question asks what observation could refute your hypothesis.

To choose a title and byline, pass `--name "Project title" --author "Author name"` to the same setup command. The sample calculation below is removed unless you add `--keep-examples`. The [fork guide](docs/FORK.md) covers the first iteration and release.

**Already working in a named project?** Run `python init.py` once per clone. Resume with `python research.py start`.

## Explore the included example

Before setup, try these read-only commands in the template. Follow the sampling question through the recorded estimate and its assumptions. The separate Newton project supplies more complex cases and benchmarks.

```sh
python research.py trace Q-0002 --depth 3
python research.py review Q-0002 --details
python research.py impact C-0002 --depth 3
```

<!-- fork:end -->
ResearchGraph helps you answer three questions about a result. What supports it? What would overturn it? Which conclusions need another look if an input changes?

Each claim, question, decision, source, task and iteration lives in a Markdown file with a stable ID. Git keeps the history. The same records supply the [paper](build/paper.md), [brief](build/BRIEF.md) and status below. You can read them offline with Git and Python `3.10+`. The core tools use the standard library.

## Build the paper and preview the site

Install Pandoc for HTML and Word. The default export also prints PDF with Chrome, Chromium or Edge. Use the [publication guide](docs/PUBLICATION.md) to choose formats in [research.toml](research.toml), check citations, translate the paper and configure an optional GitHub Pages deployment.

```sh
python research.py export             # dist/exports/paper.html, paper.docx, PDF, Markdown and JSON
python research.py publish --dry-run  # prepare the site and offline archives locally
python research.py publish --verify
python research.py serve              # local preview at http://127.0.0.1:8000/
```

Open `dist/publication/site/index.html` to explore the evidence offline. Use `python research.py export all` for the additional exchange formats. Public Pages and Zenodo uploads are disabled by default.

## Work through a question

Read [how ResearchGraph works](docs/RESEARCHGRAPH.md) and [how to choose a reading strategy](docs/OPTIMIZATION.md).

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
