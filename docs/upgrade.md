# Upgrade the framework from a local Git ref

`python research.py upgrade --source REF` previews framework changes from a ref already available in the local repository. It makes no changes. The default source is `HEAD`. No remote lookup or network access occurs.

The preview compares the source with the common ancestor of the current `HEAD` and source. Applying copies files without merging Git history, so a later upstream ref may not be an ancestor of your project `HEAD`. For a repeat upgrade, supply the full SHA of the previously applied upstream ref as `--base`:

```sh
python research.py upgrade --source framework/main --base PREVIOUSLY_APPLIED_UPSTREAM_SHA
```

Review the listed source SHA, base SHA, changed files and conflicts. The upgrade includes framework scripts, tools, tests, templates, documentation and `AGENTS.md`/`CLAUDE.md` guidance files. Manuscript, records, research data, title and generated project views remain project-owned. A three-way merge keeps local edits and reports overlapping changes. Named projects retain their README title and omit the setup block. Windows CRLF checkouts are compared consistently and retain their line endings. New framework files are included. A conflict prevents the entire apply operation.

Apply only after reviewing the preview, and pin the exact full source SHA shown there:

```sh
python research.py upgrade --source framework/main --apply --sha FULL_SOURCE_SHA
```

The source ref must still resolve to that SHA. If a write fails, the tool attempts to restore the previous files. After applying, inspect the diff and regenerate with `python build.py` and run `python build.py --check`. Resolve any project-specific integration issues before committing.


## First upgrade from an older fork

A project created before the upgrade command needs the runner once. Fetch the trusted upstream into a remote named `framework` and review the exact commit and its `tools/upgrade.py`. In a clean topic branch, copy that one reviewed file into `tools/` from the pinned revision. For example, use `git restore --source=FULL_SOURCE_SHA --worktree -- tools/upgrade.py` for a project that lacks this file. Run the following in the project root using that same SHA.

```sh
python -c "import sys; sys.path.insert(0,'tools'); import upgrade; print(upgrade.run(sys.argv[1:]))" upgrade --source FULL_SOURCE_SHA
```

Append `--apply --sha FULL_SOURCE_SHA` after reviewing the diff. Regenerate and test. Future updates can use the project CLI directly. Keep the upstream SHA with your upgrade commit for use as the next base.
