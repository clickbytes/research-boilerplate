# Upgrade the framework from a local Git ref

`python research.py upgrade --source REF` previews framework changes from a ref already available in the local repository. It makes no changes. The default source is `HEAD`. No remote lookup or network access occurs.

The preview compares the source with the common ancestor of the current `HEAD` and source. Applying copies files without merging Git history, so a later upstream ref may not be an ancestor of your project `HEAD`. For a repeat upgrade, supply the full SHA of the previously applied upstream ref as `--base`:

```sh
python research.py upgrade --source framework/main --base PREVIOUSLY_APPLIED_UPSTREAM_SHA
```

Review the listed source SHA, base SHA, changed files and conflicts. The upgrade includes framework scripts, tools, tests, templates, documentation and `AGENTS.md`/`CLAUDE.md` guidance files. Manuscript, records, research data, title and generated project views remain project-owned. Local edits to framework files are merged with a three-way merge; unchanged local edits stay intact and overlapping edits are reported as conflicts. Windows CRLF checkouts are compared consistently and retain their line endings. New framework files are included. A conflict prevents the entire apply operation.

Apply only after reviewing the preview, and pin the exact full source SHA shown there:

```sh
python research.py upgrade --source framework/main --apply --sha FULL_SOURCE_SHA
```

The source ref must still resolve to that SHA. If a write fails, the tool attempts to restore the previous files. After applying, inspect the diff and regenerate with `python build.py` and run `python build.py --check`. Resolve any project-specific integration issues before committing.
