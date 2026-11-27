# Literature Library Curator

[![Skill checks](https://github.com/DaXuanGarden/literature-library-curator/actions/workflows/skill-check.yml/badge.svg)](https://github.com/DaXuanGarden/literature-library-curator/actions/workflows/skill-check.yml)
[![MIT License](https://img.shields.io/github/license/DaXuanGarden/literature-library-curator)](LICENSE)

Build a reusable, source-linked literature library from a Zotero collection, a topic search, or both. Each entry keeps its citation, Zotero link, available local source, page-level evidence, curator note, and snapshot history together.

The Skill can organize visual examples, Methods, Results, tables, supplementary files, and topic-specific material such as definitions, instruments, datasets, or guidelines. The user chooses the topic and source scope; automated search and extraction remain visibly distinguishable from human review.

## Use it for

- Turning a Zotero collection into a topic-focused reading and methods library.
- Finding related items in Zotero from a natural-language topic.
- Routing external discovery to supported search tools and preserving exact queries and source provenance.
- Updating an existing library while retaining old notes and reporting new, changed, and no-longer-seen records.
- Producing linked Markdown catalogs and an Excel index that point back to Zotero records and source pages.

This Skill does not make systematic-review inclusion decisions, assess study quality, extract analysis-ready estimates, or run a meta-analysis.

## Outputs

- `README.md` with the topic, source scope, run date, counts, and review status
- `figures_and_diagrams.md`, `methods_library.md`, `results_library.md`, `tables_library.md`, `supplementary_materials.md`, and optional `topic_notes.md`
- `Topic_literature_library.xlsx` with an index and category sheets
- `source_manifest.json`, `attachment_inventory.json`, `query_log.json`, `curation_notes.json`, and `verification_manifest.json`
- `source_pages/` and optional candidate crops for private visual review
- For updates: `snapshot_diff.md`, `snapshot_diff.json`, `source_manifest.merged.json`, and `curation_notes.merged.json`

The [fictional update report example](examples/snapshot-update.example.md) shows how added, changed, and not-returned records are surfaced without deleting earlier material.

Only curate entries that make sense for the current topic. Definitions, instruments, datasets, guidelines, and similar topic-specific material can go into `topic_notes.md` with a category label.

## Requirements

Python 3.10+ is recommended. Install the local builder dependencies:

```bash
python3 -m pip install -r requirements.txt
```

The Zotero MCP tools are supplied by the user's configured runtime. The builder consumes a frozen JSON manifest; it does not connect to Zotero directly. The Skill orchestrates read-only MCP calls, records their scope, and turns the responses into a reproducible manifest.

## Install locally

Install for Codex with the Skills CLI:

```bash
npx skills add DaXuanGarden/literature-library-curator --skill literature-library-curator -a codex
```

Other compatible runtimes can use the same command with their supported agent name, or place the `literature-library-curator/` directory in their standard skills directory.

## Quick start

1. Choose collection, Zotero topic search, external discovery, or a hybrid source set.
2. Freeze the item metadata and child-attachment inventory as JSON using [`examples/source_manifest.example.json`](examples/source_manifest.example.json).
3. Add only deliberate curation notes using [`examples/curation_notes.example.json`](examples/curation_notes.example.json).
4. Build and audit:

```bash
python3 scripts/build_literature_library.py \
  --manifest /path/to/source_manifest.json \
  --curation /path/to/curation_notes.json \
  --output-dir /path/to/topic-library-2026-11-27

python3 scripts/audit_literature_library.py /path/to/topic-library-2026-11-27
```

For an incremental update, reconcile the new source snapshot with the previous library first:

```bash
python3 scripts/reconcile_snapshots.py \
  --previous /path/to/previous/source_manifest.json \
  --previous-curation /path/to/previous/curation_notes.json \
  --current /path/to/new_source_manifest.json \
  --output-dir /path/to/update-staging
```

Build the next version from `source_manifest.merged.json` and `curation_notes.merged.json` in the staging directory. The reconciliation step preserves records missing from a newer snapshot and flags changed source files for rechecking.

## Source and review discipline

- Zotero semantic search covers the active Zotero library and may be ranked or limited; it is not a database-wide systematic search.
- The exact Zotero collection, library scope, query, date, result limit/count, and attachment inventory are recorded in the snapshot.
- When requested, item-scoped Zotero highlights and notes are carried into `topic_notes.md` with their attachment key, page, original text, comment, and tags.
- External database searches are routed only through tools that are actually available. Their query strings, export identifiers, and result counts stay attached to each record.
- Automated page matches and text snippets remain candidates until someone checks the source page.
- A newer snapshot does not erase old notes. A record missing from one query is marked as not seen in that scope, not deleted.
- Changed source hashes cause the old locator to be flagged for recheck; the old text and note are retained as history.

## Verify the package

Run the isolated two-snapshot demonstration and Python syntax check:

```bash
python3 -m pip install -r requirements.txt
python3 scripts/smoke_demo.py
python3 -m compileall -q scripts
```

The demonstration uses fictional records and temporary PDFs. It checks that changed files are flagged for review, old notes are retained, and records missing from a limited search remain in the merged library.

## Example request

```text
Use $literature-library-curator to build a Chinese/English methods and figure library about wearable sleep measurement from my Zotero collection. First report the collection scope and attachment coverage. Keep each excerpt linked to its source record, local PDF, page, and screenshot. Mark all automated matches as unreviewed. Do not modify the source library. When I provide the next export, report additions and source changes while preserving my existing notes.
```

## Files

| Path | Purpose |
|---|---|
| `SKILL.md` | Topic workflow, MCP routing, scope, review states, and safety rules |
| `scripts/build_literature_library.py` | Build linked catalogs and workbook from a frozen manifest |
| `scripts/reconcile_snapshots.py` | Compare snapshots and preserve curation history |
| `scripts/audit_literature_library.py` | Check source links, attachments, workbook, and generated hashes |
| `scripts/smoke_demo.py` | Fictional two-snapshot demonstration |
| `references/` | Data contracts, routing, output format, and tool landscape |
| `examples/` | Public-safe source-manifest and curation templates |

## Privacy and reuse

Keep source PDFs, page images, Zotero exports, private notes, and personal paths in the user's project output. Do not publish these files or real collection keys. Generated page images are for source verification, not replacement artwork. For public sharing, inspect licensing and redact private locators before distribution.
