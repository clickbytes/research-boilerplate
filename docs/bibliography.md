# Bibliography tools

The bibliography command converts and stages references for review. It does not create source records or change evidence. Reading level remains `not read` until a researcher records what they actually read; downloaded metadata, abstracts and identifiers do not advance it.

## Commands

```text
python research.py bibliography export-csl [--input references.bib] [--output FILE]
python research.py bibliography import FILE [--format auto|bibtex|csl|ris|arxiv|doi] [--remote] [--provider crossref|openalex] [--output FILE]
python research.py bibliography check [--remote] [--provider crossref|openalex]
python research.py bibliography duplicates
```

`export_csl(references_path=None)` is also available from `tools.bibliography`. It returns a list of CSL JSON item dictionaries, suitable for handing to a document conversion pipeline:

```python
from tools.bibliography import export_csl
items = export_csl()  # references.bib at the project root
```

BibTeX, CSL JSON, RIS and arXiv identifier lists are supported. Zotero local exports work through their BibTeX, CSL JSON or RIS export formats. An imported file is converted into `dist/bibliography-import-review.json` unless another output is named. This is a review proposal, not a merge into `references.bib` or source records.

## Metadata, duplicates and checks

For DOI lists, place one DOI or DOI resolver URL on each line and use `--format doi`. The offline proposal preserves those identifiers. Add `--remote` to obtain metadata. Use `check --remote` to refresh retraction signals on demand and compare results with the last review. The duplicates command reports matches within the bibliography, excluding self-matches.

The staged report identifies likely duplicates by DOI, URL or normalized title and marks common metadata fields as present or absent. With `--remote`, DOI metadata is looked up at Crossref by default; `--provider openalex` selects OpenAlex. An arXiv identifier list can be imported with `--format arxiv --remote`, which requests its public Atom metadata. Remote requests are explicit and use public endpoints without credentials. Errors are included in the report rather than silently treated as a missing work.

Metadata comparisons and retraction signals are pointers for a human to inspect. Crossref relation metadata and OpenAlex retraction flags can be incomplete or stale. A title mismatch is not proof of a wrong source, and a missing retraction signal is not proof that a work is unretracted. No result checks whether a source supports a claim, establishes its truth, or verifies a quotation. Locators such as DOI, URL, pages, volume and issue are preserved where the input format supplies them. The importer does not infer a record's reading level from metadata.

The format converters cover common bibliographic fields; they are not complete implementations of every BibTeX macro, CSL style, RIS extension or Zotero private field. BibTeX string macros and deeply nested brace expressions may need manual review. Local Zotero database access and authenticated Zotero API access are not implemented; export from Zotero to a supported local format first. The arXiv interface imports identifier lists and optionally fetches metadata; it does not search arXiv.
