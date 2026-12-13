# Read a project with ResearchGraph

For agent-driven work, start with [discovery, handoffs and structured commands](AGENTS-CLI.md).

Run `python research.py start` to read an existing project. To create a project, follow the [one-time fork setup](FORK.md) in a clean template clone. Run commands from the checkout root with Python 3.10 or later. No account, installation, network access or index service is needed to read the project.

```sh
python research.py start
python research.py work --state blocked
python research.py find "hypothesis" --limit 3
python research.py context Q-0001
python research.py outline Q-0001 --fields
python research.py get Q-0001#the-question T-0001@status
python research.py trace Q-0001
python research.py impact Q-0001 --depth 2
python research.py changes --since HEAD
python research.py validate
```

These example addresses refer to the template. Use the IDs returned by your checkout. With a known ID, skip search. If the task is a quotation, skip the summary and use `get`. Stop when the requested evidence is present. Use `--help` after a read command to list its options.

## Resuming a session

Use `start` with `git status --short --branch` as described in [AGENTS.md](../AGENTS.md). `start` lists up to three suggestions and three blockers. It reports the total queue even when a focus or budget hides other candidates. Use the full [brief](../build/BRIEF.md) for a review of every reversal and decision.

Each open task or unsettled question appears once in `work`. A planned or running iteration makes its question active, with any blockers still shown. Otherwise a record qualifies for unaided work only if it needs just data, is free of unresolved prerequisites and, for tasks, has sort `work`. Answered and closed questions satisfy a prerequisite. Author decisions, external needs, explicitly blocked work and missing requirements stay off the suggested list. These categories describe readiness, never permission to act.

Without focus, `start` gives actionable tasks priority, then uses the question order in *What remains* in `HYPOTHESIS.md`. Start each queue entry with a question ID, optionally after a list marker. `Q-0006 through Q-0012` includes both endpoints. Mentions later on the same line do not assign priorities. A focus promotes matching records and limits suggestions to matching work. Blockers, running work and reversals stay visible. A branch or version may be unknown in an archived copy.

## Choosing an operation

| Command | What it returns |
| --- | --- |
| `start [--focus TEXT]` | Branch and HEAD, change count, version, latest or best matching accepted decision, reversals, current iterations and selected work. |
| `work [--state STATE] [--limit N] [--offset N]` | Full queues or one of `actionable`, `active`, `blocked`, with reasons and iteration IDs. Group counts include all matching rows. |
| `find TEXT [--limit N] [--offset N]` | Up to five ranked matches by default. Each lists its ID, status, matching section or field, matching words and title. Search uses literal words and phrases and filters common English function words when more specific terms are present. |
| `outline ID ... [--fields]` | List canonical section keys, status and any proof locator, in the order of the requested records or indexed proof paths. Add `--fields` for field names. |
| `context ID [--details]` | A question with its answer records, premises, verification locations and limits, or the main evidence for one record. The latest dated entry summarises closed work. Use `get ID#where-it-stands` for the whole log. Details add optional readings and falsifiers. The earlier summary is available with `--legacy`. |
| `get ADDRESS ...` | Read one or several distinct addresses in order. A bare ID asks for its full Markdown. `ID@status` returns the parsed field. `ID#statement` returns the exact passage, omitting template comments and outer whitespace. A linked `proofs/file.md#heading` reads that proof section alone. |
| `trace ID [--depth N]` | A map of support with statuses, tests, proof locations and source reading levels. Follow outgoing `answered_by`, `assumes` and `sources` links, two steps by default. |
| `impact ID [--depth N] [--paths]` | Follow incoming typed links for two steps by default. Review paths, reconstruction links and mentions are distinct. A path never updates a status. |
| `review ID [--details or --reverse]` | Read a recursive evidence list or follow reverse dependencies through all levels. See [resuming a review](#resuming-a-review). |
| `changes [--since REV]` | Compare the local Git commit with today's canonical records and referenced proofs, including staged, unstaged and untracked content. The default revision is HEAD. Renames appear as removal plus addition. Review affected records with `context`. |
| `timeline [--from YYYY] [--to YYYY] [--as-of YYYY]` | The inclusive event range accepts overlapping and open intervals. The evidence cutoff requires both the event and witness to have ended by that year. An exclusion leaves the event undecided. These filters apply to this view only. For a historical replay use separate snapshots with later records physically absent. |
| `status`, `sync`, `validate` | Inspect a fresh in-memory snapshot, force a new scan, or check records and references. All three are read-only. There is no persistent search database. Run `python build.py --check` to check generated files as well. |

An exact address such as `find Q-0001#the-question` verifies one target. A missing target produces an error. For other queries the first page favours titles and defers lower-ranked body mentions. A footer such as `more 4 --offset 3` means four hits remain. Repeat the same query with `--offset 3` to skip the three results already seen. In JSON, `continuation` supplies this option. The offset counts delivered results even under a size limit. The same paging options work on `work` and `work --state actionable`. Each page repeats the heading for any group it contains. The offset counts work items only. Restart from the first page if the working tree changes.

### Following an argument

Use `trace ID` to decide which records to open. Each expanded ID appears on one line. Shared premises keep their links from each result. Start at the question to see recorded answers or at a claim to inspect its inputs. To go in the opposite direction after a change, use `impact ID`.

In plain text and MCP, `impact` lists each affected record once with the next link towards the requested ID. Follow that link to an earlier review row until you reach the requested ID. This reconstructs one shortest path per result. Mentions and historical reconstructions are terminal links. Use `impact ID --paths` to repeat the whole path on each line. JSON and receipt reads always include full paths so an isolated row remains interpretable.

The map omits statements and arguments. Read `context ID` before drawing conclusions. A source comparison such as `found` is a comparison with what was read. A historical reconstruction or mention does not establish a result. The trace labels these separately and stops at them. An unanswered question can point to mentioned material without acquiring an answer. At the depth limit the footer counts the next distinct records left unexpanded. Repeat with the suggested depth to include them.

`context` visits premises before the claims that depend on them, sharing repeated premises. A circular `assumes` path cannot establish a derivation. `context` reports the cycle instead of presenting it as complete evidence. `trace` keeps the map available and flags cycles within the expanded depth. Reciprocal mentions remain ordinary references.

### Discovering an address

When you know the ID and need one part, `python research.py outline Q-0001` lists the available keys without the text. Append the chosen key to the ID, for example `python research.py get Q-0001#what-would-close-it`. A claim's outline also points to its proof. Pass the file path without a fragment to `outline` to see the other proof sections. Use `get` directly when the exact address is known.

Record and proof sections use level-two headings outside fenced examples and comments. Heading slugs remain valid, including the long prediction heading. For a passage whose name may change, write `## Custom heading {#stable-key}`. Both the heading slug and the explicit key resolve. Duplicate aliases, dangling relations and unsafe proof paths are errors. Generated views, the manuscript, evaluation prompts and answer keys are outside the search index. Findings use the underlying claims.

The `anchors` check in `python build.py --check` uses the same address registry as `validate`. It checks record selectors, proof selectors and simple inline Markdown links to records and indexed proofs. Write link destinations relative to the file containing the link. Choose proof paths without spaces so each address can be passed intact. Inside records and cited proofs, a link such as `[test](#evidence)` resolves locally. The check also covers research references in the hypothesis, changelog, analysis guide and manuscript without indexing those documents. It skips fenced examples, HTML comments and external URLs. Ordinary documentation links and arbitrary HTML are outside its scope.

Plain text `get` with record addresses, `outline` with record IDs and exact `context ID#section` or `context ID@field` read only the requested records. A claim outline also reads its cited proof to resolve the locator. Passing a proof path, asking for JSON or using receipts requires the full project snapshot. Use `validate` to check the whole project. Successfully reading one field says nothing about unrelated records.

For verbatim delivery, use `python research.py get ADDRESS --body` with a single section. Keep its address beside the quotation. Let the client display this output directly to preserve Markdown and math. This form omits headers and accounting labels. It accepts a size bound and rejects JSON and receipt flags.

## Resuming a review

```sh
python research.py review Q-0001 --details --limit 3
python research.py review Q-0001 --details --limit 3 --resume TOKEN
python research.py review Q-0001 --reverse --json
```

Replace TOKEN with the value following `--resume` when a page ends in `partial`. Stop at `end of evidence list` or `end of review list`. In JSON, follow `continuation` while `complete` is false. Use `omitted.pending` and `next` to see what remains. Keep earlier pages. The final page completes the sequence.

- Default review follows the context, includes cited proofs, challenges and source limits where recorded, and flags unanswered questions. Related leads can still appear. Add `--details` for available comparisons, extracts, iteration sections and question history.
- Use `--reverse` separately to see affected records and additional parents marked `also`. A shallow `impact` can show a mention that becomes a dependency one level deeper. Its unexpanded count includes such changes. A full reverse review settles those links before paging.
- Keep the same checkout, branch, revision, ID, mode and output format. You may adjust `--limit`, `--max-bytes` or `--budget` between pages. Increase the budget if a whole passage does not fit. Restart without the cursor after a stale cursor error. Review uses cursors and accepts no receipts.

A completed list covers the selected passages in this checkout. Check missing evidence, cycles, source texts and executable tests separately.

## Budgets and repeated reads

Use `--max-bytes 1400` for a dependency-free UTF-8 limit. For an exact token limit, explicitly prepare the optional tokenizer on a connected machine first. Use the same interpreter and cache for subsequent reads.

```sh
python -m pip install tiktoken==0.12.0
python -c "import tiktoken; tiktoken.get_encoding('o200k_base')"
python research.py context Q-0001 --budget 300
```

The token limit uses `o200k_base`. The bound includes metadata, serialization and the final LF on stdout. Missing vocabulary, an invalid request or insufficient space for essential evidence produces a diagnostic on stderr and exit code 2. A failed operation supplies no usable answer. Exact reads never fall back to a broader address. Optional items may be left out with a count. Search and work pages keep whole items. If the first item alone cannot fit with its metadata, increase the limit. An empty search is a successful query.

For a follow-up that shares the previous result, add `--receipt` to the first read. Replace TOKEN below with the returned value.

```sh
python research.py context Q-0001 --json --receipt
python research.py context Q-0001 --json --since-receipt TOKEN
```

Reuse the same command, order, options, project and branch. Keep the prior result in the client. Use the latest returned receipt on the next call. At a detached HEAD the receipt is specific to that commit. If the read fails, keep the last successful response until you can make a fresh read.

`context ID` hashes both the rendered passages and their supporting records. It follows `assumes`, `sources` and `answered_by`, including omitted sections. A proof citation tracks the cited heading and body or the whole file for a file-level citation. A change to a sibling section alone does not trigger review. Ordinary mentions and historical reconstructions are not evidence links. External sites and the contents of test scripts are outside this comparison.

- `unchanged | reused all N` confirms reuse of the previous selection, including its order, omitted counts and continuation. Under a tight limit this can read `reused all N`. Retain the previous footer as well as the text. A new search match beyond the current page can change the count even if the visible rows stay the same.
- `reused remaining N` means keep the other passages in their original positions. Read any new footer and review lines. If addresses appear, disappear or move, the response lists reused addresses explicitly. Replace changed passages and drop invalidated addresses. JSON always lists reused addresses.
- A `review` line maps a changed input to the records that depend on it in this context. In JSON, `review` maps each cause to an array of IDs. A reused statement may still need review. Inspect the cause with `get` and use `impact` for dependencies outside this selection. Status changes remain manual.
- Exact selectors, `get`, `changes` and other read commands compare only their returned passages. For example, a receipt on `changes` tracks its summary lines.
- Context receipts made before supporting records were tracked require a fresh read. This upgrade affects only whole-record `context ID` calls.

A bounded read with a receipt chooses the same passages as a fresh read with that receipt option. Reusing an earlier page never expands the selection to fill the spare space. If the review, invalidations or required evidence exceed the limit, no new receipt is written. Start a fresh read with a larger limit in that case. When a change mixes new and retained passages in a different order, `order` gives the new key sequence. Otherwise keep the prior order or use the sequence of the returned list if every entry was reused or replaced.

The ignored `.researchgraph/receipts/` directory stores fingerprints, addresses and scope metadata. A missing, damaged or foreign receipt requires a fresh read. Ordinary reads never create this directory. The `--json` response schema is `researchgraph/1` with `revision`, `command`, `passages`, `complete`, `omitted`, `continuation` and `accounting`. Completeness describes the required evidence of this query. It does not certify the underlying research.

## Optional launcher and MCP

Install the short launcher in an environment of your choice with `python -m pip install ./tools/launcher`. Then `researchgraph start` and `researchgraph get T-0001@status` use that interpreter and the current project's own runner. Use trusted checkouts, just as when running the script directly.

For an MCP client, configure stdio with the absolute path to the Python interpreter and the project's `research.py`. For example, adapt the following paths.

```json
{
  "mcpServers": {
    "researchgraph": {
      "command": "/path/to/python",
      "args": ["/path/to/project/research.py", "mcp"]
    }
  }
}
```

The server exposes `find(query, limit?, offset?)`, `get(addresses)`, `outline(addresses, fields?)`, `context(id)`, `trace(id, depth?)`, `impact(id, depth?)` and `review(id, reverse?, details?, limit?, resume?)`. Each accepts either `budget` or `max_bytes` on returned text. The JSON-RPC envelope and client tool descriptions cost additional tokens. There are no tools for edits, receipts, arbitrary paths or executing tests. Each call observes the live checkout.

Existing workflows keep `show`, `work`, `stat`, `new`, `set`, `check ID` and `python tools/findings.py`. Only run evidence explicitly, in trusted projects.

## Prepare, inspect and publish

Run the following from the project root. Replace the IDs and Git references with values from your checkout.

| Task | Command | Guide |
| --- | --- | --- |
| Check references | `python research.py bibliography check` | [Imports and metadata](bibliography.md) |
| Inspect evidence | `python research.py audit` | [Verification and reproduction](verification.md) |
| Replay trusted work | `python research.py reproduce` | [Execution limits](verification.md) |
| Compare revisions | `python research.py diff HEAD~1 HEAD` | [Graph, gaps and changes](explore.md) |
| Prepare independent review | `python research.py panel review C-0001` | [Roles and costs](panel.md) |
| Compile formats | `python research.py export all` | [Formats and settings](PUBLICATION.md) |
| Prepare reader editions | `python research.py editions` | [Editions and translations](PUBLICATION.md) |
| Explore locally | `python research.py serve` | [Portal](portal.md) |
| Package a draft | `python research.py publish --dry-run` | [Archives and deployment](PUBLICATION.md) |
| Inspect proposed deposit metadata | `python research.py zenodo` | [Author controls](PUBLICATION.md) |
