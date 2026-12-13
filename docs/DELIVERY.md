# ResearchGraph delivery plan

The author requested an implementation of the complete research and publishing workflow with smaller agents. This is the engineering plan and the shared facts sheet for the work. The coordinator owns integration, acceptance and review. Agents own only the files in their packet. No new research IDs, quotations, source comparisons or DOI checks are claimed by this plan. The sample records and the separate Newton checkout are fixtures. The findings contract stays at `clickbytes-findings/1`.

## Order and acceptance

| Stage | Deliverable | Acceptance evidence |
| --- | --- | --- |
| F1 | Self-contained default template and separate Newton playground | Clone only main, initialise and run checks. Review the main PR with the author. |
| F2 | Validated research.toml with optional features off by default | Reject invalid values. Existing record commands still work on Python 3.10 without extras. |
| F3 | Markdown, HTML, Word, PDF and JSON from the checked paper | Inspect titles, tables, links, citations, formulas, figures and draft markings on rendered samples. |
| F4 | Local preview and opt-in static Pages site | Check relative URLs, navigation, search, filters, timeline, graph, versions, downloads, theme and mobile layout under a project subpath. |
| F5 | Publication preview, downloadable releases and offline archives | Verify checksums and fail closed on missing assets. No public deploy without author action. |
| F6 | Bibliographic import, export, metadata verification and duplicate review | Test BibTeX, CSL, RIS, DOI, arXiv, Crossref, OpenAlex and Zotero with offline fixtures. Preserve reading levels and locators. |
| F7 | Reproduction and integrity reports | Test passing and changed inputs, seeds, environment, outputs, missing support, cycles, predictions and refutations. |
| F8 | Dependency exploration and history | Exercise shared assumptions, counterevidence, gaps, change impact, version comparisons, GraphML, JSON-LD and Mermaid. |
| F9 | Independent review, evidence-based audience editions and costs | Check role isolation, citations, manual acceptance, failed attempts, token and cost accounting. |
| F10 | Translation tracking, EPUB, LaTeX, JATS, ORCID, DOI metadata, Zenodo and RO-Crate | Validate packaged files and stale translations. Exercise publication adapters offline without depositing or minting a DOI. |

## Work packets

- The coordinator implements configuration, CLI routing, document conversion, publication orchestration, CI, packaging and end-to-end checks. Work in the reusable template. Keep the existing research study independent.
- Wave one assigns independent executors for verification (`tools/verification.py`), graph analysis (`tools/explore.py`) and bibliography (`tools/bibliography.py`), each with matching `tests/test_NAME.py` and `docs/NAME.md`. The coordinator reviews each implementation and runs tests.
- Wave two assigns isolated site, review and archival features after the shared interfaces are checked. Maintain a single owner per file. Recheck with independent readers before delivery.
- The graph executor owns the offline portal, the bibliography executor owns the model panel, and the verification executor revises the audit after fixture tests. The coordinator owns editions, translation tracking, packaging, archive metadata, workflows and portal integration.
- The author approved a technical pull request directly into main by merge commit after green CI for this template integration, without a research tag. Pages and Zenodo remain disabled.
- Exercise empty fork, computational, mathematical, physical, literature and historical projects. Treat observed gaps as defects. Record evidence and outstanding author choices during handoff.

## Implementation facts

Use Python 3.10+, standard library for core commands, lazy imports for optional integrations, UTF-8, and explicit paths relative to `records.ROOT`. Each command module exposes `main(argv)` returning an integer, where the coordinator routes arguments as agreed per packet. `records.load_all()` maps IDs to records with fields, kind, body and path. Use the actual schema in `tools/records.py` and the [record rules](RECORDS.md). Never silently edit evidence or treat a warning as a verdict. Never execute arbitrary project code during a read-only audit. Write build products under ignored `dist/`. Use offline tests for network adapters. Keep credentials and local logs out of publications. Use synthetic fixtures in tests and label them as such.

The author owns scope, external contact and publication. A successful local test does not establish a live deployment. GitHub Pages and archive deposits are optional. A technical change takes no research version.

## Integration review

The template is the reusable product. The worked study stays on its own branch. In a disposable checkout, the updated tools compiled the 54-record study, verified the offline archives and reproduced C-0013 and C-0014. Audit retained two warnings about their assumed premise C-0012. A regression test separates inherited example history from the first study iteration at the same path.

The document job checks all formats, embedded figures, tables, equations, portal links and archive manifests. The Windows and Linux test matrix exercises the record workflow independently. See the [publication guide](PUBLICATION.md) for a repeatable local check. Live model billing, public deployment, deposit creation and a named project's first real release remain external operations controlled by its author.
