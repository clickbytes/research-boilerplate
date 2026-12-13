# Analysis guide

How a reader reproduces each number. Every calculation the records or the manuscript quote has a row here: the claim, the script, its inputs, the command and what a run verifies. For a new or revised calculation, update its row in the same change.

## Rules for a calculation

- **Every random computation takes an explicit seed**, written in the script and in the iteration's method.
- **A table is written by its script and never typed.** A test regenerates it and compares it with the saved file; where a second implementation can check the result, it checks the newly generated table, not the saved one.
- **A figure that displays data is generated from the data**, not drawn.
- **An input records where it came from**: its source, its version or access date, and a checksum. Inputs that are not committed are listed in [`data/inputs.tsv`](../data/inputs.tsv).
- **A number is quoted with its denominator, its unit and its date.** A number with a time in it names what the time was.
- **Examples and self-tests are labelled as such**, and a missing input is named, not worked around.

## Guide

| Claim | Script and inputs | Run | What it checks |
| --- | --- | --- | --- |
| C-0013 | `grid.py`, rational points on adjacent cells, positive cell sizes from `tests/test_grid.py` | `python research.py check C-0013` | Squared distances scale by the square of the ratio of side lengths. |
| C-0014 | `grid.py`, endpoints and midpoint of each test interval | `python research.py check C-0014` | Squaring the local horizontal fraction leaves the endpoints in place and changes the two gaps. |
| C-0013, C-0014 | Unit circle and marked diameter in `grid.py` | `python analysis/grid.py` then `python -m unittest tests.test_grid` | Regenerate and compare [the diagram](results/grid.svg). |

The [proof](../proofs/grid.md) covers arbitrary points. The finite tests use rational arithmetic and no random seed. The illustration rounds display coordinates to pixels. It is an original diagram of our model.

## Simulations

A simulation lives in `simulations/<model>/` with a README that states the question it answers, its parameters, the command and the check. Report what the model shows and how sensitive that is to its parameters separately from empirical support: a simulation changes the status of no observation.
