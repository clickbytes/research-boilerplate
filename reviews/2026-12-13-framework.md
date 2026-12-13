# Framework and release review, 2026-12-13

The author requested a general working method based on the Newton example and delegated review to smaller agents. The coordinator owned edits and integration. Two independent read-only reviewers checked the guides and the release path respectively. This review covers the local working trees based on `research/newton` at `a1510ef` and `research/fork-bootstrap` at `f3f5efd`. It does not reassess the historical claims.

## Findings and disposition

- The CLI introduction directed readers to setup. It now starts with the read-only entry point. The guide reviewer initially looked for fork markers in the named example. Rechecking the reusable template confirmed its markers and naming path. The example remains a separate project.
- The release reviewer identified that the tag comparison excludes README changes. The README contains generated task status and tooling instructions. Requiring a new iteration for these edits would conflict with the version rules. The checklist now names the compared paths and calls out the limits of that check.
- Closing could run on a topic branch and notes could describe a previous release. The release tool now checks the actual branch, template state and pending entries before writing, and selects notes by project version. The self-test covers rejection and the publication decision in scratch repositories.
- The template and example now use the same review implementation. The example alone keeps the historical cases and benchmark material.

## Verification limits

Both trees passed generation, comparison and the test suites. Fork tests skipped in the named project ran in the template. The coordinator checked local links and compared paged and unpaged evidence and reverse reviews on Q-0003 in the example and Q-0001 in the template. Both grid tests passed. No live GitHub release was attempted. The release workflow still needs observation on a real authorised merge.
