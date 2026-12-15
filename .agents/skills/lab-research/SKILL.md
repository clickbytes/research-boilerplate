---
name: lab-research
description: >-
  Lead or resume a ResearchGraph investigation in a research-boilerplate fork.
  Use for research iterations, timed goals, evidence review and coordination
  across related studies. Routine maintenance follows the project guides.
---

# Lead a research session

Start at the project containing research.py. Read AGENTS.md and its applicable
guides. Use the user's language for discussion and English for records.
Follow local command wrappers. The examples below use Python in UTF-8 mode.

## Recover the right question

Before compute-heavy work, read [resource policy](../../../docs/resources.md)
and run `python research.py resources --json`. Inspect configured state,
project and host budgets. For hard limits run `python research.py resources doctor --json`
before launching. On resume compare the effective backend, limits and thread
settings against the prior receipt. Recheck affected controls after changes.
Respect time, delegation cost
and local capacity independently. Use the managed runner for experiments
with resource limits. On HOLD, defer new computation and review evidence
or plan controls. Recheck before retrying. Never weaken a requested hard
limit or interpret a resource failure as a scientific refutation. Record
the effective limits and thread settings with reproducibility evidence.
Host reservations cover local commands, not remote model workers.

Run these from the project root.

```sh
python -X utf8 research.py start
git status --short --branch
python -X utf8 research.py handoff
python -X utf8 research.py discover
```

Follow [agentflow](../../../docs/agentflow.md). Match the user's question, task
ID, checkout, revision and iteration to the handoff. Inspect intervening changes,
live workers and artifacts. A suggested packet can be blocked even when handoff
succeeds. Check eligibility with `next` and `work`. Explain the specific author
choice with alternatives and cost when needed. Continue independent work.
Leave template examples separate from study evidence. Use [fork setup](../../../docs/FORK.md)
only for an explicitly requested new project. Never reinitialize a named study.

Read the selected packet and follow continuations. Same checkout resumes local
checkpoints. A new clone needs the project's durable records and an explicit
handoff for uncommitted state. Recheck changed inputs and rerun affected controls.
Never transfer local verification or assume an absent worker finished.

## Set the objective and clock

Use the [local clock helper](../../../docs/skill-session.md) from the project
root. Run `python -X utf8 .agents/skills/lab-research/scripts/session.py resume`
before resuming timed work. Pair its next action with the current task handoff.
Only the lead writes the clock. Host goal tools remain separate.

Use goal tools for an explicitly requested goal when available. Check for an
existing compatible goal first. Preserve its acceptance criteria. If unavailable,
state that and record the objective locally. Ask for missing essential scope or
timing only when needed. A bounded task can run without a timer.

For timed work save the original UTC start, deadline, task ID, deliverable and
limits in the handoff before execution. Use a clock. A conversation fork inherits
the deadline including downtime unless the user changes it. Recover missing timing
from the original instruction or ask before extending. Reassess roughly every
ten minutes and after consequential evidence. Reserve time for review and records.
Keep working through the requested period within scope. At expiry hand off any
running work. A continuation grants no extra period. Report elapsed time and
completed iterations separately. Only complete a goal whose criteria were met.

## Investigate and challenge

Apply the [evidence checks](references/evidence.md) when comparing explanations
or transferring a result. Read the selected owner's original sources.

1. Use `find`, `context ID`, `trace ID` and `impact ID --depth 2` to identify
   the premise, an overturned or conflicting result and affected consumers.
   Check exact source sections and reading limits. Use `discover COMMAND` for
   supported options. Where a Labs coordinator exists, consult its relevant
   facts, relations, readiness, graph and profiles. Apply privacy and freeze
   rules before selecting inputs. Resolve revision mismatches against source
   records. Preserve consumer pins and avoid recursive submodule initialization.
2. Compare the leading explanation with a credible rival. State what each predicts
   and which observation would separate them. Prioritize a feasible test that
   could change a decision or unblock several tasks. Give a brief justification.
3. Follow [iteration rules](../../../docs/ITERATIONS.md). Preserve the prediction,
   method, baseline, controls, tolerances and stop rule before measurement.
   Register the separate prediction commit before computing where required.
   Reproduce the baseline. A broken control means a failed attempt. Missing
   inputs mean the trial did not run. Reserve inconclusive for valid controls
   and evidence that cannot distinguish the alternatives.
4. Perform substantive lead work throughout. Check the strongest counterexample,
   recompute a key quantity or inspect source provenance. After each result
   record the observation, limit, decision change and next informative action.
   Reprioritize, stop redundant tasks and check any optimization against the same
   correctness and resource limits. Preserve negative results.
5. For a surprise, search for precedent and record the unresolved question before
   switching threads. For a proposed transfer link both owner records and revisions,
   check definitions, units, regime and shared evidence roots, and identify a
   discriminating test. Mark untested links as hypotheses. Count copied evidence
   once. Keep out-of-scope leads for later.

## Coordinate and preserve

When delegation is authorized and useful follow [delegation](../../../docs/DELEGATION.md).
Announce actual roles. Give independent workers a question, reviewed facts,
exclusive files, inputs, budget, stop rule and expected evidence. Respect the
project's role limits. Only the lead allocates record IDs. Review each wave
independently, inspect artifacts and reassign based on results. If independent
review is unavailable record the unmet gate. Self-review cannot satisfy it.

On a failed baseline preserve the failure and stop dependent work. Identify
duplicate packets by task, input revision and deliverable. Check whether a
worker is live before cancelling. Use [delegation accounting](../../../docs/delegation-cli.md)
to settle unused reservations. Reassign only after rechecking prerequisites,
remaining budget, reviewer independence and file ownership.

Use `execute` for eligible tasks, `record` for checkpoints and `handoff ID` to
verify recovery. Follow [records](../../../docs/RECORDS.md) for canonical
claims, findings, decisions and open work. Preserve statement history, assumptions,
reading levels and contradictory evidence. Include reproduction commands,
revisions, actual outputs, uncertainty and consequences. Keep private details
local. Verify the generated summary and applicable exporter status. Separate
build verification, scientific reproduction, independent review and release.
Use `finish` only for a verified, reviewed local session.

Report the decision, what changed, evidence IDs, unresolved limits and exact next
step. State when there was no significant finding. Optional requested audio may
announce stages through a configured notifier. Give percentages only for measured
counts with an explicit total. See [audio setup](../../../docs/skill-audio.md).
