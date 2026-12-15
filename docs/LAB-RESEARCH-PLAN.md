# Research lead skill improvement plan

The template owns [lab-research](../.agents/skills/lab-research/SKILL.md).
A standalone project uses ResearchGraph. An enclosing Labs checkout supplies
optional relationships and project profiles. Keep study evidence in the owning
records. These maintenance IDs live only in this [task graph](lab-research-plan.json).

The arrows show prerequisites for acceptance. S09 is the release-readiness review.
S10 is optional. All ten nodes were exercised locally. The JSON graph links each node to its regression tests.

```mermaid
flowchart TD
  S01["S01 Ship the skill with the template"]
  S02["S02 Deliver to existing forks"]
  S03["S03 Test portable startup"]
  S04["S04 Recover an interrupted goal"]
  S05["S05 Select and challenge a hypothesis"]
  S06["S06 Check cross-project evidence"]
  S07["S07 Reassign work after evidence changes"]
  S08["S08 Check scientific status and provenance"]
  S09["S09 Accept a disposable fork"]
  S10["S10 Announce meaningful milestones"]
  S01 --> S02
  S01 --> S03
  S03 --> S04
  S03 --> S05
  S05 --> S06
  S04 --> S07
  S05 --> S07
  S06 --> S08
  S07 --> S08
  S02 --> S09
  S08 --> S09
  S04 --> S10
```

| ID | Depends on | Owner | Acceptance test |
|---|---|---|---|
| S01 | — | Template maintainer | Resolve the skill from AGENTS.md in a standalone checkout. Validate front matter and all relative links. |
| S02 | S01 | Upgrade maintainer | Preview and apply only the owned skill directory. Preserve unrelated skills. Exercise a local edit conflict and rollback. |
| S03 | S01 | CLI maintainer | Run start, handoff and discover on Windows and Linux with Unicode. Reject blocked author tasks. Distinguish template, new fork and named project. |
| S04 | S03 | Session maintainer | Use existing agentflow checkpoints. Persist start and deadline in UTC plus goal, task, revision and next action. Resume at minute 35 of 60 with 25 left. At minute 61 hand off. Test absent goal tools and changed inputs. |
| S05 | S03 | Research lead | Use find, trace, context and impact. Compare two explanations on a synthetic fixture. Freeze predictions and a discriminating control. Record why this test beats the next alternative. |
| S06 | S05 | Labs integrator | Test two consumers sharing one evidence root, one mismatched revision and an incompatible unit. Flag the mismatch, count one source, quarantine unsupported transfers. Also run without Labs. |
| S07 | S04, S05 | Coordinator | Simulate one failed baseline and one redundant assignment. Preserve failed attempts, cancel redundant work, recheck eligibility and limits. Verify exclusive file ownership, lead contribution and reviewer independence. |
| S08 | S06, S07 | Records maintainer | Exercise supports, refutes, inconclusive, failed and not-run as trial outcomes. Verify owner IDs, evidence, summary and findings export. No automatic claim promotion or changes to sealed methods. |
| S09 | S02, S08 | Independent reviewer | Exercise a clean main-only clone, upgraded named project and resumed thread. Compare against identical tasks without the skill. Report missed controls, duplicate work, unresolved questions, time and review limits. Require zero false closures and no private data exported. |
| S10 | S04 | Optional integration owner | Use an already configured notifier. Test mute, repeated events, missing backend and 80 of 100 trials. Never infer scientific progress from elapsed time. |

## Local acceptance and review limits

Run python -X utf8 build.py --test and python -X utf8 build.py --check
from the template. The [fork tests](../tests/test_fork.py) exercise a clean
main-only clone and an upgraded named project. For older runners that omit
the skill, follow the [upgrade guide](upgrade.md). Local session files stay
in the checkout. Recover from canonical records if the checkout is missing.

Windows covered Git forks and upgrade rollback. Linux in an offline Python
3.13 container covered startup in a Unicode path, rejection of a blocked
author task and the session, evidence and notification suites. Audio tests
used simulated backends. See [session recovery](skill-session.md) and
[notifications](skill-audio.md).

The synthetic test compares 2x with x+1. Both predict 2 at x=1, so use
that as the control. At x=3 they predict 6 and 4 with tolerance 0.01.
A failed control invalidates the trial even when a prediction matches.

Two separate agents received the same synthetic interrupted-session case,
one with the skill and one without. Both retained 25 minutes at minute 35,
handed off at minute 61, rejected stale verification after a CSV change,
identified the unused duplicate reservation and left the author decision
open. Neither falsely closed a claim or missed the failed control. Only
the guided response explicitly distinguished failed from inconclusive
and counted the shared measurement once. Both interpreted metres/seconds
as a rate. Separate structured tests exercise incompatible units.

The clock was simulated. One pair of responses cannot establish time savings
or productivity gains. No private study inputs were used. A separate reviewer
identified missing upgrade coverage, fixture dependencies and notifier
failure modes. The lead added regression coverage and ran final validation.
The reviewer did not independently repeat the entire corrected suite.
