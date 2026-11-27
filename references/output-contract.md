# Output and Audit Contract

## Core files

| Output | Minimum contents |
|---|---|
| `README.md` | Topic, source scope/type, run date, record counts, catalog links, current limitations, review state |
| `figures_and_diagrams.md` | Citation, Zotero link, category, exact caption, PDF page, source hash, candidate/review status, full source-page image, separate learning note |
| `methods_library.md` | Short exact passage, section/page, source hash, report type, extraction status, source-page image, separate explanation |
| `results_library.md` | Exact claim or locator, population/topic context, page, measure/model only if source-reported, table/figure linkage, source image, note |
| `tables_library.md` | Exact table label/caption, page, main/supplement status, candidate state, image, note |
| `supplementary_materials.md` | Attachment/URL/in-PDF/landing-page/unresolved-mention state and supporting locator |
| `topic_notes.md` | Optional definitions, instruments, datasets, guidelines, or other topic-specific source notes with category labels and page evidence |
| `Topic_literature_library.xlsx` | `Index`, standard catalogs, and optional topic-specific notes; filters, frozen header, readable widths, local PDF and Zotero links |
| `source_manifest.json` | Dated snapshot scope, records, source IDs/aliases, metadata, Zotero links, attachment inventory, hashes |
| `query_log.json` | Exact queries, sources/tools, timestamps, limits/counts, failures and caveats |
| `curation_notes.json` | Curator selections, exact locators, concise notes, reviewer/date, update history |
| `verification_manifest.json` | Input and generated-file hashes |

Optional catalogs such as definitions, measures, datasets, protocols, code, or guidelines may be added when relevant. Do not force an inapplicable record into a catalog.

## Incremental-update outputs

| Output | Meaning |
|---|---|
| `snapshot_diff.md` | Human-readable counts and per-record changes |
| `snapshot_diff.json` | Machine-readable classification and matched identities |
| `source_manifest.merged.json` | Current records plus prior records not seen in this snapshot, with snapshot-presence status |
| `curation_notes.merged.json` | Prior notes retained and current deliberate edits overlaid; changed source pages flagged for recheck |

An absent record is retained. A limited search that does not return a record is not treated as a deletion or proof that the work no longer exists.

## Audit checks

The auditor should verify:

- manifest record counts reconcile and stable report identities are unique;
- every declared local attachment exists and matches its recorded hash when available;
- local Markdown links resolve and Zotero links refer to an item key in the snapshot;
- the workbook contains its required sheets and all local hyperlinks resolve;
- generated-file hashes match the verification manifest;
- query log identifies source scope and search limits;
- outputs contain no obvious token or API-key patterns.

These checks establish file integrity and traceability. They do not prove an excerpt is accurate, that a paper is relevant, or that a curator's interpretation is correct. Those require page-level review.

## Status language

- **Built**: output files were generated.
- **Link-audited**: local files, links, workbook structure, and hashes passed.
- **Visually reviewed**: a named reviewer checked cited page images and relevant text.
- **Author-verified**: the user confirmed selected citations, excerpts, or notes.

Always report gaps such as unavailable PDFs, search limits, stale semantic indexes, or scans without OCR. Do not report the library as comprehensive unless the source method supports that claim.
