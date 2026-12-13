# Records and evidence

## Choosing a record

| Kind | Folder | Contents | Changes allowed |
| --- | --- | --- | --- |
| claim | `claims/C-NNNN.md` | One statement, evidence, competing reading and falsifier | Status only. Append evidence. |
| question | `questions/Q-NNNN.md` | A fork, closure criterion and needs | Change status and append dated updates. |
| decision | `decisions/D-NNNN.md` | A reformulation, criterion, falsifier, definition or repository rule | Supersede with a later decision. |
| task | `tasks/T-NNNN.md` | An obligation | Change status with a line saying what resolved it. |
| source | `sources/S-NNNN.md` | A publication or dataset | Advance reading level as reading progresses. |
| iteration | `iterations/I-NNNN.md` | One question from prediction to decision | Fill in order. Fix the prediction before results. |

Use `python research.py new KIND "TITLE"` for the next identifier and template. Use `python research.py set ID FIELD VALUE` for a field change with rollback on validation failure. Never delete a record or reuse its ID.

Write metadata as one `key: value` per line. Use lowercase letters and underscores for field names. Lists use square brackets. Quote a literal title such as `"[draft]"` so it remains text. `new` takes options in `--field value` pairs. A rejected request leaves the ID available. If validation or regeneration fails during `set`, the tool restores the previous record and any views already changed by the operation. Concurrent `new` and `set` commands in one checkout use an OS lock in the ignored `.researchgraph/writer.lock` file. Retry a busy edit after the other writer finishes. This lock does not coordinate separate branches or manual edits. Use `python research.py validate` for diagnostics, or `python research.py show ID` to inspect a draft.

Give a task or question all its needs. Only `[data]` qualifies for unaided work. Include unresolved dependencies in `blocked_by` on questions. Keep the corresponding `blocks` links consistent.

## Claims

- Append evidence. Never reword a statement to earn a status. Mark an incorrect claim `refuted` or `withdrawn` and write a new one. Record a reformulation of the hypothesis as a decision.
- Record each model input as an `assumption` claim. List the assumptions behind a derived result in `assumes`. Never introduce a parameter solely to fit an expected outcome.
- Mark novelty `known`, `reformulation`, `unknown` before search, or `new` only after a documented search found no precedent. This establishes no priority.
- Add claims through records only. The manuscript table follows automatically. Trace every manuscript number to a record or a script listed in the [analysis guide](../analysis/README.md).

## Sources and numbers

- Record how far you read each source using `fulltext`, `abstract`, `extract`, `secondary` or `not read`. An abstract supports only its own words.
- Compare a claim to the portion read. Mark it `found`, `found in part`, `differs`, `not found` or `not compared`. Never guess. Presence and absence alone do not establish truth or falsity.
- Mark comparisons in one pass. Record gaps when found. Make corrections and fill gaps in separate passes.
- Give figures with denominator, unit and date. Give absences with search queries. Distinguish a measured negative from a missing observation. Repeated accounts of one observation count as one observation.

## Record significant findings before handoff

Before handing off research, including a review, side investigation or interrupted iteration, record any result that changes a conclusion, assumption, method or next experiment. Include informative failures, negative outcomes and inconclusive results. Use the existing iteration or review record for observations and methods, a claim for a checkable statement the evidence supports, a question for remaining uncertainty, and a decision for a changed approach.

Record why the finding matters, its evidence and limitations, the input and code revisions, and the command or method needed to reproduce it. Link related records. Keep predictions and preliminary observations identifiable. Give the reader the key record IDs and next question, or state that the work produced no significant findings.

## Responsibilities

The project analyses, verifies, drafts, keeps records consistent and proposes criteria and falsifiers. Examine suggestions as hypotheses. Report contrary evidence and name a discriminating measurement where two explanations fit. The author chooses scope and formulation and controls external contact and publication. Present these decisions in tasks of sort `decide` with options and costs.

## Optional findings index

The [clickbytes index](https://github.com/clickbytes/clickbytes) reads claim titles, types, statuses, novelty and the start of each Statement from `main`. Write titles that stand alone. Keep `tools/findings.py` and every key of `clickbytes-findings/1`. See [contract tests](../tests/test_findings.py).

For a claim intended for publication, run `python tools/findings.py`. Check the exported ID, path, title, status, novelty and statement. Put decisive scope limits early enough to survive truncation. Preserve preliminary claims and their actual status even when they do not qualify for a highlight.

Of the statuses in this template, the clickbytes Labs ranking considers `derived`, `reproduced`, `refuted`, `computed` and `checked` for claims other than assumptions. Choose status from the evidence. The index is optional.

Outside the clickbytes account, notifications require a `CLICKBYTES_INDEX` repository variable naming `owner/repo`. Sending requires `CLICKBYTES_DISPATCH_TOKEN`. Both are optional for build, test and release.
