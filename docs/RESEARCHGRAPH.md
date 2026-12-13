# ResearchGraph development plan

For work after M6, see the [optimization roadmap](OPTIMIZATION.md). It covers recursive evidence review, depth-sensitive results, selective reads and the criteria for introducing an index. The [first implementation task](../tasks/T-0004.md) records the original delivery.

**Purpose.** An agent should be able to answer a question about a local project, cite the right passage, find the limits of the answer and stop reading. Optimise the cost of the whole successful task. Newton supplies known answers and known traps. The project requires no new biography, historical sourcing or discovery.

**Scope** · [D-0004](../decisions/D-0004.md) · **First work item** · [T-0003](../tasks/T-0003.md) · **Test corpus** · Git snapshot `0a74f8a374b21798ff71e0d1b04377edfd07f2b4`

**Implementation update, 2026-12-13.** M0 through M6 have been exercised. See the [CLI guide](CLI.md) for the shipped interface and [evaluation report](../benchmarks/README.md) for measurements and limits. The default entry point is `python research.py`. The short `researchgraph` launcher is optional. The reusable template lives on `research/fork-bootstrap`. This branch holds the worked example. The engineering work has no scientific release number.

The original design and acceptance targets follow. The first example is a design sketch. The measured implementation returns 281 tokens for the budgeted question. The live comparison is too limited to guarantee a 30% saving across the workload.

## First acceptance test

Ask whether matching squares guarantees an undistorted copy. Start with [Q-0003](../questions/Q-0003.md). The user wants the model, both conclusions, and where to verify them. The agent should need one call.

```sh
researchgraph context Q-0003 --budget 300
```

This example combines the original statements with hand-selected links and metadata. It fits in 229 tokens with the encoding below, including the final newline. This is a feasibility check for the budget. The engine still has to discover the passages and links from the records, without a model or access to the answer key.

```text
Q-0003 answered | Can a pair of square grids alone guarantee an undistorted copy?
C-0012 assumed | For the reconstruction, take two finite rectangular arrays of congruent square cells, with the same row and column counts and corresponding axes. Within each grid the cell side is constant and positive. Map each point into its corresponding closed cell, respecting shared boundaries.
C-0013 derived | If every mark keeps its fractional horizontal and vertical positions inside its square, every distance is multiplied by the ratio of the two cell sides.
  assumes C-0012 | proofs/grid.md#exact-transfer | tests/test_grid.py::test_similarity
C-0014 derived | Matching cells alone permits a continuous copy in which two equal adjacent horizontal segments acquire lengths in the ratio one to three.
  assumes C-0012 | proofs/grid.md#cell-correspondence-alone | tests/test_grid.py::test_distortion
Q-0003#where-it-stands | Neither result dates the instruction or attributes a proof to Newton.
complete | 1 optional record omitted | more I-0002#method | o200k_base
```

A response with only the positive theorem fails. A response claiming that Newton proved the theorem fails. For the first task the existing CLI's file-level proof location plus the individual test names suffice. The candidate should link directly to each proof section. A user asking for the proof itself should receive the selected proof section. A pointer alone would then fail. Test each intent separately.

## What we can already measure

[Reproduce the measurements](../benchmarks/measure_reads.py) from a checkout containing the pinned commit. The script reads a temporary Git archive of that snapshot and uses an isolated tokenizer. The first run may download the package and vocabulary. The normal project build keeps its standard-library-only contract.

```sh
uv run --no-project --with tiktoken==0.12.0 python benchmarks/measure_reads.py
```

Measured on 2026-12-13 with `o200k_base`, LF-normalised text, counting each read independently. These are returned text sizes. No agent, tool schema, prompt, retries or model output are included.

| Read on the frozen fixture | Tokens | Interpretation |
| --- | ---: | --- |
| `AGENTS.md` | 3,206 | Report separately when injected by the host. Count it once if the host actually sends it once. |
| `build/BRIEF.md` and `research.py work` | 1,722 + 265 | The existing startup path already costs 1,987 tokens before Git status and a targeted read. |
| `show C-0008` or `context C-0008#argument` | 332 or 59 | The requested passage is identical. Exact selection already exists. Preserve it. |
| Grid question, two theorems and shared premise | 92 + 140 + 138 + 60 | Four existing CLI calls return 430 tokens. The script specifies their order. |
| Complete timeline or cutoff at 1661 | 430 or 29 | Different scopes. Do not claim a saving by changing the question. |

The most promising changes are to avoid repeated startup reads, return the relevant dependencies in one call, and avoid sending the same evidence again after a small edit. A database by itself saves no model tokens.

## How to decide whether a change helps

1. **Freeze the task before tuning.** Each case records a fixture hash, prompt, starting knowledge, permitted tools, required facts, acceptable evidence addresses, forbidden conclusions and a stopping rule. Keep expected answers outside the project visible to the agent. Exclude test cases, transcripts, generated reports and this plan from the index. Use a separate evaluator directory during live trials.
2. **Compare like with like.** For the same prompt and starting state, run ordinary scoped file search and reads, the existing CLI, then the candidate. Treat a full repository dump only as a diagnostic. Use the cheaper successful baseline per case. Provide IDs only on tasks where a user would know them. Discovery cost belongs to the task.
3. **Check the answer before counting it as a win.** Verify required facts and links, provenance, all material qualifiers and the absence of forbidden claims. Check both the retrieved evidence and the final answer. A correct guess without evidence fails. Timeouts, omissions, empty results and retries stay visible. A new correctness failure blocks acceptance.
4. **Account for the whole interaction.** Keep separate counters for input, cached input, output, tool definitions, requests, results, errors and repeated context. Use provider-reported usage when available. Do not add a transcript estimate to a reported total. Record CLI-only counts separately. Track calls, bytes, cold and warm latency, and cost per correct task including failed attempts.
5. **Keep the evaluation independent.** Run each agent variant in a fresh session with the same model, tools other than the tested interface, settings and retry limit. Rotate run order. Separate cold-start from follow-up tasks. Run at least three paired trials per case for the first live comparison. Publish the raw per-case figures locally alongside median and worst cases. Hold out a renamed and reordered fixture with different identifiers and a changed premise. Do not tune against it.

**Proposed targets, pending the first baseline.** Require every deterministic case to pass. For the grid task, aim for a complete one-call response within 300 output tokens. For multi-record tasks, target a median reduction of at least 30% in total tokens against the cheaper correct route. For an exact lookup, allow no extra call and at most 10% more returned text than the current selector. Explain every regression. Do not claim end-to-end savings until live trials pass. If a target is missed, retain the cheaper safe route and record the reason.

For paired successes compute `1 - candidate_tokens / baseline_tokens` per task before taking the median. Separately report total tokens across all attempts divided by correct completions. Zero correct completions is a failed run. Never average away a wrong answer about a counterexample or a source.

## Corpus and test cases

| Case | Start | Required behaviour |
| --- | --- | --- |
| Resume | Fresh session, no ID | Return scope, changed state, urgent reversals, blockers, next actionable work and a drill-down route. Compare with the existing startup rules. Test both the frozen study and the engineering task below. |
| Exact read | `C-0008#argument` | Return the unaltered section, ID, status and S-0004. A missing or ambiguous section must not fall back to the whole file. |
| Discovery | “Why might a copy look stretched?” | Find the grid question or counterexample without an ID. Return bounded matches, with a reason for each match. |
| Evidence | Q-0003 | Meet the first acceptance test above. Count the shared premise once. |
| Reverse impact | Change C-0012 in a disposable copy | Find C-0013 and C-0014 as direct dependents. Explain Q-0003 as a review candidate. Keep C-0008 as historical evidence. No automatic refutation. |
| Disagreement | Q-0004 | Preserve C-0009 and C-0010, distinguish the two administrative events and keep the original-register check open. Repetition in C-0011 adds no independent register observation. |
| Date boundary | Full timeline, then 1661 cutoff | The current cutoff yields C-0006 alone. Never infer that all other events failed to occur. Test open intervals and a retrospective account separately. |
| Tiny budget | Same grid prompt with an insufficient cap | Report missing essential evidence or fail compactly. The result cannot count as a complete answer. |
| Incremental edit | Previous receipt, then an edited premise, a rename and a deleted file | Return changed passages, invalidations and affected IDs. Verify parity with a clean rebuild after each edit and after switching branches. |
| Known result replay | Synthetic orbital example derived from the scope of Q-0002 | Supply the circular premises first. A proof for an ellipse is unavailable at that stage. Add the separate argument later. Prevent leakage through reverse edges, generated views, caches, file names and search snippets. |

For the engineering resume case pin a second revision containing D-0004 and T-0003. The current `work` list mixes ten historical data questions with one engineering task. Given the intent “continue reducing retrieval cost”, `start` must surface that task and its decision. Keep other work discoverable through counts and links. The original snapshot predates that decision and must never return it.

Use the existing grid records first. Introduce a tiny synthetic orbital fixture only when testing staged visibility. For the circular case the evaluator expects the substitution of a period law into the circular acceleration formula. The evaluator must reject extending that argument to an eccentric orbit without further premises. Provide the inputs directly in the fixture. No external research is needed.


## CLI contract

Use one local entry point, `researchgraph`. Keep `python research.py` for current workflows and as a compatibility adapter. The ordinary path is **find → context → get**. Skip discovery when an ID is supplied. Stop as soon as the task is answered.

The [fork workflow](FORK.md) remains one command, `python init.py --fork`. A clean clone must support the new read commands through `python research.py` immediately after setup, without installing a package, creating a database or setting credentials. The short `researchgraph` name is an optional installed entry point. Keep the Newton corpus, calibration snapshot and answer keys on the example branch. Port reusable tool changes and domain-neutral tests independently to the template.

| Proposed command | What comes back by default |
| --- | --- |
| `researchgraph start --budget 400` | Scope, branch and working state, important reversals, next item, blockers, omitted counts. Accept optional `--focus "retrieval cost"` to rank relevant work. Replace repeated startup reads only after parity is verified and the repository instructions are updated. |
| `researchgraph find "grid distortion" --limit 5` | Ranked addresses, short titles, status and match locations. Exact ID, title and section hits outrank body mentions. No full records. |
| `researchgraph get C-0008#argument C-0013@status` | Exact requested sections or fields, in order. Batch reads share metadata. A whole-record request remains explicit. |
| `researchgraph context Q-0003 --budget 300` | Question, relevant answer records, shared assumptions, evidence locations, limitations, competing readings and omissions. |
| `researchgraph impact C-0012 --depth 2` | Deduplicated reverse dependencies, shortest labelled paths and review candidates. Separate mere mentions. |
| `researchgraph changes --since HEAD` | Working changes mapped to affected sections and dependents, including unstaged and untracked inputs. A receipt can narrow a follow-up to material already seen. |
| `researchgraph timeline --from 1659 --to 1661` | Events whose intervals overlap the inclusive window. Add `--as-of YEAR` to require both upper dates to be known and no later than the cutoff. |
| `researchgraph status`, `sync`, `validate` | Index health, explicit refresh and consistency diagnostics. Ordinary reads should require no prior manual sync. |

Keep `show`, `work`, `stat`, `new`, `set` and `check ID` available. Validation is read-only. Running evidence with `check ID` is a separate, explicit action in a trusted checkout. Keep `python tools/findings.py` and the keys of `clickbytes-findings/1` intact. Findings, the paper, the brief and the timeline are projections. Index their canonical inputs once.

### What the agent sees

- Default to concise UTF-8 text with stable order and no banners. Offer `--json` with a versioned schema for clients. Keep diagnostics off stdout. Preserve caller-supplied order for exact reads. Distinguish invalid requests, unknown addresses, ambiguous matches and an empty search.
- Use `ID`, `ID#section` and `ID@field`. A linked proof section such as `proofs/grid.md#exact-transfer` is also an exact `get` target. Restrict paths to indexed evidence inside the project, including after resolving symlinks. Derive stable keys for schema sections from a central registry. Retain the current heading slugs as aliases. Only add an explicit fragment ID when a passage must survive a rename or move. Reject collisions and dangling targets. No blanket manual annotation of Markdown.
- A context result carries addresses, role, status, reading level when relevant, source or proof locator, omitted counts by reason and the cheapest next read. JSON also carries the content revision, completeness, accounting method and any continuation. Never use a partial quotation as an unqualified conclusion.
- Reserve space for provenance, limitations, unresolved conflicts and the completion flag before adding optional neighbours. Prefer whole sections to arbitrary cuts. If critical items cannot fit, report what is missing and how to continue. If even that cannot fit, return an explicit failure. Do not silently drop a counterexample to satisfy a numerical limit.
- Apply `--budget` to the final serialised response, including metadata. Pin the selected encoding, count locally and report it. Offer `--max-bytes` for a dependency-free bound. Without a local tokenizer, reject an exact token request with a useful alternative. No downloads during retrieval. Unbounded `get` is exact. A bounded exact read that cannot fit must say so.
- Make continuation and reuse opt-in. A short receipt identifies the project, schema, query scope, revision and hashes of returned passages. A client may supply it with `--since-receipt`. Return changed text, invalidations and an explicit list of reused IDs. On a mismatched project, stale scope or lost receipt, request a fresh read. Never assume that another session remembers a passage.

## Implementation boundaries

**One engine.** Extend the current parser in [records.py](../tools/records.py), route queries through one Python API, and keep [the CLI](../tools/cli.py), [the timeline](../tools/timeline.py) and [findings](../tools/findings.py) as consumers. Start with an in-memory reference implementation. The result must be deterministic and explainable without a model, embedding service or network.

**One graph.** Retain the six current record kinds. Index records, sections, fields, file locations, status and typed edges. Use `assumes`, `answered_by`, `sources`, `question`, `reconstructions`, `supersedes` and the existing file evidence before adding fields. Derive inverse edges. Keep validating existing mirrored fields while they remain in the file format. An ID in prose creates a mention only. Protect traversal against cycles. A link to a source never upgrades its reading level. A new record kind needs a failing case and a migration test.

For example, follow `Q-0003 → answered_by → C-0014 → assumes → C-0012`. Resolve the proof fragment from the link in `C-0014#evidence` and check its file against `C-0014@proof`. The reverse of `C-0008 → reconstructions → C-0014` explains why the exercise exists. It supplies no proof. A finding links back to the same claim ID, so a change of status propagates through the existing generator.

**One retrieval path.** Resolve the project and snapshot. Apply visibility before ranking, traversal, snippets and counts. Collect the required evidence for the requested intent. Deduplicate by address and content hash while keeping every distinct provenance path. Order deterministically and pack the final response. A graph change marks an item for review without changing the historical record.

**One disposable index when justified.** If the reference implementation misses latency targets on larger local fixtures, add a per-project SQLite cache under an ignored directory. Store hashes, schema version, locations, typed edges and full-text search data. Include working-tree edits. Detect deletes, branch changes, parser upgrades and stale caches. Use an atomic refresh and compare results with a full rescan. Index speed is measured separately from returned tokens. Local Markdown remains authoritative.

**Separate time axes.** An event window, documentary cutoff and Git revision answer different questions. Replay a known result from isolated fixture snapshots with future records absent. A date-filtered list alone cannot prevent an answer from leaking through a current introduction or proof file.

**Thin MCP adapter.** Start read-only over local stdio with `find`, `get`, `context` and `impact`. Reuse the same result model and limits. Count tool schemas in the live test. Add further tools only when a measured task needs them. Never run evidence, write files or contact a remote through a retrieval call.

## Follow-up verification

The [evaluation report](../benchmarks/README.md) records the costs of starting a session, following up after edits, discovering section names, paging large results and tracing evidence. The [CLI guide](CLI.md) is the current interface. The original targets and calibration below are preserved for comparison. [Draft tests](../tests/test_drafts.py) exercise failed and interrupted edits. [Depth tests](../tests/test_depth.py) cover long chains, shared premises and circular support.

## Delivery sequence

Each milestone ends in a reviewable change, its test and a before/after measurement. Keep tool changes separable from the Newton fixture. Run `python build.py --check` and the relevant tests before committing. Follow the repository's full suite and release rules. No release, external publication or programme hypothesis is part of this plan.

| Step | Deliverable | Exit condition |
| --- | --- | --- |
| M0 · Calibration | Pin the current corpus and measure existing reads. | The script above reproduces the table. Done for returned text only. |
| M1 · Evaluation | [T-0003](../tasks/T-0003.md). Define prompts, evidence checks, negative controls and held-out variants. Start with the grid and missing-counterexample cases. | The evaluator accepts the complete existing route and rejects a shorter incomplete route. Preserve the baseline transcripts outside search. |
| M2 · Addresses and graph | Single-pass Markdown loader, unique section and field addresses, inverse edges, batch `get`, labelled `impact`. | Resolve the existing grid paths. Detect collisions and broken references. A mention cannot create a logical dependency. |
| M3 · First usable CLI | Add bounded `context`, `find` and `start` over the reference graph. Keep compatibility commands. | One-call grid test, exact selector parity and disagreement test pass. Measure cold-start parity before changing startup instructions. This is the first usable checkpoint. |
| M4 · Repeat work | Add `changes`, explicit receipts, range filters and the isolated orbital replay. | No stale or future evidence after an edit, branch switch, missing cache or stage change. Repeated reads show a measured benefit. |
| M5 · Scale | Time the same cases on the real fixture and synthetic copies with remapped IDs, including unrelated records. Add SQLite only if the measurements warrant it. | The number of returned passages stays bounded as irrelevant data grows. Cached and uncached results agree. Publish latency figures locally. |
| M6 · MCP and distribution | Compare local MCP and CLI sessions. Verify a fresh fork, another subject, Windows and Linux, empty state and compatibility with generated outputs. | Report quality, total tokens and failures by route. Keep CLI as the default if MCP adds cost. Decide on packaging only after the clean-fork test. |

**Implementation record.** The harness rejects the missing counterexample and five other negative controls. The engine has no persistent search database. The isolated replay, scale checks, local reader comparisons, packaged launcher and clean-fork exercises are documented in the [report](../benchmarks/README.md). Historical research and new record families remain outside the scope of this exercise.
