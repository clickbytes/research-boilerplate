# ResearchGraph changes for maintainers

## Unreleased

- **Bound local experiments.** [Resource management](resources.md) adds host
  samples, shared reservations and optional containment for reproduction.

- **Coordinate research in a fork.** The [research lead skill](../.agents/skills/lab-research/SKILL.md)
  uses project handoffs and records. The [improvement graph](LAB-RESEARCH-PLAN.md)
  records local fork tests and review limits. Upgrades include the owned
  skill directory. [Session recovery](skill-session.md) preserves deadlines,
  [delegation](delegation-cli.md) supports cancelled reservations and
  [notifications](skill-audio.md) are optional.

These changes concern the working method and tools. Research outcomes and their direction belong in the project's [changelog](../CHANGELOG.md).

- **Recheck changed work.** A retry now rechecks task eligibility and iteration identity. Checkpoints include data files and declared reproduction inputs and outputs. The [maintenance backlog](ROADMAP.md) preserves the old planning branch separately from the study queue.
- **Operate through an assistant.** Start from a prompt and use the [agent CLI](AGENTS-CLI.md) for bounded tasks, resumable checkpoints, Git-backed iteration gates, delegation budgets, diagnostics, model comparisons and reviewed upgrades. Existing native query responses remain available.
- **Fork from main.** Initialise a standalone research project with [one setup command](FORK.md). The optional worked study stays on a separate branch.
- **Compile and distribute.** Use the [publication guide](PUBLICATION.md) for HTML, Word, PDF, exchange formats, presentations, translations, offline archives, checksums and optional publication. CI exercises conversion separately from record checks.
- **Check the argument.** Review [references](bibliography.md), [reproduce analyses](verification.md), [compare revisions](explore.md) and [prepare independent reviews](panel.md). The history audit now distinguishes an inherited sample from a new iteration at the same path.
- **Resume work.** Start with branch state, reversals, active iterations and blockers. Use the work queue to separate independent tasks from decisions requiring the author.
- **Read evidence.** Search locally, discover headings and quote exact addresses. Trace premises before opening the arguments. Review linked proofs, challenges and source limits in pages. Reverse review shows additional parents and separates mentions from dependencies.
- **Review edits.** Compare working records and proofs against Git. A repeated context read can report a changed premise even when the displayed statement is unchanged. Recheck affected records manually.
- **Use other clients.** The [CLI reference](CLI.md) covers JSON, byte and optional token budgets, receipts, cursors, the launcher and read-only MCP. The default CLI needs no persistent index.
- **Start a project.** [Fork setup](FORK.md) selects an available iteration number, preserves inherited tags and removes example records by default. Existing projects keep their identity.
- **Prepare a release.** Closing checks the actual version branch and rejects an uninitialised template. Notes require entries for the current version. A tagged project missing its release section fails the release decision.

## Upgrade an existing project

Keep the project's own records, ledger, manuscript, metadata, analysis and changelog. Compare the tools, templates, tests, guides and workflows on a topic branch. Bring the CLI, query engine, graph, review and MCP modules across together. Merge README source changes into `tools/readme-template.md`. Preserve the project title and generated markers. Do not rerun fork setup.

Run `python research.py validate`, rebuild, inspect the diff and run both [release checks](ITERATIONS.md#release-checklist). Compare a known answer, an unanswered question and the impact of a changed assumption. Restart stale cursors and obtain fresh receipts when upgrading. A completed query does not certify the underlying argument.

The [Newton walkthrough](https://github.com/clickbytes/research-boilerplate/blob/research/newton/docs/WALKTHROUGH.md) supplies a worked example. Its historical records, proof checks and benchmark measurements belong to that example. Performance on another collection requires a separate measurement.
