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
This is a research compendium. What the project knows is held in records, one file each: claims with their evidence and status, open questions with what would close them, decisions, sources with how far each was read, and outstanding work. Evidence is append-only; a claim changes status and is never reworded to earn one; a wrong claim stays, marked as refuted. Every statement below the title is either a fixed description of this form or computed from those records.

Use `python research.py start` for current priorities. The [ResearchGraph CLI guide](docs/CLI.md) covers precise reads, local search and optional MCP.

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

Nothing needs installing: the framework runs on the Python standard library. Anyone, human or agent, who changes anything here reads [`AGENTS.md`](AGENTS.md) first. The reasons for the rules are in [`docs/FRAMEWORK.md`](docs/FRAMEWORK.md).

## Citing

[`CITATION.cff`](CITATION.cff). Cite the tag you read, not the branch.

## Licence

Public domain. Everything written for this project (text, data and code) is dedicated to the public domain under [CC0 1.0](LICENSE): no rights are claimed, and anyone may copy, change and use it for any purpose without asking. Third-party material keeps its own licence; it is listed in [`CREDITS.md`](CREDITS.md) and marked file by file in [`REUSE.toml`](REUSE.toml).

If you think I deserve a contribution, please put my name somewhere in credits list. That should warm my heart <3
