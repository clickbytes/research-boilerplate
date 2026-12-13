# Dependency exploration

`tools/explore.py` is a read-only standard-library interface over the canonical typed graph in `tools/graph.py`. It exposes `main(argv)` and is routed by the project CLI. Prefix each command below with `python research.py`. The stable JSON schema identifier is `researchgraph-explore/1`.

Commands:

* `graph [--format json|graphml|jsonld|mermaid]` exports typed record nodes and their declared links. JSON includes revision, graph errors, and `shared_assumptions` (assumptions used by more than one claim).
* `contradictions` lists only explicit Markdown links whose link label says “against”, “contrary”, “counterevidence” or “refutation”. Each result is a candidate for review, not a finding that either claim is false.
* `gaps` reports explicitly unresolved claim status/comparison markers, missing source links on externally reported/comparable claims, unread sources and graph integrity errors. Optional empty assumption or evidence lists are not automatically treated as defects. These are review prompts, not evidence that a claim fails.
* `diff REVISION REVISION` compares local Git revisions at canonical record/proof file granularity. It does not check out trees or execute project code.
* `impact ID [--recursive]` reports incoming review paths from the existing graph. Without `--recursive`, the graph's default two-edge depth is used.

The graph JSON keys are `schema`, `revision`, `nodes`, `edges`, `shared_assumptions`, and `errors`. Node keys are `id`, `kind`, `title`, `status`, `path`; edge keys are `source`, `target`, `relation`. The other JSON responses have command-specific keys and the same schema marker. Output order is deterministic for a fixed input snapshot. GraphML, JSON-LD and Mermaid are derived from the same typed graph payload.

History comparison reports record additions, deletions and modifications, the status and typed links at each endpoint, and added/removed dependency edges between the supplied local revisions. It does not claim whether changed support strengthened or weakened a result; that requires reading the relevant record passages and evidence. Likewise, graph links and candidate labels express recorded structure only and do not establish truth or evidentiary sufficiency.
