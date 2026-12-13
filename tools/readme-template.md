# Research Boilerplate

<!-- fork:start -->
**ResearchGraph** helps you investigate a question with an AI assistant. You choose the question and approve the conclusions. Your assistant can organise sources, test assumptions, track failed attempts and prepare a paper.

## Start with a conversation

- Fork this repository. Copying only `main` is enough.
- Open your fork in an AI assistant that can read files and run terminal commands.
- Describe what you want to explore. For example, try this prompt.

> Read AGENTS.md. Set up my fork and help me investigate whether the local river freezes later than it used to. Show me a testable question, the data we would need and what would change our minds. Ask me before choosing the scope or contacting anyone.

Git and Python `3.10+` are enough to start. Your assistant can run `python init.py --fork` once in a clean clone. See [setup and troubleshooting](docs/FORK.md), [the agent guide](docs/AGENTS-CLI.md) or [a worked historical study](https://github.com/clickbytes/research-boilerplate/blob/research/newton/docs/WALKTHROUGH.md).

<!-- fork:end -->
## Ask your assistant

- “Continue from the last handoff. Tell me what changed and which decision needs me.”
- “Challenge the strongest conclusion. Show me the original passage and what remains uncertain.”
- “Prepare HTML and Word editions for review. Keep them local.”

Start with the [paper](build/paper.md) or [brief](build/BRIEF.md). Every research record has a stable ID. Git keeps the history. You can follow each conclusion back to its evidence and assumptions.

## Can my assistant improve ResearchGraph?

During setup, your assistant should ask the following question in your language.

> May I help improve the research format and tools in this project? I can leave them unchanged, suggest updates for your review, or apply and test updates locally.

You can change your answer at any time. Without an answer, the assistant continues the research and leaves the tools alone. You can [update your fork](docs/upgrade.md) while keeping your manuscript, records and data.

Sharing improvements is a separate choice. If a change could help other projects, the assistant should ask before sending anything to the shared template. You can receive updates without sharing your research.

<details>
<summary>Commands and guides for agents and maintainers</summary>

See the [framework backlog](docs/ROADMAP.md) for maintenance plans. See [agent commands](docs/AGENTS-CLI.md) for handoffs, budgets and safe delegation.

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

</details>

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
