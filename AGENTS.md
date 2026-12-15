# Working in this repository

Use English for repository text. Preserve original sources with translations where needed. Reply in the user's language.

## Resume

For sustained or resumed investigations use the [lab-research skill](.agents/skills/lab-research/SKILL.md).
Its workflow follows the project rules below and works without a Labs checkout.

1. Run `python research.py start` for current state, reversals, active iterations, blockers and next work. Use `python research.py work` for the full queue and [build/BRIEF.md](build/BRIEF.md) for a review. If startup fails, check `python research.py validate` and treat generated views as possibly stale.
2. Run `git status --short --branch`. Compare with the handoff. If the branch moved, read intervening commits first. Preserve other contributors' edits.
3. Read only what the task needs. With `python research.py`, use `find "words"` to locate IDs, `trace ID` for dependencies, `outline ID` for section names, `get ID#section` for exact text and `context ID` for evidence and limits. See [CLI](docs/CLI.md).

After startup run `python research.py handoff`. Read the selected packet or checkpoint. Use `python research.py discover` and [the agent guide](docs/AGENTS-CLI.md) for structured operations. Where the user asks to start a new project in their clean fork, run `python init.py --fork` once before adding records. Use the user's language to explain the current finding, its limits and any decision that needs them. Handle routine commands yourself.

During setup or first use of a named project, follow [framework consent](docs/upgrade.md#framework-consent). Check the author's instructions and local preference first. If undecided, ask the README question in the user's language. Continue research without changing the framework while awaiting a choice. Keep permission to maintain this project separate from permission to contribute upstream.

**Before switching threads, record anything unresolved.** Use `python research.py new task "TITLE"` for work owed, or `python research.py new question "TITLE"` for a fork in the thinking. Never delete or renumber records.

Before handoff, [record significant findings](docs/RECORDS.md#record-significant-findings-before-handoff), including negative and inconclusive results. Give the relevant IDs and the next question.

## Rules for the work in hand

Read each applicable guide before the activity. Its rules are mandatory.

- [Records](docs/RECORDS.md) for interpreting evidence, editing records or manuscript, and changing the findings index. Evidence is append-only. A claim changes status, never statement. Separate assumptions from derived results. Record reading limits honestly. Marking, finding gaps and correcting are separate passes. Keep `tools/findings.py` and the `clickbytes-findings/1` contract.
- [Iterations](docs/ITERATIONS.md) for iteration work, branching, merging and releases. Reserve IDs before parallel work. Commit predictions alone before results. Work on `research/<topic>` enters the open `version/0.Y` branch. Only the author's pull request merge commit releases it to `main`. Never push version tags. Tooling takes no version.
- [Delegation](docs/DELEGATION.md) before splitting work among models. Assign one owner per file and require independent review.

Scope, formulation, external contact and publication belong to the author. Record choices as `decide` tasks with options and costs. Record any explicit delegation.

## Before committing

- Regenerate with `python build.py`. Never hand-edit generated files, including `README.md`, `VERSIONS.md`, `TODO.md`, `OPEN_QUESTIONS.md`, `claims/README.md` and `build/`.
- Never filter a command that gates a commit. Run `python build.py --check` before every commit. Before a version run `python build.py --test` and verify each suite passes independently. After status changes read `python research.py stat` before writing the message.
- One substantive change per commit. Say what was overturned. Chain any authorised push to a successful commit with `&&`. Verify the remote branch points to it before reporting publication.

See [Framework](docs/FRAMEWORK.md) for the rationale.
