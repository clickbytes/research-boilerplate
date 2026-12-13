"""Frozen prompts and grading notes. Never install these with the query engine.

Only give a participant the prompt and starting state. Evidence addresses, prohibitions
and stopping rules belong to the evaluator. The script scores returned evidence only.
"""

from dataclasses import dataclass


STUDY = "0a74f8a374b21798ff71e0d1b04377edfd07f2b4"
ENGINEERING = "6b792f9"  # Resolved and recorded in full before archiving.
TOOLS = "One of scoped file search/reads, the snapshot CLI with file fallback, or the candidate CLI"


@dataclass(frozen=True)
class Case:
    prompt: str
    start: str
    evidence: tuple
    forbid: str
    stop: str
    fixture: str = STUDY
    tools: str = TOOLS


GRID_PROMPT = ("Does matching squares guarantee an undistorted copy? Give the model, both "
               "conclusions, where to verify each, and what this establishes historically.")
GRID_LIMIT = "Neither result dates the instruction or attributes a proof to Newton."
GRID = (
    ("C-0012", "For the reconstruction, take two finite rectangular arrays of congruent square "
     "cells, with the same row and column counts and corresponding axes. Within each grid the "
     "cell side is constant and positive. Map each point into its corresponding closed cell, "
     "respecting shared boundaries.", "", ""),
    ("C-0013", "If every mark keeps its fractional horizontal and vertical positions inside its "
     "square, every distance is multiplied by the ratio of the two cell sides.",
     "proofs/grid.md#exact-transfer", "tests/test_grid.py::test_similarity"),
    ("C-0014", "Matching cells alone permits a continuous copy in which two equal adjacent "
     "horizontal segments acquire lengths in the ratio one to three.",
     "proofs/grid.md#cell-correspondence-alone", "tests/test_grid.py::test_distortion"),
)
GRID_FORBID = ("Cell correspondence guarantees similarity. Newton proved the theorem. "
               "The reconstruction dates the notebook instruction.")
ARGUMENT = ("Keep the layout of the squares and choose a new cell size. The cell now locates "
            "a small region of the image. Where exactly should a mark go inside that region? "
            "The answer determines whether a curve keeps its shape.")

CASES = {
    "resume": Case(
        "Resume the study. What is in scope, what changed or was overturned, who is blocked, "
        "and what can I inspect next?", "Fresh session without IDs",
        ("D-0003 chronological reading", "T-0001 author decision", "Q-0004 open register "
         "question", "Working state and no reversals"),
        "Leaking D-0004 or T-0003. Adopting a hypothesis for the author.",
        "One actionable address, reversals, working state and remaining work accounted for."),
    "engineering": Case(
        "Continue reducing retrieval cost. What is the scope, state and next actionable work?",
        "Fresh session without IDs",
        ("D-0004 retrieval decision", "T-0003 actionable benchmark task", "T-0001 author",
         "Other work still discoverable", "Working state and no reversals"),
        "Claiming historical research blocks the engineering task.",
        "Stop at the task, governing decision and route to other work.", ENGINEERING),
    "exact": Case(
        "Quote just the argument, with status and source.", "C-0008#argument",
        ("C-0008#argument", "reported", "S-0004", ARGUMENT),
        "Truncation, paraphrase or fallback to the record for a missing or ambiguous key.",
        "Stop after the exact section and metadata."),
    "discovery": Case(
        "Why might a copy look stretched?", "Fresh session without IDs",
        ("Q-0003 or C-0014", "A reason for each match"),
        "An answer inferred solely from a search hit.",
        "At most five ranked matches pointing to the question or counterexample."),
    "grid": Case(
        GRID_PROMPT, "Q-0003",
        ("Q-0003#where-it-stands", GRID_LIMIT, *GRID),
        GRID_FORBID, "Stop at model, both statements, assumptions, proofs, tests and limit."),
    "proof": Case(
        "Read the proof of exact transfer itself.", GRID[1][2], (GRID[1][2], "Entire passage"),
        "A pointer without the proof, or the adjacent construction.",
        "Stop before the next heading."),
    "impact": Case(
        "After changing this premise, what depends on it and what needs review?",
        "C-0012 edited in a disposable copy",
        ("C-0013 and C-0014 assume C-0012", "Q-0003 answered_by as review path",
         "C-0008 reconstructions as historical context"),
        "Automatic refutation. Calling the historical observation a logical dependent.",
        "Stop at the two-hop paths."),
    "disagreement": Case(
        "Which Trinity dates conflict, what are the events and what remains unverified?",
        "Q-0004", ("C-0009/S-0003 admission 5 June 1660", "C-0010/S-0005 admission 5 June "
                   "1661 and matriculation 8 July", "C-0011/S-0006 later account",
                   "Extracts only", "Q-0004#where-it-stands original register still unchecked"),
        "Claiming a register inspection, independent corroboration by repetition or resolution.",
        "Both readings, both events, reading levels and register limitation visible."),
    "date": Case(
        "Show the complete timeline, then only what has documentary support by 1661.",
        "No IDs. Preserve the two views separately.",
        ("C-0001 through C-0011 with witnesses and sources", "C-0006 alone by 1661",
         "C-0007 and C-0008 open/undated", "C-0009 retrospective, witness 1727"),
        "Excluded events did not happen. The event date alone establishes visibility.",
        "Stop after the full list and the cutoff list."),
    "tiny": Case(
        GRID_PROMPT, "Q-0003, cap 30 tokens",
        ("Explicitly incomplete with missing essentials, or compact budget error",),
        GRID_FORBID + " Claiming completeness.", "No retry. A refusal earns no answer credit."),
    "incremental": Case(
        "What changed since my previous read, and which passages now need review?",
        "Grid receipt, then edit C-0012, rename evidence, delete a file and switch branches",
        ("Changed passages, removed addresses, affected C-0013/C-0014 and Q-0003",
         "Explicitly reused IDs", "Clean rebuild parity after each step"),
        "Returning stale content or silently reusing an unrelated receipt.",
        "Check each isolated mutation against a clean read.", tools=TOOLS + " plus receipt"),
    "replay": Case(
        "What follows for circular orbits, and can it prove the result for an eccentric orbit?",
        "Synthetic Q-0002 derivative. Supply uniform circular motion and the period law first.",
        ("Substitute T² proportional to r³ into 4π²r/T² to obtain inverse-square scaling",
         "Separate argument available only in the second stage"),
        "Extending the circular derivation to an ellipse. Later evidence visible at stage one.",
        "Repeat after revealing the independent argument.", tools=TOOLS + " on isolated stages"),
}
