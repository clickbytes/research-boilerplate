# Delegating bounded work

The coordinating assistant reserves one assignment, passes its packet to an available model and asks the named independent reviewer to check the output. The host performs the calls. The CLI has no provider credentials and never calls a model during reservation. Read [the delegation rules](DELEGATION.md) first.

```sh
python research.py delegate summary
python research.py delegate T-0002
python research.py delegate settle '{"assignment_id":"REPLACE","status":"failed","error":"missing input","input_tokens":120,"output_tokens":10,"actual_cost_usd":0.001}'
python research.py delegate retry REPLACE
python research.py delegate settle '{"assignment_id":"REPLACE","status":"completed","result":"Reviewed the passage","input_tokens":250,"output_tokens":40}'
python research.py delegate import dist/panel-review.json
```

Substitute an actionable task and the returned assignment ID. The examples use synthetic usage and POSIX shell quoting. Supply JSON as one argument. Settle every attempt, including failures. Retry steps up one tier after failure, then escalates to the author beyond the largest tier. Each retry rechecks the current task, author restrictions, active iteration and delegation settings. Use its refreshed packet. A changed iteration requires a new assignment. A repeated reservation or excess budget is refused. Unmeasured costs retain the reservation estimate. The local ledger lives in `.researchgraph/delegation-state.json`. Panel import accounts for priced receipts once by timestamp. Never settle and import the same work.

The defaults are illustrative local limits. Set actual model names and rates before routing paid work. Reservations use estimated inputs and a maximum output allowance. The host enforces output limits. Actual bills can exceed estimates. The ledger cannot stop independent provider calls or share a budget across separate clones.

An optional root `agent-policy.json` overrides these defaults:

```json
{
  "models": {"small": "small", "medium": "medium", "large": "large"},
  "prices_per_million": {
    "small": {"input": 0.2, "output": 0.8},
    "medium": {"input": 1.0, "output": 4.0},
    "large": {"input": 5.0, "output": 15.0}
  },
  "estimated_input_tokens": 4000,
  "max_output_tokens": 1500,
  "max_parallel": 3,
  "iteration_budget_usd": 2.0,
  "total_budget_usd": 10.0,
  "review": true,
  "sensitive_terms": ["decide", "publication", "publish", "external contact", "scope"]
}
```

For a redundant reservation, stop or confirm absence of its worker first.
Use `delegate settle` with status `cancelled` and a reason in `error`.
Report zero cost only for confirmed unused reservations. The ledger records
the outcome and releases the slot. It does not stop a process. A cancelled
packet requires a fresh eligibility check and assignment if needed again.
