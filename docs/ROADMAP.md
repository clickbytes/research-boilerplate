# Framework maintenance backlog

The [resource manager review](RESOURCE-REVIEW.md) tracks observed failures,
containment tests and release criteria for concurrent experiments.

The [research lead skill plan](LAB-RESEARCH-PLAN.md) tracks portable startup,
timed recovery, evidence review and acceptance in disposable forks.

This is the disposition of the legacy planning snapshot [b89bc1c](https://github.com/clickbytes/research-boilerplate/commit/b89bc1cff5f1957d637e3f6e5f6d3f055352ec36). The old IDs below refer only to that snapshot. Do not allocate them in a fork or import planning records into a study. The template's own research queue stays independent.

| Legacy ID | Available now | Remaining work or disposition |
| --- | --- | --- |
| T-0002 | CI compiles HTML and PDF, checks the paper and retains draft artifacts. | Covered. See [publication](PUBLICATION.md). |
| T-0003 | Reader editions share the same records. | Consider multiple independent manuscript order files for supplements. |
| T-0004 | Bibliography rendering, metadata staging and citation checks. | Keep checking source coverage and locators before publication. |
| T-0005 | Record tables are generated. | High priority. Link numerical prose to a specific record or CSV cell, with explicit rounding and a failure on missing data. |
| T-0006 | Draft metadata and reader editions. | Explore a separate historical edition showing reversals and rendered page previews. |
| T-0007 | CI covers Windows and Linux with Python 3.10 and 3.13 and builds the draft. | Consider page images and a concise change report for reviewers. |
| T-0008 | Release self-tests, merge workflow, packages, optional Pages and draft deposits. | Add a PR preview of the release decision and notes. Live publication remains with the author. |
| T-0009 | Direct maintenance of a permanent next branch was retired. | Consider scheduled DOI, link and external checksum checks where the author permits network access. |
| T-0010 | Git revision comparisons and generated release notes. | Explore version suggestions and a structured status history. Keep formulation changes subject to author review. |
| T-0011 | [Pinned upgrades](upgrade.md) preserve project edits. | Decide whether to maintain a separate framework version. Until then use the exact source SHA. Research tags belong to research releases. |
| T-0012 | Synthetic migration tests and a separate worked study. | A migration of the recurrent-abiogenesis supplement still needs its own scope and acceptance evidence. |
| T-0013 | Independent [review panel](panel.md) and host-managed delegation. | Consider an opt-in PR referee for the brief and paper, with human triage before creating tasks. |
| T-0014 | Record IDs are local to the checkout. | Explore cross-repository citations pinned to an immutable revision, with validation of target identity and content. |

## Upstream conventions

Keep the reusable project on main, the historical study on research/newton and released version branches for provenance. Use short-lived branches for tooling. The author authorised the stabilisation work, merge commits after green CI, branch consolidation and repository settings. In the upstream repository, require a pull request, the four OS and Python checks and the document job before merging. Review release policy and automation separately in each fork. GitHub repository settings are outside the source tree.

Before removing a branch, compare its tip with main, check links and preserve unique work. The old findings proposal is covered by [record rules](RECORDS.md#record-significant-findings-before-handoff), the pull request template and agent guidance. Newton retains its own research records. Never merge its study into the generic template.
