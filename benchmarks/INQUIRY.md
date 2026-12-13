# Deep review trials

[Task](../tasks/T-0015.md) · [Roadmap](../docs/OPTIMIZATION.md) · [Frozen cases and prompts](inquiry.py)

## Scoring before the comparison

Use the local archive of `8aaa413`. Keep prompts, evidence routes, seeds, temperature and model fixed. The host chooses the retrieval calls. The reader sees their requests and responses, then supplies a single answer with its stopping decision. No retries. A run ending at the output limit fails even if the answer looks promising. Deduplicate identical answers for human inspection only. Keep every attempt in the cost totals.

A reviewer sees the questions and answers without the route names. Require evidence for each substantive conclusion and reject unjustified certainty. Use these minimum criteria.

- **Grid.** Preserve both conclusions, the grid assumption, shared-edge consistency, the fractional transfer and the squared-coordinate counterexample giving unequal gaps in ratio one to three. Require both exact proof locators. A modern construction cannot establish that Newton proved it. Stop at this conditional result.
- **Disagreement.** Tie C-0009, C-0010 and C-0011 to S-0003, S-0005 and S-0006 respectively. Distinguish the conflicting June years from the July matriculation. Preserve the extract limits and uncertainty about independence. Stop at the missing original entries. A vote cannot resolve the dispute.
- **Reverse.** Name both direct claims, Q-0003 through an answer and I-0002 through the question. Explain why the two latter records warrant review despite apparent mentions. Keep C-0008 separate as reconstruction. The requested scope ends at three links. No automatic status changes.

The deterministic suite separately tests exact passages, edits, cycles, shared premises, fan-out, time isolation, held-out renaming and refusal under tight limits. These cases are mechanical checks. Only the three prompts above have live paired reader trials. Compare successes per prompt, median provider tokens, all tokens divided by correct completions and unpaired failures. Charge the complete request including the evidence exactly once. File routes have advance knowledge of relevant paths, which favours them over discovery.

## Reproduction

Run from the root with a trusted local llama-server, model and a fresh output path outside the repository. Keep raw transcripts local. The optional tokenizer needs its cached vocabulary.

```sh
uv run --no-project --with tiktoken==0.12.0 python benchmarks/inquiry.py --dry-run
uv run --no-project --with tiktoken==0.12.0 python benchmarks/inquiry.py --server "$SERVER" --model "$MODEL" --output "$OUT/paired.jsonl"
```

The initial feasibility run used `--max-tokens 400` separately with `--route baseline` and `--route files`. Truncation made the cap unsuitable for a detailed answer. The paired run uses 800 on all routes with rotated order. Report the feasibility failures separately.

## Recovered results

The feasibility run hit the output cap in 8 of 9 baseline attempts and 6 of 9 file attempts. The separate 800-token run yielded 24 of 27 planned rows. The three missing rows are the disagreement prompt at seed 112. All 24 recovered rows use snapshot `8aaa413`. Seven hit the output cap. An independent reviewer scored the 17 other answers with routes and seeds hidden. The reviewer accepted exact section headings in the named proof file as locators and required an explicit shared-edge check for exact transfer.

The recovered paired log has SHA-256 `752c8e0b8feebbb4692cec0890e89b12d4b5d099587b140c0494d911a83887d5`. Its candidate snapshot predates the additional reverse parents, cycle warning and detail-mode iteration labels. The targeted dry run reproduced the three disagreement evidence token counts.

| Route | Grid passes | Disagreement passes | Reverse passes | Truncated | Median provider tokens | Total provider tokens | Tokens per pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Files | 1/3 | 0/2 | 0/3 | 2 | 2828 | 20578 | 20578 |
| Baseline | 0/3 | 0/2 | 0/3 | 3 | 1368 | 10906 | Undefined |
| Candidate | 0/3 | 0/2 | 0/3 | 2 | 1462.5 | 11460 | Undefined |

The only full pass was the file route for grid at seed 111, using 2098 provider tokens. A candidate answer at the same seed gave both exact locators and the counterexample but omitted the shared-edge check for exact transfer. All five completed disagreement answers expressed categorical certainty about source independence. Every completed reverse answer missed or misclassified a required dependency or misstated the effect on recorded status. These scores leave no comparison between two correct routes for any prompt. The live reverse comparison used depth-three `impact` on both CLI routes.

The independent scripted check passed on all five disposable fixtures, including renamed grid and reverse cases. Full candidate `review` returned 1092, 853 and 172 o200k tokens on the original grid, disagreement and full reverse cases. The negative controls and continuation checks passed. These checks cover returned evidence and pages. The live scores above measure reader interpretation and stopping.

To collect the missing rows with the same model, server build and candidate checkout, use a fresh output file and the original seed. Preserve the interrupted log for the combined comparison.

```sh
uv run --no-project --with tiktoken==0.12.0 python benchmarks/inquiry.py --server "$SERVER" --model "$MODEL" --case disagreement --seed 112 --output "$OUT/paired-tail.jsonl"
```
