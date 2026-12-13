# ResearchGraph optimization roadmap

Optimise for the **least total cost of a correct, traceable answer**. The requested conclusion determines how far to go. A lookup can end at one section. A proof review may require following every premise, checking the opposite case and returning to the sources.

[Choose a route](#choose-a-route) · [Examples and costs](#what-changes-with-depth) · [Recursive review](#recursive-review) · [Delivery order](#delivery-order) · [Tests](#acceptance-cases) · [Decision criteria](#decision-criteria)

The [CLI reference](CLI.md) describes shipped behaviour. Commands in the examples work today on `research/newton`. The roadmap proposes changes after [M0–M6](RESEARCHGRAPH.md#delivery-sequence). [T-0015](../tasks/T-0015.md) is the next experiment. [D-0004](../decisions/D-0004.md) keeps the historical material inside the example.

## Choose a route

| What the reader needs | Cheapest useful start | Go deeper when | Enough to stop |
| --- | --- | --- | --- |
| Exact wording or a field | `get` with a known address, otherwise `outline` or `find` | A heading is ambiguous or the request also asks what supports the text | Exact passage and address, or an explicit lookup failure |
| Orientation | `start`, then `work` if needed | A blocker, reversal or active iteration affects the task | The relevant decision, next action and remaining blockers are known |
| Location of support | `trace ID` | A relevant target is unexpanded, shared or circular | The requested links and verification locations are visible |
| Substantive answer | `context ID` | An assumption, alternative, source limit or counterexample could change the answer | Every essential conclusion has a basis and a stated boundary |
| Proof or challenge | Read the claim and cited proof sections with `get` | A step depends on another result, a hidden condition or an untested boundary | Each essential step is justified, expressly assumed or identified as a gap |
| Disagreement | Question context and source limits | Accounts conflict, share an origin or refer to different events | The conflict is resolved by evidence or the missing observation is named |
| Review after an edit | `changes`, then `impact` and affected contexts | A review path may extend beyond the current depth, or evidence behind a stable citation changed | All material paths in scope are checked or the unchecked portion is explicit |
| Historical reconstruction | `timeline` for orientation, an isolated snapshot for replay | The date of the account differs from the event or later knowledge may leak | Available evidence and the cutoff are stated separately |

These are alternative starting points. Avoid a fixed chain of calls. If the question already names a proof section, search and an overview add no value. If it asks whether a conclusion survives scrutiny, a list of IDs cannot settle it.

## What changes with depth

The [depth probe](../benchmarks/depth.py) runs the CLI from local snapshot `8aaa413`. Counts cover LF-normalised stdout in `o200k_base`, including the final newline. Each number measures a separate request. Reproduce in a full clone with the optional tokenizer.

```sh
uv run --no-project --with tiktoken==0.12.0 python benchmarks/depth.py
```

| Probe | Returned tokens | Interpretation |
| --- | ---: | --- |
| `trace Q-0003` at depth 1 / 2 | 106 / 99 | The shared premise replaces a longer continuation notice. |
| `context Q-0003` without / with `--details` | 276 / 556 | A summary and a challenge to the result require different evidence. |
| Both grid proof sections in one `get` | 478 | The reader can check the actual argument and counterexample. |
| `trace Q-0004` at depth 1 / 8 | 27 / 27 | Identical text. There is no recorded answer to follow. |
| `context Q-0004` / three source limits | 644 / 120 | The first presents the disagreement. The second states the limits of inspection. |
| `impact C-0012` at depths 1 / 2 / 3 / 4 / 8 | 58 / 78 / 122 / 152 / 152 | Deeper paths change the interpretation of earlier hits. |

### A proof needs two branches

```sh
python research.py context Q-0003
python research.py get proofs/grid.md#exact-transfer proofs/grid.md#cell-correspondence-alone
python research.py get C-0013#what-would-end-it C-0014#what-would-end-it
```

For a proof review, read [C-0012](../claims/C-0012.md) once. Check where preserving the fractional coordinates enters [C-0013](../claims/C-0013.md), including points on a shared edge. Remove that extra condition. In [C-0014](../claims/C-0014.md), check continuity, cell correspondence and unequal gaps. The two results have compatible premises. A search that stops at the positive theorem can yield the wrong answer.

For a question about the investigation itself, read `I-0002#prediction`, `I-0002#method` and `I-0002#decision` together. For attribution, switch to `trace C-0008` and `get C-0008#alternative-explanation S-0004#limits`. The reconstruction supplies no evidence that Newton proved the theorem. Only run `check` as a separate explicit action in a trusted checkout. Passing numerical examples leaves the universal proof to be assessed.

### A conflict needs a change of direction

```sh
python research.py context Q-0004
python research.py get S-0003#limits S-0005#limits S-0006#limits
```

Follow [the competing accounts](../questions/Q-0004.md) to their sources. Distinguish admission from matriculation and a report about a register from inspection of its entries. If independence is unknown, leave it unknown. The local stopping point is the missing register evidence specified by `Q-0004#what-would-close-it`. Repeating a trace or counting biographies cannot settle the date. This example requires no new archival work.

### An impact label can change

```sh
python research.py impact C-0012 --depth 1
python research.py impact C-0012 --depth 3 --paths
```

At depth one, Q-0003 appears as a mention. At depth two, a path through C-0013 establishes a reason to review Q-0003. At depth three, I-0002 also moves from mention to review through the question. C-0008 retains its separate reconstruction link. No record status changes.

Today `impact` prefers a review path over a historical reconstruction, and a reconstruction over a mention. It shows a shortest path within the highest-priority category reached, even if a shorter mention exists. It gives no count of unexpanded parents. Treat its labels as scoped to the requested depth.

Requesting depths one, two and three successively cost 258 tokens against 122 for a single depth-three request in compact text. That justifies testing a resumable traversal. It does not justify choosing three hops for every question.

## Recursive review

**Proposed policy.** Keep two kinds of progress separate. The engine can say which links and passages it has returned. A reader must decide whether they establish the conclusion. Today's JSON `complete` applies to the requested read. A bounded trace can return `complete: true` alongside `omitted.unexpanded`.

1. **Define the obligation.** Write down the question, intended use, starting IDs, admissible evidence and what would overturn the answer. A request to verify or challenge a result starts with all material branches in scope.
2. **Map the nearest alternatives first.** Discover sibling answers, shared premises and competing readings before following the most attractive path. Keep a reason and a parent for each pending check. Rank blockers and potential counterexamples before background detail.
3. **Descend on the critical branch.** For a derived result follow each necessary premise. For reported evidence inspect the relevant source passage, reading level, comparison mark and limits. For a method inspect inputs and the recorded prediction. An assumption terminates that derivation conditionally. If its validity is itself in question, open a separate check.
4. **Try to defeat the result.** Search the stated falsifier, alternative explanation, contrary case or relevant reversal. Use mentions and search to locate leads, then inspect the records. A shared citation does not demonstrate independence. An unsuccessful local search establishes only what that search returned.
5. **Return to every parent.** Propagate the consequence of a failed or uncertain premise to the branches that use it. Keep independent branches separate. State what survives, what is conditional, what conflicts and what remains unchecked. Never edit a scientific status from traversal alone.
6. **Continue or stop explicitly.** Stop once the obligation is satisfied or a concrete missing input prevents further progress. If a budget ends first, preserve the pending checks, exact next addresses and reason for stopping. A resumable partial review cannot be presented as a completed proof.

For example, after checking the exact-transfer proof, a reader asked whether matching cells *alone* suffices still owes the counterexample. Save the verified condition, the shared assumption and the next address `proofs/grid.md#cell-correspondence-alone`. If interrupted, resume there after checking that the premise and proof have not changed. If that section is missing, report the gap. A sufficient condition alone cannot settle the weaker case.

### Engine rules to test

- Use an explicit work queue for breadth and an iterative stack for premise checks. Track active ancestors separately from completed work. Circular assumptions block derivation. Reciprocal mentions and iteration back-links are ordinary navigation.
- Share fetched text by canonical address and revision. Track reasoning by record, role and scope. Preserve the incoming edges of a shared premise. Revisit a node reached with a stronger relation or more remaining depth. Store the edges once and reconstruct requested paths on demand.
- Keep `answered_by`, `assumes` and `sources` distinct. Keep question blockers, supersession, reconstruction and mention links outside proof support. Findings remain projections of claims. Use explicit heading keys only where a stable name is needed.
- Allow deeper inspection of one unresolved branch without reprinting settled siblings. Bound total calls, bytes or tokens, unique nodes and elapsed time independently of depth. Count the continuation itself. Reserve space for provenance, unresolved conflict and the next step before optional text.
- Bind any proposed continuation to project, revision, branch, direction, scope, query and ordering. Changing depth is a new request under today's receipt rules. A stale continuation must restart or explicitly revalidate. Preserve exact-read failures, the current JSON contract and the offline path.

## Delivery order

Each row is a proposed independently reviewable change. Run the evidence tests before accepting a speed or size improvement. The default CLI should remain usable immediately after `python init.py --fork`.

| Order | Work and ownership in the code | Exit condition |
| --- | --- | --- |
| 1 · Establish the baseline | [Evaluator](../benchmarks/evaluate.py) and [cases](../benchmarks/cases.py). Freeze shallow and deep prompts, starting knowledge, stopping rules and mutations. Grade scripted retrieval first, then run paired reader trials. | [T-0015](../tasks/T-0015.md) reports retrieval coverage and returned tokens separately from independently graded final answers, stopping decisions and total costs. |
| 2 · Show the boundary | [Graph](../tools/graph.py) and [retrieval](../tools/retrieve.py). Report which relevant branches remain unexamined in both directions. Distinguish a result reached so far from one whose classification can no longer change. | A shallower mention can be upgraded. Shared targets count once. Missing targets, cycles and depth limits stay distinguishable. |
| 3 · Review each branch | Build on the same traversal to assemble the evidence needed for a proof, disagreement or challenge. Preserve multiple parents and expose exact alternatives and limits on demand. | A reader can reconstruct the reasoning, both sides of a conflict and the unresolved checks without opening unrelated documents. |
| 4 · Resume without repetition | [Queries](../tools/query.py) and [receipts](../tools/delta.py). Compare a single deeper call, repeated full calls and expansion of just the pending branch. Keep ordinary receipts for the same query. | Combining pages gives the same evidence, order, upgraded labels and pending work as a fresh traversal. Reject stale or incomplete state. |
| 5 · Reduce file reads | Instrument [document loading](../tools/graph.py), parsing, link checks, ranking and rendering independently. Try selective forward reads for a known claim or answered question. | Output and diagnostics match the reference on valid and broken inputs. If parity cannot be shown, use the full graph. Measure files opened, cold startup and warm latency separately. |
| 6 · Improve discovery and edits | [Search](../tools/retrieve.py), [queue](../tools/workqueue.py) and [changes](../tools/delta.py). Test exact-address dispatch, bounded ranking, proof edits, repeated sources and rechecking only the affected evidence. | Relevant rivals survive ranking and pagination. A changed proof still reaches each dependent. No stale evidence after a deletion, rename or branch switch. |
| 7 · Evaluate an index only if needed | Compare a fresh graph, a shared in-memory snapshot within one request and an optional disposable local index. Measure refresh, schema migration, recovery and invalidation costs. | Adopt persistent storage only if realistic repeated work is faster after refresh costs, with identical evidence and a working no-index fallback. Otherwise skip persistent storage and proceed to stage 8. |
| 8 · Compare clients and distribute | [CLI](CLI.md), [MCP](../tools/protocol.py), [launcher](../tools/launcher) and [fork tests](../tests/test_fork.py). Compare equivalent sessions, including tool descriptions, client state and retries. | The neutral engine passes on a fresh fork, another subject and Windows and Linux. Keep test data and answer keys on the example branch. Retain the cheaper reliable interface. |

Stages 2–4 address evidence coverage and repeated tokens. Stage 5 can be profiled alongside them after stage 1. Stage 7 is optional. Every route still goes through stage 8 before distribution.

**Why selective reads come later.** A question without an answer may depend on reverse mentions and claims sharing a source. `impact` needs incoming links. Search needs competing candidates. JSON revisions and receipts currently describe a full snapshot. Reading only the obvious forward files would change those semantics. Use the existing [direct read benchmark](../benchmarks/direct.py) as a control, then test each query class separately.

## Acceptance cases

Freeze one clear success criterion and one misleading shortcut per case. Change identifiers, premise wording and link order in held-out fixtures. Keep the answer key separate from every tested reader.

| Case | Required outcome | Negative control |
| --- | --- | --- |
| Exact quotation | One addressed, unchanged passage | Wrong or ambiguous section silently replaced by the file |
| Grid proof | Both results, shared assumption, proof locations, boundary check and historical limit | A valid sufficient condition passed off as necessary, or the counterexample omitted |
| Source disagreement | Distinguish events, reading levels and missing observation | Several reports counted as independent register inspections |
| Reverse review | Recover Q-0003 and I-0002 through the deeper paths | Freeze an early mention or treat C-0008 as logically refuted |
| Large graph | Deep chain, wide fan-out, diamond, cycle and unrelated records | Recursive overflow, loss of a second parent or a back-link used as proof |
| Edit during review | Invalidate changed premises and cited proof sections, preserve unaffected text | Reuse a changed passage or silently ignore changed support behind stable text |
| Time boundary | Replay from an isolated snapshot using the [existing exercise](../benchmarks/replay.py) | A later fact leaks through search, reverse links, generated files or cached text |
| Tight budget | Valid bounded answer, explicit partial review or refusal as appropriate | A shorter answer hiding a conflict, missing assumption or necessary next step |

## Decision criteria

- **Correctness first.** Grade the final answer and its evidence separately. Require all deterministic cases and rejection of their negative controls. Check calibration again after each change. Keep a plain file reader and the existing CLI as baselines.
- **Reader trials.** Use fresh sessions, matched models and settings, the same retry limits and rotated route order. Run at least three paired trials per case. Have an independent reviewer check the final answer, cited passages and stopping decision against the frozen criteria. Report cases without a successful comparator separately.
- **Total cost.** Use the cheaper successful route for the same task and starting information. Count tool schemas, requests, replies, repeated context, retries, model output and any delegated work. Separate cached input and provider usage from estimates. Report failures and total tokens spent per correct answer.
- **Depth.** Record deepest relevant path, distinct records and edges examined, repeated text, unresolved checks and any incorrect stopping decision. More visited records alone earn no credit.
- **Performance.** Report cold and warm timings separately, median and tail latency, peak memory, files opened and bytes read. Include interpreter startup for user-facing latency. Measure graph-only work separately on the same machine and fixtures.
- **Go or stop.** Retain the [original experimental targets](RESEARCHGRAPH.md#how-to-decide-whether-a-change-helps) for the corresponding tasks. The 300-token grid summary target does not apply to a full proof audit. The proposed 30% saving across multi-record sessions remains unproven. Report per-task regressions and keep the cheaper correct fallback when a candidate loses.

For one investigation, give each worker only the question, branch of the argument, necessary addresses, evidence limits and a stopping rule. Return exact citations and unresolved points to the coordinator. Share common premises once. Use an independent challenge for material disagreements and count its cost. Keep a simple lookup with a single reader.
