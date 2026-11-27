# Workflow and Routing

## Primary unit

The unit is a **publication report**. Preserve Zotero keys, external database IDs, and prior duplicate records as aliases. A Zotero record may have multiple attachments; retain their roles and hashes. Do not infer that reports share participants from author or title similarity.

## Source acquisition routes

| User asks for | Use | Record |
|---|---|---|
| All records in a known Zotero collection | `zotero_search_collections` when needed, then `zotero_get_collection_items`; batch children with `zotero_get_items_children` | Collection key/name, active library, retrieval date, record count, child count |
| Relevant records already in Zotero | `zotero_get_search_database_status`, then `zotero_semantic_search`; supplement with short `zotero_search_items` queries | Topic formulations, index timestamp/status, limits, returned count, query text |
| A known citation or item | `zotero_search_items`, then `zotero_get_item_metadata` | Matched item key and exact metadata returned |
| PDF outline, selected pages, or layout | `zotero_get_pdf_outline`, `zotero_read_pdf_pages`, `zotero_get_page_layout` | Attachment key, page range, tool result, and any failure |
| New biomedical discovery | PubMed MCP or installed biomedical retrieval/search Skills | Exact query, date, result count/limit, identifiers, export path |
| Citation-based discovery | `citation-chasing-mapping` or a supported related-articles function | Seed item, backward/forward direction, depth/limit, date |
| Unsupported database or incomplete connector | User-supplied RIS/CSV/BibTeX/export or a verified database-specific Skill | File hash/path, database name, export date, import status |

Zotero semantic retrieval searches the active Zotero library; it is not a search of PubMed, Scopus, Embase, Web of Science, or the whole web. A ranked/top-N result set is not a complete collection snapshot.

## Handoff boundaries

| Task | Route |
|---|---|
| Build a topic-based, source-linked literature catalog | This Skill |
| Design and execute a biomedical database search | `biomedical-search-strategy-builder`, `reference-search`, or `reference-retrieval-skill`, depending on the requested task and actual connector |
| Trace reference/citation networks | `citation-chasing-mapping` or a database tool with documented related-paper support |
| Decide eligibility for a systematic review | `meta-analysis-screening` or another review-type-specific screening Skill |
| Extract study data for statistical synthesis | `universal-paper-data-extraction`, `meta-extract`, or the relevant domain-specific extraction Skill |
| Coordinate or run a meta-analysis | `daxuan-meta-analysis` and the corresponding statistical analysis Skill |

The last three routes are handoffs only. A topic library may record what a source reports, but its tags and relevance labels do not determine eligibility, quality, or analytical compatibility.

## Snapshot and update rules

- Treat a full collection inventory, a top-N semantic search, an external database export, and a manually selected reading list as different snapshot types.
- Use a new directory for every dated build. Retain prior manifests and outputs.
- Match by DOI, PMID, Zotero keys, then exact title + first author + year. Conflicts across identifiers require manual resolution.
- Compare file content hashes independently of path. A path change with the same hash is not a content change.
- Retain records absent from a newer snapshot. Report `not_seen_in_current_snapshot`, with a subtype that reflects full collection inventory versus limited search results.
- Carry prior curation forward. For a changed PDF, preserve the old quote, note, and page, but mark them for rechecking. Do not silently relabel old review work as current.

## Recovery

1. Preserve the exact failing MCP operation and returned error.
2. Continue with operations that succeeded; one failed page-layout call does not imply all Zotero access failed.
3. Use a user-provided export or an existing local PDF path only when its source and coverage are verifiable.
4. Mark missing abstracts, attachments, OCR, and truncated searches explicitly. Do not fill gaps by guessing.
