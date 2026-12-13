# ResearchGraph evaluation

The [depth probe](../docs/OPTIMIZATION.md#what-changes-with-depth) measures when another step reveals a premise, changes a review path or adds no information. It supplies the baseline for the [next evaluation](../tasks/T-0015.md).

The [CLI guide](../docs/CLI.md) covers the reusable tools. The [plan](../docs/RESEARCHGRAPH.md) defines the acceptance criteria. These exercises belong to the example branch. Run them from a full checkout of `research/newton`. A fork can use the tools without installing any benchmark dependencies.

## Session startup

[T-0006](../tasks/T-0006.md) measures the reads required by the repository for a new session. Run `uv run --no-project --with tiktoken==0.12.0 python benchmarks/startup.py` from the checkout root. The script replays three frozen projects with the old and current rules. It checks version, branch, changes, decision, reversals, author input, queue counts and the engineering priority where present.

| Frozen records | Previous start | Compact start | With record guide | With all three guides |
| --- | ---: | ---: | ---: | ---: |
| Template with example · `0a3e0d5` | 3,895 | 820 | 1,760 | 2,826 |
| Newton · `fd49597` | 5,196 | 861 | 1,801 | 2,867 |
| Open engineering work · `6b792f9` | 5,216 | 863 | 1,803 | 2,869 |

These are returned tokens in `o200k_base` after the [draft checks](../tasks/T-0012.md) and updated instructions. The previous route reads AGENTS.md, the brief and `work`. The current route reads AGENTS.md and `start`. Both inspect `git status --short --branch` on clean disposable checkouts. The repository instructions count once per session, dropping from 3,206 to 640 tokens. Reading the record, iteration and delegation guides adds 940, 618 and 448 respectively. If the host already supplied the instructions, the Newton reads alone cost 1,990 and 221 tokens. The short Git hash may change these totals by a few tokens after edits.

The compact route keeps the first priorities. It does not display the full queue or the entire brief. These costs exclude task-specific evidence, host instructions, model output and any further reads. An actual fork after setup is covered by [fork tests](../tests/test_fork.py), including its uncommitted changes and both records awaiting the author.

## Search follow-up

[T-0005](../tasks/T-0005.md) compares the revised search with commit `73d6f1e` on the same frozen study. Run `uv run --no-project --with tiktoken==0.12.0 python benchmarks/navigation.py` from the checkout root. The test checks the actual CLI output, including the first-page continuation and the exact proof body. Counts are returned text only, one call per row.

| Request | Earlier tokens | Current tokens | Required result |
| --- | ---: | ---: | --- |
| `find "Why might a copy look stretched?" --limit 5` | 130 | 71 | Include Q-0003 and C-0014. Keep the unrelated water clock off the first page. |
| `find C-0008#argument` | 135 | 20 | Only the requested section |
| `find C-0012` | 136 | 18 | Only the specified premise |
| `find C-0013@status` | 122 | 18 | Only the status address |
| `find proofs/grid.md#exact-transfer` | 146 | 10 | Only the proof address |
| `get proofs/grid.md#exact-transfer --body` | 270 | 270 | Verbatim Markdown including the equations |

Earlier search results failed the stricter relevance checks. These reductions describe the cost of the new response. They do not measure whole-session savings. On this discovery query the first page now costs the same as the scoped file search. Reading all the lower-ranked hits adds another call. The original measurements below and the reader panel remain a record of the earlier implementation. The model trials predate the change to search and the additional MCP offset parameter.

## Repeat reads with evidence review

[T-0007](../tasks/T-0007.md) replays five `context Q-0003` reads on two disposable copies of `762d1f6`. Run `uv run --no-project --with tiktoken==0.12.0 python benchmarks/warm.py`. Each route keeps the latest receipt. The script compares the initial reply to the full context, verifies the changed premise and checks the exact records needing review after each edit.

| Step | Full context each time | Earlier receipts | Current receipts |
| --- | ---: | ---: | ---: |
| Initial context | 276 | 290 | 292 |
| Repeat | 276 | 76 | 24 |
| Change C-0012 | 277 | 124 | 150 |
| Change the exact transfer proof | 277 | 81 | 93 |
| Repeat | 277 | 81 | 21 |
| Total | 1,383 | 652 | 580 |

These are observed tool responses in `o200k_base`. Receipt hashes depend on the checkout. The previous tool showed the new premise but missed both review paths and did not distinguish an edited proof from an unchanged selection. The new response names C-0013, C-0014 and Q-0003 after the premise edit, and only C-0013 and Q-0003 after the proof edit. The proof text itself still requires an exact read. Full reads alone cannot signal a change to the contents behind a stable citation.

The short acknowledgement assumes the previous answer remains available. The measurements exclude requests, reasoning, any extra evidence reads and model output. Use an exact read when the desired address is already known. The earlier model trials below predate these changes.

## Repeated selections

Run `uv run --no-project --with tiktoken==0.12.0 python benchmarks/reuse.py` to replay [T-0014](../tasks/T-0014.md) on the published Newton checkout `c6ca4e3`. Both versions receive the same records. The script checks the first responses and the number of passages retained by the client. The last two cases reuse the premise and proof edits above and check the exact review targets.

| Follow-up | Previous body | Current body | Previous total | Current total |
| --- | ---: | ---: | ---: | ---: |
| Same three search hits | 31 | 8 | 43 | 21 |
| Same three statements | 23 | 8 | 36 | 25 |
| Same work queue | 66 | 8 | 78 | 22 |
| Same timeline | 57 | 8 | 72 | 22 |
| Same trace of Q-0003 | 27 | 8 | 41 | 22 |
| Same impact of S-0004 | 37 | 8 | 51 | 25 |
| Changed premise of Q-0003 | 133 | 108 | 149 | 123 |
| Changed proof of Q-0003 | 80 | 48 | 93 | 63 |

Values count `o200k_base` tokens in the second or later response. The body excludes the receipt line. Totals include it and vary with the checkout path and resulting hash. These savings require a retained response. The initial read, request and model output are outside this comparison. JSON keeps the explicit list of addresses. [Page tests](../tests/test_pages.py) also change an unseen search hit, reorder work and invalidate a passage.

## Looking up a section name

[T-0008](../tasks/T-0008.md) measures a reader who knows the record ID or proof file but needs to discover one section. Run `uv run --no-project --with tiktoken==0.12.0 python benchmarks/outline.py` to replay `8cd0dc7`. The script reads an outline, looks up the expected key, then compares the exact body with the original file.

| Target | Full read | Outline | Selected body | Two reads combined |
| --- | ---: | ---: | ---: | ---: |
| C-0013 falsifier | 218 | 34 | 27 | 61 |
| I-0002 prediction | 517 | 22 | 86 | 108 |
| Exact transfer in the grid proof | 684 | 24 | 270 | 294 |

These are returned tokens in `o200k_base`. The evaluator knows the correct target. No model selected a key. The comparison excludes request costs and uses a full file or record as its baseline. A targeted heading search can be cheaper. When the complete address is known, skip the outline.

## Bounded result lists

[T-0009](../tasks/T-0009.md) compares JSON rendering with `76e0ddf` on synthetic ranked hit lists. Run `python benchmarks/packing.py` from the checkout root. The script checks exact output equality, the next offset, the final newline and that one more row would exceed 1,024 UTF-8 bytes.

| Input hits | Earlier serializations | Current serializations | Hits returned | Response bytes |
| ---: | ---: | ---: | ---: | ---: |
| 500 | 489 | 8 | 12 | 960 |
| 2,000 | 1,989 | 8 | 12 | 961 |

Median rendering time over three local Windows runs at 2,000 hits fell from about 500 ms to 0.09 ms. This isolates the final rendering step and excludes startup, graph construction, ranking and tokenization. Output costs are identical. Paging `work` is a separate way to limit what reaches the reader. Its [tests](../tests/test_pages.py) cover completeness across group boundaries, mixed changes and reuse under a size limit.

## Known addresses at scale

[T-0010](../tasks/T-0010.md) compares `get C-0013#statement C-0012@status` with the same call on an explicitly loaded fresh graph. Run `uv run --no-project --with tiktoken==0.12.0 python benchmarks/direct.py`. The output is byte-identical across the two routes at all sizes.

| Records | Full snapshot reads | Direct reads | Full median ms | Direct median ms |
| ---: | ---: | ---: | ---: | ---: |
| 39 | 40 | 2 | 14.0 | 0.87 |
| 390 | 400 | 2 | 131.3 | 0.95 |
| 1,950 | 2,000 | 2 | 639.6 | 0.99 |

These are three samples per size on Windows, excluding interpreter startup. File reads include cited proofs on the full route. Every response is 207 bytes, so this improvement saves local work with the same returned text. JSON, receipts, direct proof addresses and graph queries still need a full snapshot.

## Navigating support

[T-0011](../tasks/T-0011.md) asks for a map of linked records and verification locations without the argument. Run `uv run --no-project --with tiktoken==0.12.0 python benchmarks/trace.py` against the frozen `34837ec` example. All three routes must expose the same links, statuses and locations.

| Navigation task | Context and missing fields | Batched get with IDs known | Trace |
| --- | ---: | ---: | ---: |
| Q-0003 results, shared assumption, proof sections, tests and iteration | 309 | 208 | 99 |
| C-0008 source, reading level, comparison mark and separate reconstructions | 206 | 62 | 34 |

These are returned tokens in `o200k_base`. The batched read gets the related IDs and field names in advance. The other routes start from one ID. The trace neither quotes the claims nor supplies enough evidence to decide them. For substantive questions use `context`. The MCP server now offers both `outline` and `trace`, so the schema costs from the earlier model trial below cover a smaller tool list.

## Reverse paths

[T-0014](../tasks/T-0014.md) compares `impact --paths` with the default text returned by `impact`. Run `uv run --no-project --with tiktoken==0.12.0 python benchmarks/impact.py`. The expanded route reproduces the previous text format. For every row, the script follows the compact links and verifies the reconstructed response byte for byte, including order, labels and status.

| Input | Rows | Full tokens | Compact tokens | Full ms | Compact ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Newton `0a74f8a`, C-0012, depth 2 | 5 | 88 | 78 | 0.263 | 0.258 |
| Newton `0a74f8a`, S-0004, depth 2 | 7 | 117 | 102 | 0.255 | 0.261 |
| Synthetic chain of 10 claims | 9 | 306 | 126 | 0.259 | 0.252 |
| Synthetic chain of 100 claims | 99 | 25,641 | 1,386 | 0.605 | 0.345 |
| Synthetic chain of 500 claims | 499 | 628,241 | 6,986 | 7.609 | 0.739 |

Tokens count returned text including the final LF in `o200k_base`. Times are Windows medians over seven batches of ten queries on an already loaded graph. The small Newton timings are close. Deep chains expose the cost of repeating a growing path on every line. They are stress tests and do not estimate typical conversation savings. JSON, receipts and `changes` retain expanded paths.

## Deep and circular assumptions

[T-0013](../tasks/T-0013.md) reproduces the former recursion failure with 1,100 linked claims. Run `python -m unittest tests.test_depth`. The unbounded response now includes each premise once, in dependency order. A 300-byte request for this chain fails with an explicit size diagnostic. A circular path remains available for inspection in `trace` and cannot become a completed `context` answer. The 35 existing comparison routes and six negative controls still pass.

## Decision

Use the local CLI by default. Start with `get` for known addresses and `context` for a question involving multiple records. Use a receipt when changes are unknown and the listener retains the previous response. Prefer direct display of `get ADDRESS --body` for exact quotations. Keep the read-only MCP adapter optional. A specific scoped file search can beat general discovery.

**The proposed 30% whole-session saving is unproven across the entire workload.** The median reduction was 40.7% across three multi-record tasks with at least one successful comparison. Three further multi-record tasks lacked a successful alternative in this trial. Only two tasks had three paired successes each. This small, local reader experiment cannot establish the savings of a different agent, model or conversation.

## Evidence returned by the tools

Measured 2026-12-13. Each read is LF-normalised and counted separately with `o200k_base` using tiktoken 0.12.0. [Per-route calls, tokens, bytes, timings and outcomes](results/reads.csv) include the scoped file route. The baseline uses the cheaper correct route. Dashes indicate no equivalent command.

| Case | Files | Earlier CLI | ResearchGraph | Observation |
| --- | ---: | ---: | ---: | --- |
| Grid question | 951 | 430 | 281 | One read replaces four. Both results, shared premise, proof anchors, tests and attribution limit survive. |
| Renamed grid, reordered links and different premise | 955 | 433 | 283 | The first implementation exceeded the cap. The final one selects the latest dated update on answered questions. |
| Exact argument | 332 | 59 | 59 | Same passage and metadata. |
| Proof section | 270 | — | 278 | The address adds eight tokens. `--body` returns the identical 270-token passage. |
| Discovery | 71 | — | 130 | A targeted title search is cheaper. Ranked results include status and reasons. |
| Reverse impact | 88 | — | 88 | One call includes review, historical and mention paths. |
| Disagreement | 1360 | 837 | 644 | Both dates remain visible. Original-register verification stays open. |
| Both timeline views | 1387 | 459 | 478 | The second view names the witness rule and qualifying count to avoid confusion between the two views. |
| Resume the study | 1081 | 2331 | 167 | Includes the decision and actionable address. |
| Resume engineering | 1012 | 2420 | 127 | Scoped to retrieval cost. |

All 35 route checks passed, including a deliberate refusal at 30 tokens and six separate negative controls. The 1,987-token calibration in the plan covered only the brief and work list. The broader resume trial also retrieves the relevant decision. Neither number includes host-injected instructions. The repository's full session instructions remain in force.

## Local model trials

The host selected the same validated paths used above. It sent the task, tool descriptions, requests and outputs to a local Qwen3-4B Q4_K_M reader. The model produced the final answer in a common per-task JSON format. Three fresh trials per route rotated order, using seeds 110–112, temperature 0.15, thinking off, no retries and no conversation between cases. The final comparison batches each route's reads in one input, so older multi-call routes pay no repeated-context penalty. MCP tools were listed and called over stdio on an isolated copy. The harness required their text to match the CLI. The model saw the full tool definitions. CLI descriptions were short usage strings.

The [reader panel](results/reader.csv) contains 90 trials. Its unit is the local model's reported prompt plus completion tokens. Cached tokens are a subset of input. The evidence column uses a different tokenizer for diagnostics and is never added to usage. Errors stay in the denominator of cost per correct answer through the total spent on all attempts. The host supplies no repository-wide instructions in these experiments. This is a controlled reader comparison, with no autonomous shell access.

| Route | Correct / attempted | Median tokens | Worst | Tokens spent per correct answer |
| --- | ---: | ---: | ---: | ---: |
| Scoped files | 13 / 27 | 1455 | 2097 | 2448 |
| Earlier CLI with file fallback | 6 / 18 | 1240.5 | 2957 | 4783 |
| ResearchGraph CLI | 24 / 27 | 459 | 1185 | 686 |
| MCP | 15 / 18 | 852.5 | 1464 | 1084 |

Routes cover different tasks. Compare costs only for matching task and seed where both answers passed. Each pair uses the cheaper correct baseline. Calculate the reduction within each pair, the median per case, then the median across multi-record cases.

| Paired case | Valid pairs | Baseline → CLI | Median change in usage |
| --- | ---: | ---: | ---: |
| Grid | 3 | 956 → 761 | −20.4% |
| Disagreement | 3 | 1997 → 1185 | −40.7% |
| Resume study | 1 | 1586 → 459 | −71.1% |
| Discovery | 3 | 289 → 365 (medians) | +26.3% |
| Exact argument | 3 | 310 → 313 | +1.0% |

No correct baseline answer became incorrect on the candidate. Impact, engineering resume and cutoff had no correct baseline in the scored panel. Exact proof transcription failed on every route, including the candidate. The model changed Markdown or mathematics. A direct section read passed exact comparison. Bypass the model for delivery of that text. MCP added a median 279.5 tokens per matched attempt versus CLI, including its schemas.

**Limits of the trial.** The grading script checks required fields, IDs, key facts and exclusions. It cannot certify every sentence. The small model sometimes confused reading levels, branch state and the status of an uninspected register. Earlier exploratory runs had 21 truncated answers in 90 free-form trials and 33 instances of stopping early in 90 stepwise trials. The structured panel is reported separately. After inspecting the first structured outputs, labels and the ordering of limitations were clarified. In particular the model mistook an optional omission for a missing register check. We reran all four routes for that case and retained unchanged cases after verifying their inputs. Treat the results as development measurements. The remapped case also exposed a budget failure during development. A fresh subject is needed for an independent generalisation estimate.

### A second turn after one premise changes

The [two-turn panel](results/followup.csv) uses three trials per route. Each first turn identifies the claims using the premise. The second asks for the new grid dimensions and both claim IDs. All counts include the earlier messages sent again on the second turn.

| Route | First | Second | Total | Correct pairs |
| --- | ---: | ---: | ---: | ---: |
| Files | 828 | 1129 | 1957 | 0 / 3 |
| Earlier CLI with exact follow-up | 472 | 598 | 1070 | 3 / 3 |
| Repeat full context | 400 | 798 | 1198 | 3 / 3 |
| Use a receipt | 423 | 652 | 1075 | 3 / 3 |
| Context then exact section | 400 | 526 | 926 | 3 / 3 |

When the changed ID is known, the precise follow-up saved 13.5% against the successful earlier CLI. A receipt costs slightly more than that baseline. For a repeated context read, the tool-only measurement was 288 tokens with a receipt, 74 with no change, and 125 after editing one premise compared with 277 for the full updated output. Receipt hashes vary by checkout.

## Scale and isolation

Five Windows runs per size, in milliseconds, shown as median / maximum. This earlier run rebuilt the graph on every query. [Known-address lookups](#known-addresses-at-scale) now have a separate direct route. Timings below separate rebuilding from querying an already loaded graph and exclude interpreter startup. The independent copies have remapped identifiers and proof paths.

| Records | Full scan | Context on loaded graph | Search on loaded graph | Context tokens |
| ---: | ---: | ---: | ---: | ---: |
| 39 | 17.35 / 20.53 | 0.70 / 1.22 | 2.57 / 3.00 | 276 |
| 390 | 101.41 / 138.61 | 0.60 / 0.95 | 14.24 / 14.83 | 276 |
| 1950 | 509.99 / 569.54 | 0.54 / 0.86 | 68.21 / 76.07 | 276 |

The unbudgeted response omits the encoding label. Its text was identical at every size. Search stayed within five hits. There is no evidence that SQLite would reduce output tokens. Keep the reference implementation and consider an index if repeated half-second scans become a practical problem. Read commands persist only explicit receipts. Local edits also use a writer lock. Disposable Git fixtures test edits, renames, deletions, branch switches and missing or corrupt receipts. The isolated orbit replay tests the circular substitution, the separate later argument and absence of future records through search, reverse links, proof access and stale generated files.

## Reproduction

Use the [walkthrough clone command](../docs/WALKTHROUGH.md#open-the-example) to fetch the full history of both research branches. The startup comparison reads a snapshot from `research/fork-bootstrap` as well as snapshots from `research/newton`. A ZIP download lacks the Git objects, and a shallow or single-branch clone may lack some snapshots.

Use an external output directory for transcripts. The commands below assume an empty working directory for the output paths and a shell variable `OUT` pointing to it. Run the scripts from the checkout root. The optional tokenizer needs an initial download of its vocabulary. No external model service is used.

```sh
uv run --no-project --with tiktoken==0.12.0 python benchmarks/measure_reads.py
uv run --no-project --with tiktoken==0.12.0 python benchmarks/evaluate.py --output "$OUT/reads.json"
uv run --no-project --with tiktoken==0.12.0 python benchmarks/scale.py
python benchmarks/replay.py
python build.py --check
python build.py --test
```

For the reader comparison set `SERVER` to a trusted local llama-server executable and `MODEL` to the GGUF file. The run used llama.cpp build 13171 on an RTX 3070 Ti and Qwen3-4B-Q4_K_M.gguf with SHA-256 `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`. The process binds only to loopback with a temporary authentication key and exits after each run. Hardware and model versions can change the answers.

```sh
uv run --no-project --with tiktoken==0.12.0 python benchmarks/live.py --reads "$OUT/reads.json" --server "$SERVER" --model "$MODEL" --mode structured --output "$OUT/reader.jsonl"
python benchmarks/score.py "$OUT/reads.json" "$OUT/reader.jsonl" --csv "$OUT/reader.csv"
uv run --no-project --with tiktoken==0.12.0 python benchmarks/followup.py --server "$SERVER" --model "$MODEL" --output "$OUT/followup.jsonl"
```

The fixed snapshots are in [cases.py](cases.py). The old runner is executed only from those trusted archives. The benchmark code and answer keys are separate from the template. Results here do not modify any claim about Newton.
