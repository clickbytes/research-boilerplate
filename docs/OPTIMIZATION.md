# Choosing how much to read

Aim for the smallest set of passages that supports a correct, checkable answer. A short response can cost more overall if it leaves a gap that requires another search.

## Choose a starting point

Run commands with `python research.py`. Use IDs from your checkout.

| Request | Start with | Stop when |
| --- | --- | --- |
| Quote a passage | `outline ID`, then `get ID#section --body` | You have the exact text and its address. |
| Find where a result is checked | `trace ID` | The premises and requested proof or test locations are visible. Expand any relevant depth limit. |
| Explain a conclusion | `context ID` | The statement, assumptions and limits answer the question. Inspect omitted material if it could change the answer. |
| Review the argument | `review ID --details` | You have followed each page, checked the cited material and identified missing or circular support. |
| Resolve conflicting accounts | `review ID --details`, then inspect source records | You can distinguish what each witness establishes or identify the observation still needed. |
| Assess an edit | `changes`, then `impact ID` or `review ID --reverse` | Each relevant dependent record has been examined. Record any status changes separately. |

A depth limit controls which links you visit. A page limit controls how much of a selected list you receive. A byte or token limit controls response size. These constraints answer different questions.

## Work within a budget

1. Start with `--max-bytes` for a standard-library limit. For token accounting use the optional tokenizer described in [CLI](CLI.md#budgets-and-repeated-reads).
2. Inspect omissions and the continuation. Follow `--offset` for search and work pages, `--depth` for deeper maps and `--resume` for review pages. Increase the size limit if an essential passage will not fit.
3. For repeated context reads, keep the full response and its receipt. Revisit changed inputs even when the displayed statement is unchanged. Record the exact revision when reporting a result.

## Measure before changing the tools

Freeze the checkout, prompts, expected passages and rejection criteria. Include a shared premise, conflicting sources, an unanswered question, a cycle, a changed proof and a deliberately insufficient budget. Compare the same tasks using direct files and the proposed tool.

Count all requests, responses, retries and failed attempts. Report correct answers over attempts, cost per correct answer when defined, latency and unresolved cases. Check citations and stopping decisions independently of route. A token count for locating a proof cannot establish the cost of verifying it.

The [separate benchmark collection](https://github.com/clickbytes/research-boilerplate/tree/research/newton/benchmarks) includes worked cases and measured limitations. A new project can use its own examples without downloading that collection.
