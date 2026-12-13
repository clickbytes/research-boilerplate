# How ResearchGraph works

ResearchGraph answers questions about records in one checkout. Every result points to a file, section or field that a reader can inspect. The author decides what counts as evidence in the project.

## From files to a reading list

| Stage | Responsibility | Implementation |
| --- | --- | --- |
| Store | Markdown files hold metadata and sections. The ledger reserves record IDs. | [Record rules](RECORDS.md), [parser](../tools/records.py) |
| Connect | Build an in-memory view of records, links in both directions, mentions and cited proof sections. | [Graph](../tools/graph.py) |
| Select | Read exact addresses, rank search results, collect context or construct a review list. | [Retrieval](../tools/retrieve.py), [review](../tools/review.py) |
| Return | Apply a size limit, include omissions and provide a continuation where supported. | [Queries](../tools/query.py), [MCP](../tools/protocol.py) |
| Revisit | Compare local evidence with a Git revision or a retained response. | [Changes and receipts](../tools/delta.py) |
| Publish | Validate sources and regenerate the README, paper, brief and indexes. | [Build](../build.py), [generator](../tools/generate.py) |

Exact reads can open just the addressed file. Graph queries rebuild their view from the checkout. No search service or prebuilt database is required. The optional [launcher](../tools/launcher/) invokes the current project's runner. Only run code from a checkout you trust.

## Which links carry an argument?

Consider a question about a measured change. Its `answered_by` links identify the result and the iteration that tested it. The result's `assumes` links identify premises such as instrument calibration. Its `sources` identify observations or publications. The claim's proof or tests show where to check the reasoning.

Follow these links forward to inspect support. Follow them backwards from a corrected calibration to find results that need review. An ordinary mention may explain why the issue arose. A reconstruction can illustrate a mechanism. Neither establishes that the mechanism occurred. A cycle among premises leaves the derivation unresolved.

Use [the CLI guide](CLI.md) for addresses and output formats. See [reading strategies](OPTIMIZATION.md) for when to stop.

## What survives a session?

- Commit source records, evidence, reproducible analyses and regenerated views. Other readers can reconstruct the project from Git.
- A receipt in the ignored `.researchgraph/receipts/` directory stores fingerprints and scope. The client must retain the previous response. The writer lock coordinates local edits only.
- A review cursor records a position and fingerprint. The next call reads the checkout again. Restart after a stale cursor error. A detached checkout is scoped to its commit.
- Running a query never verifies an external publication or executes its cited tests. Record the checks you performed and any limitations before [handoff](WORKFLOW.md#hand-off-or-release).

## Extending the framework

Keep subject-specific assumptions, definitions and evidence in the project. For a new record kind, check or generated view, follow [the extension guide](FRAMEWORK.md#8-extending-it). Include a failing example and a passing example. Exercise a clean fork as well as a populated checkout. See [framework changes](FRAMEWORK-CHANGES.md) for upgrades.
