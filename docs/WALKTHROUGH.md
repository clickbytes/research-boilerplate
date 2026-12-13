# Follow a question through ResearchGraph

Can a copy match every square of a grid and still distort lengths? This example has a known answer. Use it to check how little you need to read to find the argument, verify it and recognise its limits.

## Open the example

Use Git and Python 3.10 or later. This project is already initialised. After cloning, all the commands below work offline with the Python standard library.

```sh
git clone --branch research/newton https://github.com/clickbytes/research-boilerplate.git newton-demo
cd newton-demo
python research.py start
```

The [scope decision](../decisions/D-0004.md) explains why open historical questions appear in the queue. Leave them open for this exercise. To start your own project, follow the [template setup](https://github.com/clickbytes/research-boilerplate/tree/research/fork-bootstrap) in a separate clone.

## Locate the answer

```sh
python research.py find "undistorted copy" --limit 3
python research.py trace Q-0003
```

The first hit is [Q-0003](../questions/Q-0003.md). Its trace identifies two derived claims, their shared assumption [C-0012](../claims/C-0012.md), the proof sections, the tests and the closed [iteration](../iterations/I-0002.md). Stop here if you only need the locations.

For the substance, read the question with its evidence in one call. If you already have the question ID, you can start here.

```sh
python research.py context Q-0003 --max-bytes 1400
```

[C-0013](../claims/C-0013.md) shows that preserving each mark's fractional position within its square gives a uniform scale. [C-0014](../claims/C-0014.md) gives a counterexample when only the cells have to match. The footer lists omitted material. The limit counts UTF-8 bytes. See [budgets and repeated reads](CLI.md#budgets-and-repeated-reads) for optional token counting and reuse after edits.

## Read the proof you need

If the trace already gave you the exact address, skip `outline`. Otherwise it lists the available headings without their bodies.

```sh
python research.py outline C-0013 proofs/grid.md
python research.py get proofs/grid.md#cell-correspondence-alone --body
```

In the [counterexample](../proofs/grid.md#cell-correspondence-alone), squaring the horizontal fraction moves the middle mark from one half to one quarter. Equal gaps become unequal. To compare the sufficient condition, read `python research.py get proofs/grid.md#exact-transfer --body`.

In a trusted checkout, run the two linked tests explicitly. They check examples of the mappings. The general argument is in the [proof](../proofs/grid.md).

```sh
python research.py check C-0013
python research.py check C-0014
```

## Check what depends on the assumption

```sh
python research.py impact C-0012
python research.py trace C-0008
python research.py trace Q-0004
```

A change to the grid model calls for review of both mathematical claims and their answer to Q-0003. [C-0008](../claims/C-0008.md) links to the mathematics as a reconstruction only. Its historical evidence comes from an extract of [S-0004](../sources/S-0004.md). The proof cannot date the instruction or establish that Newton proved it.

[Q-0004](../questions/Q-0004.md) is a useful control. The trace lists mentioned sources and reports `no recorded answer`. A mention alone cannot settle the disputed admission date.

## Check a partial answer

```sh
python research.py impact C-0012 --depth 1
python research.py review C-0012 --reverse
python research.py review Q-0003 --details --limit 3
```

At the first level Q-0003 appears as a mention. Full reverse review reaches it through the two derived claims. The last command starts a reading list. Repeat it with the returned `--resume` option until the end marker. Check both proofs and the prediction in I-0002. For an open question, compare `python research.py review Q-0004`. Its competing accounts remain leads.

## Measure the cost

The [navigation comparison](../benchmarks/README.md#navigating-support) counts tokens returned for finding the same links and verification locations. The [reader trials](../benchmarks/README.md#local-model-trials) include the work of answering questions. Those measurements have different scopes. Use the [CLI reference](CLI.md) for other queries and the optional read-only MCP server.
