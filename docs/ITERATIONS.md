# Iterations and versions

One iteration takes one question to a decision on one branch `version/0.Y` and ends with one release `0.Y.Z`.

## Start

- After `python init.py --fork` the first version branch exists. Use `python research.py new iteration "TITLE" --question Q-NNNN --status running` there once the author chooses the question. See [fork setup](FORK.md).
- For subsequent iterations start from `main` and run `python tools/release.py --open 0.Y --question Q-NNNN`. This creates the branch and iteration and sets the version to `0.Y.0`.
- Write the prediction and what each outcome would mean. Commit the prediction on its own **before** computing a result.

## Work and close

1. Record the method, entities, versioned or checksummed inputs, command and seed. Follow the [record rules](RECORDS.md).
2. Fill in Result, Decision and What it opens. Record the claims, update question status and add the changelog entry with the direction of change. Recommend one next question and explain its priority.
3. Report what was decided, how the hypothesis changes and what follows, in that order.
4. Close on the version branch with `python tools/release.py --close`. It needs a closed iteration for this version and a non-empty Unreleased section in the changelog. Apply the [commit and test gates](../AGENTS.md#before-committing).

Roughly every third iteration consolidates checked claims into derived ones and searches the literature for claims of unknown novelty. Review the whole programme for errors, drift and overclaims before every formulation change.

## Branch policy

- `main` indexes the highest released version. Only the author's pull request merge commit from the open version branch enters it. This merge is the release. Set the repository to allow merge commits only. Never squash or rebase.
- Exactly one version branch is open at a time. Keep it after release. The pipeline sets the authoritative tag `v0.Y.Z` on merge. Never push version tags or give a tag and branch the same name.
- Use `research/<topic>` for parallel work. Reserve IDs on the open version branch before parallel branches add records. Research branches carry no version number and merge only into the open version branch.
- After merges run `python build.py` and commit regenerated output. For generated conflicts take either side, resolve the sources and rebuild. Never merge generated text by hand.

## Numbering

In `0.Y.Z`, Y identifies an iteration and Z an erratum. Rules and tooling take no number. A decision's `formulation: changed` field marks a reformulation in [VERSIONS.md](../VERSIONS.md). It requires the author's approval of the pull request.

There is no `next` branch. A version is in progress until its changelog section exists, then released. The branch check warns when `main` is in progress or a version branch holds another number.
