# Starting a project from a fork

## Set up the clone

Use Git and Python 3.10 or later. Make a full clone of your GitHub fork, including the branch containing the template. Use the [template branch](https://github.com/clickbytes/research-boilerplate/tree/research/fork-bootstrap). For a fork with all branches, replace OWNER and REPOSITORY below.

```sh
git clone --branch research/fork-bootstrap https://github.com/OWNER/REPOSITORY.git
cd REPOSITORY
```

If GitHub copied only main, clone your fork normally and run these commands inside it. Fetching the template this way keeps your fork as `origin`.

```sh
git fetch https://github.com/clickbytes/research-boilerplate.git research/fork-bootstrap
git switch -c research/fork-bootstrap FETCH_HEAD
```

Check `git remote get-url origin` and `git status --short --branch` before setup. A completed example project already has a name and cannot be initialised a second time.

Run this once at the root of the clean template checkout.

```sh
python init.py --fork
```

The command works locally. It reads the GitHub address from `origin` (HTTPS or SSH), uses the repository name as the title and the owner as the byline, and updates the citation, package name, hypothesis, manuscript and generated files. It installs the commit check, creates a local version branch and leaves the changes uncommitted for review. It does not push, publish, or change any tag.

To supply a different title or author, include the overrides in that same command.

```sh
python init.py --fork --name "Estuary study" --author "A. Researcher"
```

For an SSH host alias or a local remote, add `--repo owner/repository`. Use `--slug` to override the Python package name. Use `--keep-examples` to retain the sample calculation and records. By default the example is removed, leaving the initial framework decision, author task and formulation question.

The first draft starts at `0.1.0` when that number is free. The script checks local tags, local version branches and the version branches fetched from `origin`. It starts after the highest occupied iteration, including the example if kept. For instance, a clone with `v0.1.0` starts on `version/0.2`. The project's changelog starts empty in both cases.

## Check the result

```sh
git status --short --branch
python research.py start
python build.py --check
```

Expect a local `version/0.Y` branch with setup changes ready for review. In the default setup the author still needs to choose a formulation. A queue with no unaided work is expected. Use [the CLI guide](CLI.md) to read individual records and follow their evidence.

If setup refuses the checkout, inspect `git remote get-url origin` and `git status --short --branch`. The remote must identify your fork unless you supply `--repo`. Save any existing edits before trying again. For an already named project, use `python init.py` without `--fork` to install the local check and rebuild.

See the [working guide](WORKFLOW.md) for a complete example across record types.

## Start the first iteration

Review the diff, run `python build.py --check` and commit the setup on the branch that the command created. Read [T-0001](../tasks/T-0001.md) and [Q-0001](../questions/Q-0001.md) with the author. Once the question is chosen, create the iteration on the current branch. For example, to work on the initial formulation, run the following command.

```sh
python research.py new iteration "First formulation" --question Q-0001 --status running
```

Fill in the question, prediction and method, run `python build.py`, and commit the prediction before computing a result. Follow [the iteration rules](ITERATIONS.md) for the result, decision, records and changelog.

## Release in your fork

If GitHub Actions is disabled in your fork, enable it before the release. The release workflow needs permission to write repository contents. The optional findings index requires no configuration for a standalone project.

1. After closing the iteration and adding an entry under `## Unreleased`, run `python tools/release.py --close`.
2. Run `python build.py --check` and `python build.py --test`. Review and commit the changes.
3. Push the version branch to your fork. Open a pull request with **your fork's `main`** as the base. The author's merge commit triggers the release workflow, which creates the tag and publishes the paper and brief.

For subsequent iterations, start on the updated `main` and use `python tools/release.py --open 0.Y --question Q-NNNN` with the next minor version and the chosen question. For subsequent clones of the named project, run `python init.py` without `--fork`.
