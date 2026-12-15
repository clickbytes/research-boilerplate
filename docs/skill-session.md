# Timed skill sessions

From the checkout root, start a timed objective and checkpoint its next action:

```sh
python .agents/skills/lab-research/scripts/session.py start --goal "Compare methods" --task T-0001 --minutes 60 --next "Inspect the baseline"
```

The script stores the UTC start and deadline, goal, task, input revision and next
action in `.researchgraph/session.json`. It records the objective locally when
provider goal tools are unavailable. Resume in a later thread with:

```sh
python .agents/skills/lab-research/scripts/session.py resume
python .agents/skills/lab-research/scripts/session.py record --next "Check the control"
```

Resume keeps the original deadline, reports remaining seconds, and requests a
handoff once time has expired. If the checkout input fingerprint changed, it
reports `recheck inputs` so affected controls can be rerun before continuing.
`--now 2026-12-15T10:35:00Z` is available for deterministic checks; normal use
reads the current UTC clock. Keep canonical research decisions in their records
and use the agentflow handoff for project task status.
