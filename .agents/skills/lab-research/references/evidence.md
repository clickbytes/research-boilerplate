# Evidence and trial outcomes

Use this procedure before deciding whether a result supports, challenges, or leaves a question unresolved.

## Select and challenge a hypothesis (S05)

1. Run `python research.py find "terms"`, `trace ID`, `context ID --details`, and `impact ID --depth 2`. Read the exact sections and source limits. `find` locates records; a mention or reconstruction is not evidence that supports a claim.
2. Write the leading explanation and a plausible rival in the iteration's **Prediction** section before looking at new results. For each, state a different observable prediction.
3. Freeze the method, baseline, tolerances, stop rule, and a control that separates those predictions. Explain why this test could change a decision or unblock work better than the next available test. Save any required prediction-only commit before measurement.
4. Reproduce the baseline. A broken control is a failed attempt; missing inputs mean not run. Reserve inconclusive for valid controls and evidence that does not distinguish the explanations. Preserve unexpected and negative results.

## Transfer evidence between studies (S06)

Before transferring a result, link both the owner record and the consumer record, with their revisions. Compare the measured quantity's definition, unit, regime, method, and relevant assumptions. Check whether both records rely on the same underlying dataset or measurement. A copied observation remains one source of evidence: cite its owner and count it once, not once per consumer.

Flag a revision mismatch for owner review; do not silently substitute the consumer's current revision. Quarantine a transfer with incompatible units or definitions until a documented conversion or bridging measurement establishes comparability. An untested relationship is a hypothesis, not support. Record the mismatch, why it matters, evidence and revisions, reproduction method, uncertainty, and next discriminating action. This review works from repository records alone; a Labs coordinator may help locate shared roots but is optional and is not authority to promote a transfer.

For a structured offline check, `python .agents/skills/lab-research/scripts/evidence.py transfer < transfer.json` accepts an `owner` object and `consumers` array. Each entry supplies `id`, `revision`, `evidence_root`, `quantity`, `unit`, and `regime`. It reports mismatch flags, quarantines incompatible transfers, and counts unique roots once. The helper does not edit records or decide truth.

## Record outcomes and provenance (S08)

Record the trial outcome in its iteration **Result**, preserving the actual observation, control validity, evidence paths, input and code revisions, command, uncertainty, and consequence. Use these terms consistently:

| Outcome | Meaning |
| --- | --- |
| supports | Valid result favors the stated prediction over its rival. |
| refutes | Valid result conflicts with the stated prediction. This describes the trial; only an author-reviewed claim status can be changed to `refuted`. |
| inconclusive | Valid controls ran, but the result does not discriminate. |
| failed | Attempt ran but a control or procedure failed; retain the failure and its cause. |
| not-run | Required inputs or access were absent; do not describe it as a negative observation. |

These are trial outcomes, not claim statuses. Do not automatically promote a claim or rewrite a sealed prediction or method. A later interpretation belongs in a dated update or a new decision; preserve the original statement and history. Link a checkable conclusion to a claim and append evidence there. Link unresolved uncertainty to a question. Update the project's findings summary through its normal generator/exporter, then verify the exported IDs and statuses agree with the source records. Findings export reports recorded status; it does not determine scientific status.

For scripted checks, `.agents/skills/lab-research/scripts/evidence.py` provides `evaluate_outcome(inputs_present, controls_valid, discriminates, prediction_favored=...)`. It returns one of the five outcome labels; retain the inputs that justify the classification in the iteration record.

## Completion check

Before handoff, verify provenance links and revisions, count shared evidence once, quarantine unsupported transfers, retain all five outcome distinctions, and inspect the generated summary and applicable findings export. Report unresolved links and the next action. Do not call a missing or invalid control inconclusive.
