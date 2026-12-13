# Independent review panel

The panel prepares role-specific review prompts from exact selected record IDs. It never writes to claims, sources or other research records. Every model response is labeled a hypothesis in the receipt, and an exact-ID citation audit reports IDs outside the selected input set. Passing that check confirms only that an ID exists in the supplied set; it does not validate the associated statement.

## Offline dry run

```text
python research.py panel review C-0001 S-0001
python research.py panel review C-0001 --role reviewer --role red_team --output dist/panel-plan.json
```

Dry run is the default. It writes role prompts and the exact read-only evidence snapshot to `dist/panel-review.json` (or `--output`) without contacting a model. Registered roles are researcher, reviewer, red team, evidence auditor, reproducer, editor and coordinator. Roles are marked small or large so a project can route routine tasks to cheaper models. Reviewer and researcher must use different model names when both are selected and named.

## Explicit remote review

Remote calls require both `--remote` and a user-supplied `--endpoint` for an OpenAI-compatible `/chat/completions` API. Select model names per role, for example:

```text
python research.py panel review C-0001 --remote --endpoint http://localhost:8000/v1 \
  --model researcher=large-model --model reviewer=independent-model \
  --model evidence_auditor=small-model --price large-model=2,8 --price independent-model=2,8 --price small-model=0.2,0.8
```

Remote review selects the roles named by `--model` unless you specify `--role`. A skipped selected role, failed call, cost overrun or empty run gives a nonzero exit code. Check the receipt for partial results. Unpriced models cannot be covered by the estimated cost limit.

No API key is sent by default, including to a local endpoint. To send a bearer token, explicitly name its environment variable with `--api-key-env VARIABLE`; the key is never included in the receipt. No model or endpoint is contacted unless remote mode is explicitly selected. The default limits are seven calls, 50,000 estimated input tokens, a $5 cost ceiling, and 2,048 output tokens per call; set `--max-calls`, `--max-input-tokens`, `--max-cost` and `--max-output-tokens` to adjust them. Calls without configured `--price MODEL=INPUT_PER_MILLION,OUTPUT_PER_MILLION` rates are marked unpriced; usage is reported where the endpoint returns it, with input estimates for failed calls. Failed attempts remain in the local receipt and contribute estimated input use and cost when a rate is configured. A failed call or measured cost overrun saves its receipt and returns a nonzero exit status.

The output is a local receipt with per-role model, attempt status, input/output token counts, estimated costs, failed-call notes, citation audit, and `manual_acceptance: pending`. A person can mark a completed remote receipt accepted after review. Dry-run plans, receipts without a completed response, or responses with unknown cited IDs cannot be accepted:

```text
python research.py panel accept dist/panel-review.json --note "Reviewed disagreements and accepted draft suggestions"
```

Acceptance changes only the receipt. It does not update research records, incorporate suggestions, or constitute author approval for publication. The `agents.delegation`, `agents.independent_review` and `agents.track_costs` settings must permit remote use. Offline prompt generation requires delegation to be enabled.

## Limits

The supplied records are presented as a common blind snapshot; no role receives another role's output. This separation is a prompt and input-isolation measure, not proof that model providers have no shared training data or infrastructure. Model responses may be incorrect, incomplete, biased or fabricated. Citation auditing checks only identifier spelling and membership in the selected IDs, not semantic entailment. Token estimates use prompt length when the endpoint omits usage. Monetary totals depend on user-provided rates; failed requests can incur provider charges not reflected by local estimates. An overrun is only detectable when the endpoint reports usage and a price is configured. Local endpoint URLs are user selected, and the panel does not vet their handling of data. Do not send sensitive records unless the user has chosen an endpoint and is permitted to share them.
