# Data and Evidence Contract

## Source manifest

The manifest is a frozen input snapshot. It records the user's topic and scope, where records came from, when retrieval occurred, and which limits apply. Example fields:

```json
{
  "schema_version": "1.1",
  "topic": "wearable sleep measurement",
  "snapshot": {
    "id": "2026-11-27-zotero-topic-01",
    "retrieved_at": "2026-11-27",
    "scope_type": "zotero_semantic_search",
    "scope": "active personal library",
    "query_ids": ["Q1", "Q2"],
    "coverage_note": "Two semantic queries; top 20 results each"
  },
  "collection": {"key": "EXAMPLE01", "name": "Sleep methods"},
  "query_log": [
    {"id": "Q1", "source": "zotero_semantic_search", "query": "wearable sleep measurement", "limit": 20, "returned": 18}
  ],
  "items": []
}
```

Each item should preserve, when available: Zotero key and deep link; DOI; PMID or database accession; title; creators; year/date; journal; abstract; language; item type; collection memberships; search-query/source IDs; and child attachments. Each attachment records key, role, title, local path if available, URL, MIME type, availability, SHA-256, page count, and text/OCR availability.

Avoid storing credentials or unnecessary personal data in manifests. A `zotero://` key is a locator; redact it from public examples if the user's library is private.

## Stable identity and duplicate reports

Use these identifiers in order:

1. Normalized DOI.
2. PMID or stable database accession.
3. Exact Zotero item key.
4. Exact normalized title + first author + publication year.

If two identifiers point to different prior reports, create an `ambiguous_match` for manual resolution. Do not auto-merge on fuzzy title similarity. Retain all aliases after a confirmed match. These rules group publication reports; they do not infer a shared cohort, dataset, or participant sample.

## Curation notes

Keep verbatim source text separate from interpretation. A note may contain a top-level topic/library note and nested records for `figures`, `methods`, `results`, `tables`, `supplements`, and a `topic_notes` list for subject-specific material.

Recommended evidence fields:

- `status`, `page`, `printed_page`, `section`, `label`, or `caption`;
- `quote` containing only a short exact excerpt;
- `source_attachment_key` and `source_sha256`;
- `topic_notes`: optional list of `{category, label, page, section, quote, comment, tags, source_attachment_key, zotero_annotation_key, status, note_zh}` records for definitions, instruments, datasets, guidelines, or imported Zotero annotations;
- `note_zh` or another explicitly labeled interpretation field;
- `reviewer` and `reviewed_at` for human review;
- `_topic_library_update` holding prior/current status and a recheck reason.

Supported statuses: `candidate_unreviewed`, `curator_selected`, `visually_reviewed`, `author_verified`, `needs_recheck_source_changed`, `not_found_in_snapshot`, `unavailable`, and `not_applicable`. A verified state must include reviewer and date. Never promote machine-detected material to a verified state.

When a new snapshot changes an attachment hash, preserve the prior quote, locator, and note. Add a recheck flag and show the prior status as history; do not erase it or label it current until reviewed again.

## Attachment identity and change detection

Match an attachment by attachment key first, then exact normalized title + role. Compare hashes when both versions have one. A same-hash file moved to a new path is a path update, not a content change. If either hash is missing, report `change_unverified`; do not claim the file is unchanged.

Distinguish the following events:

- new report;
- bibliographic metadata changed;
- attachment added or removed from the current snapshot;
- attachment content hash changed;
- local path changed with identical hash;
- previous report not returned by the current snapshot;
- identity ambiguous or unmatched.

## Evidence excerpts

For each excerpt, store the report identity, source attachment/hash, one-based PDF page, section or table/figure label, extraction status, short quote, and linked page image. Normalize line wrapping only for readability. Preserve source typos, symbols, and numerical values. If PDF text conflicts with the rendered page, mark `needs_manual_review` and do not silently repair the quote.
