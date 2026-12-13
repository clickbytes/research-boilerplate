# Static research portal

`tools/portal.py` exports a static portal from the prepared publication snapshot:

```python
portal.build(folder: Path, snapshot: dict, config: dict, downloads: list[str]) -> None
```

The caller supplies a folder that already contains `downloads/` and the listed download files. The generator writes `index.html`, `portal.css` and `portal.js` beside it. Links are relative to that folder, so the site can be hosted at a project subpath or opened locally. It makes no requests to external services and uses no remote fonts, frameworks, images or scripts.

The portal includes the hypothesis, checked/computed/reproduced/derived claims, refuted and withdrawn claims, open questions, iterations, sources, decisions, record search and status filtering, a linked interactive dependency graph, dated claim timeline, release notes and version comparison, and downloadable paper formats. Every record has one stable `#ID` anchor. Record text is escaped and rendered through a small Markdown subset; unsupported and raw HTML is displayed as text. Local record references point to their canonical record anchor. A proof reference opens its claim with the recorded locator and the cited passage or file. External HTTP links remain ordinary user-activated links and are never fetched by the site scripts.

The graph and timeline are rendered locally with SVG and standard DOM APIs. The theme preference is stored locally when browser storage is available and degrades safely when storage is disabled. `website.knowledge_graph`, `website.timeline` and `website.search` control their respective features. Search indexes record metadata, fields and section text. Use zoom, pan and reset to inspect a large graph. Filter by kind or status to narrow the record list. Selecting a record link clears filters that would hide the target.

Downloads must be existing safe basenames under `folder/downloads`. The generator rejects missing names and path traversal. It does not generate or copy paper formats; those belong to the caller's publication preparation step.
