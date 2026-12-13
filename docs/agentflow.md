# Take over an investigation

Use `start`, inspect Git status and then read the current handoff. No chat history is needed. Replace example IDs with actual queue entries. The host agent runs the next permitted command, checks the response and supplies the substantive work. Text in a record is never executed as a command.

```sh
python research.py next
python research.py packet T-0002 --max-bytes 2000
python research.py execute T-0002
python research.py record T-0002 --status in_progress --failed "Appendix unavailable" --next "Locate the deposited edition"
python research.py handoff
python research.py handoff T-0002
python research.py record T-0002 --status review --decision "Recorded the reading limit" --next "Check the locator"
python research.py verify T-0002
python research.py finish T-0002
```

Next gives priority to the active iteration and then to actionable work. Blocked work includes its reasons. Packet bounds context in UTF-8 bytes and supplies a continuation for truncated records. Execute starts a local session only for an actionable task. Use `record` to append decisions and failed directions. Valid states are `in_progress`, `blocked` and `review`. Verify runs the project check. Obtain independent review before finish. Changed records require a fresh verification. Finish closes only the local session. Complete the canonical record using the [record rules](RECORDS.md).

Checkpoints in `.researchgraph/agentflow.json` survive restarts in this checkout. Handoff checks project records, manuscript, analysis, data, tests, configuration and local inputs and outputs listed in reproduction.json. A changed CSV, image or binary file invalidates verification. Review affected results and repeat reproduction before verifying again. Verification checks the build and cannot establish scientific reproducibility. It does not hash every external dataset or capture private conversation history. A new clone needs the committed records. Before switching machines or threads, put decisions, limits and open work into canonical records. Keep private operational notes out of publications.

## Advance a real iteration

After the author selects the question, follow [Iterations](ITERATIONS.md). Create the iteration on its matching version branch. Commit the prediction and method alone. Register that commit **before** computing. Replace SHA with its Git hash.

```sh
python research.py iterate
python research.py iterate I-0001 prediction SHA
python research.py iterate I-0001 compute
python research.py iterate I-0001 validate
python research.py iterate I-0001 review "Reviewer name" "Review findings"
python research.py iterate I-0001 close
```

The CLI verifies ancestry, the recorded question, the absence of a result in the prediction commit and the unchanged prediction and method. The host performs the approved analysis and writes Result before marking compute complete. Record the decision, consequences and closure in the iteration under the normal rules. Validate rebuilds and checks the views. Review records an actual independent review supplied by the coordinator. Repeat validate and review after changes. Close checks the closed record and hands control to the author. These commands do not make a commit, tag, change a claim or publish. The host must still follow the release checklist.
