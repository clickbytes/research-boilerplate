# Upgrade the framework from a local Git ref

## Framework consent

The assistant handles this conversation and the commands. During setup or first use, check the author's current instructions and `git config --local --get researchgraph.maintenance`. If no choice is known, ask the question in the README. Explain the options in the author's language. Use the most recent explicit instruction. A request for a single fix applies only to that fix.

| Author's choice | Local value | What the assistant may do |
| --- | --- | --- |
| Leave unchanged | `off` | Continue research with the existing format. Skip update checks. |
| Suggest changes | `suggest` | Check the trusted upstream, preview changes and explain benefits, risks and conflicts. Wait for approval before editing. |
| Maintain locally | `local` | Also develop reusable improvements and apply reviewed updates on a separate local branch. Run checks and report the diff. |

Remember an explicit ongoing choice only in this clone, for example with `git config --local researchgraph.maintenance suggest`. Replace the value when the author changes their mind. Do not repeatedly prompt during routine work. If the answer is missing or unclear, leave the framework unchanged and continue the study. This is an instruction for assistants. Git and the upgrade command do not enforce it.

None of these choices authorises changing research conclusions, pushing commits or sending material upstream. If an improvement is reusable, describe it and ask separately, “May I submit this specific change to ResearchGraph?” Show the proposed diff and destination. Use a clean checkout of the upstream template, synthetic examples and only the approved tooling changes. Never submit the study branch, private data, local configuration or research history as part of a framework contribution.

## Update a fork

With permission to check for updates, verify the upstream URL. Keep `origin` pointing to the project. If the `framework` remote does not exist, add it once. If it points elsewhere, resolve that difference before fetching.

```sh
git remote add framework https://github.com/clickbytes/research-boilerplate.git
git fetch --no-tags framework main:refs/remotes/framework/main
python research.py upgrade --source framework/main
```

For a fork with shared history, use the common ancestor for the first preview. For a project created from a template without shared history, use the verified upstream SHA from which the project was created as `--base`. If the baseline cannot be established, stop the upgrade and compare manually. Do not guess or replace the project with upstream main.

`python research.py upgrade --source REF` previews framework changes from a ref already available in the local repository. It makes no changes. The default source is `HEAD`. No remote lookup or network access occurs.

The preview compares the source with the common ancestor of the current `HEAD` and source. Applying copies files without merging Git history, so a later upstream ref may not be an ancestor of your project `HEAD`. For a repeat upgrade, supply the full SHA of the previously applied upstream ref as `--base`:

```sh
python research.py upgrade --source framework/main --base PREVIOUSLY_APPLIED_UPSTREAM_SHA
```

Review the listed source SHA, base SHA, changed files and conflicts. The upgrade includes framework scripts, tools, tests, templates, documentation and `AGENTS.md`/`CLAUDE.md` guidance files. Manuscript, records, research data, title and generated project views remain project-owned. A three-way merge keeps local edits and reports overlapping changes. Named projects retain their README title and omit the setup block. Windows CRLF checkouts are compared consistently and retain their line endings. New framework files are included. A conflict prevents the entire apply operation.

Apply only after reviewing the preview within the agreed permissions. Pin the exact full source SHA and use the same base as the preview.

```sh
python research.py upgrade --source framework/main --base FULL_BASE_SHA --apply --sha FULL_SOURCE_SHA
python build.py
python build.py --check
python build.py --test
```

The source ref must still resolve to that SHA. If a write fails, the tool attempts to restore the previous files. After applying, inspect the diff and regenerate with `python build.py` and run `python build.py --check`. Resolve any project-specific integration issues before committing.


## First upgrade from an older fork

If the installed runner excludes `.agents/skills/lab-research/`, use the
reviewed runner from the selected source as described below before previewing
the skill update. Other project skills remain outside this update.

A project created before the upgrade command needs the runner once. Fetch the trusted upstream into a remote named `framework` and review the exact commit and its `tools/upgrade.py`. In a clean topic branch, copy that one reviewed file into `tools/` from the pinned revision. For example, use `git restore --source=FULL_SOURCE_SHA --worktree -- tools/upgrade.py` for a project that lacks this file. Run the following in the project root using that same SHA.

```sh
python -c "import sys; sys.path.insert(0,'tools'); import upgrade; print(upgrade.run(sys.argv[1:]))" upgrade --source FULL_SOURCE_SHA
```

Append `--apply --sha FULL_SOURCE_SHA` after reviewing the diff. Regenerate and test. Future updates can use the project CLI directly. Keep the upstream SHA with your upgrade commit for use as the next base.
