# From research records to a publication

One manuscript supplies the web page, Word file and other editions. Change the chapters listed in `manuscript/ORDER.txt` and the underlying records. Regenerate with `python build.py`. The exporter checks the generated files before conversion. Keep edits out of `build/` and `dist/`.

## First export

Git and Python 3.10+ support the record workflow. Install [Pandoc](https://pandoc.org/installing.html) with support for `--embed-resources` (Pandoc 3 is recommended) for document conversion. Make `pandoc --version` work in the terminal. PDF printing also needs Chrome, Chromium or Edge. On a machine without a browser, export HTML and Word separately or remove `"pdf"` from the default list in [research.toml](../research.toml).

```sh
python build.py
python research.py export
python research.py editions
python research.py publish --dry-run
python research.py publish --verify
python research.py serve --port 8000
```

Open [the local preview](http://127.0.0.1:8000/) and stop it with Ctrl+C. The server builds once and listens only on loopback. Restart after edits. You can also extract `dist/publication/release/offline-site.zip` and open `index.html`. Keep the extracted directory together.

| Command after `python research.py` | Output |
| --- | --- |
| `export` | The configured formats under `dist/exports/`. Defaults include Markdown, HTML, DOCX, PDF and the JSON snapshot. |
| `export docx` or `export html` | Only the requested format. Each successful export replaces the whole exports directory. |
| `export all` | Also BibTeX, CSL JSON, LaTeX source, EPUB and JATS XML. Keep local figure directories beside XML and TeX. |
| `editions` | Markdown views and a PowerPoint deck under `dist/editions/`. The views extract recorded passages, decisions, claim limits and questions. Add a `## Plain language summary` to supply author-written prose. |
| `publish --dry-run` | Builds the [portal](portal.md) in `dist/publication/site/` and attachments in `dist/publication/release/`. No upload. |
| `publish --verify` | Compares both trees against their SHA-256 manifests. Rebuild to check a different revision. |

For a combined build, set `formats = ["html", "docx"]` under `[export]` and run `python research.py export`. Valid keys are `md`, `html`, `docx`, `pdf`, `json`, `bibtex`, `csl`, `latex`, `epub` and `jats`. Publication always includes Markdown, HTML and a JSON snapshot. Keep the settings portable with double-quoted strings and one assignment per line.

## Prepare the manuscript

- Set project language, discipline and optional ORCID and DOI in `research.toml`. Leave the title empty to use the project name. Keep the author in `CITATION.cff`. Only enter assigned identifiers.
- Use pipe tables, dollar-delimited math and Pandoc citations such as `[@key]` with entries in `references.bib`. Configure `math`, `bibliography` and `table_of_contents` under `[export]`. Citation rendering includes the bibliography. Check the original locators and reading limits separately.
- Address figures relative to `build/paper.md`, for example `![Measured values](../analysis/figure.png)`. Use local files inside the project. PNG or JPEG works across readers. Provide a Pandoc reference document at `templates/paper.docx` to customise Word styles.
- Check wide tables, image credits, equation layout and links in each intended reader. HTML embeds resources. Converted repository links point at the Git revision and need network access. Raw Markdown keeps its original checkout-relative links. A draft can contain local changes absent from that revision. Check the target journal's XML and style rules separately.

## Check the research

1. Run `python research.py audit` and inspect warnings. Follow the [verification guide](verification.md) before running `python research.py reproduce`. Reproduction executes project code. Enable `verification.reproduce_experiments` only after reviewing the commands. Keep credentials and private inputs out of the checkout.
2. Stage references with the [bibliography tools](bibliography.md). Check duplicates, source passages and citation keys. Remote metadata queries require an explicit request.
3. Inspect shared assumptions, gaps and changes with [graph commands](explore.md). For an independent reading, prepare a [review panel](panel.md) locally. Remote use sends selected material to the chosen endpoint. Check rates, permissions and the receipt before accepting anything.
4. Review the [record rules](RECORDS.md) and [release checklist](ITERATIONS.md#release-checklist). Run `python build.py --check` and `python build.py --test`. To repeat the document job locally, run `export all`, `publish --dry-run`, `publish --verify` through the CLI, then `python tools/check_publication.py`.

## Translate a reviewed paper

```sh
python research.py translation start pl
python research.py translation status pl
```

Edit only `translations/pl/paper.md`. Compare it with `original.md` and retain record IDs. After a human review, replace the example name below with the reviewer's name.

```sh
python research.py translation approve pl --reviewer "Reviewer name"
python research.py translation export pl
```

Approval binds both text hashes. A changed source makes the translation stale. Run `python research.py translation refresh pl` to archive the previous source, draft and review under `history/` and update the baseline. Compare the versions, edit the retained draft and review again. A changed set of IDs requires correction. Commit the reviewed files together. Publication skips unreviewed directories and rejects invalid existing reviews. Approved editions include the original and the configured formats. The JSON snapshot describes the original records.

## Decide what leaves the repository

The [CI workflow](../.github/workflows/ci.yml) tests Windows and Linux and uploads a draft artifact on pull requests and research or version branch pushes. Inspect the artifact before merging. Treat all included records, proof passages, graphs, reader editions, translations and metadata as visible to artifact readers. The research crate includes RO-Crate metadata, checksums and research outputs. Keep the Git revision for source files, analysis code and original data. Checksums detect changes against the manifest and do not authenticate its author.

- **GitHub Releases.** Enabled by default for a named project. The author's merge of a closed version into main triggers the [release workflow](../.github/workflows/release.yml). It checks the candidate, creates the tag at the merge commit and attaches the files from the release directory. Never push a tag manually. Set `publication.github_releases = false` to skip automatic tagging and release uploads. The untouched template cannot release.
- **GitHub Pages.** Disabled by default. Before closing a version, set `enabled = true` under `[website]` and select search, timeline and graph features. Configure [Pages with GitHub Actions](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages) and protect the deployment environment as appropriate. After release, manually run [Publish the reviewed site](../.github/workflows/pages.yml) on main with the exact version without the leading `v`. The tag must point at that main commit. The deploy job publishes the entire site including downloads.
- **Zenodo.** Disabled by default. `python research.py zenodo` prints proposed metadata locally. To prepare a real draft, enable `zenodo` under `[publication]` before release, check out the clean release and prepare its package. Set `ZENODO_SANDBOX_TOKEN` outside Git and run `python research.py zenodo --create-draft sandbox --confirm-version X.Y.Z` with the actual version. This uploads the crate. Inspect the draft before retrying. Production uses `production` and `ZENODO_TOKEN`. Review the [Zenodo API](https://developers.zenodo.org/) and complete publication manually. The tool does not publish a deposit or mint a DOI.
