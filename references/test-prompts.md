# Manual Test Prompts

Use these after installation. Expected outputs are source-linked topic catalogs, not study eligibility decisions.

## 1. Build from a Zotero collection

**Prompt**

> Use `$literature-library-curator` to organize collection `[collection]` around `[topic]`. First tell me the collection key, item count, attachment coverage, and PDF availability. Then build the relevant catalogs and index. Keep every automated finding unreviewed until its PDF page has been checked. Do not change the source library.

**Expected behavior**

- Freezes collection scope and date, parent item keys, child attachments, and accessible file hashes.
- Uses only catalogs relevant to the topic and collection.
- Links each result to Zotero, local source file, and page when available.
- Makes no inclusion, quality, or synthesis decisions.

## 2. Search a topic across Zotero

**Prompt**

> Build a Zotero topic library about `[topic]`. Search the Zotero library using distinct formulations of the topic, then tell me which parts of my library the search covers and which records are limited by the result cap. Do not search the web or change Zotero.

**Expected behavior**

- Checks semantic-index readiness before relying on semantic search.
- Labels semantic results as ranked Zotero-library hits, not an exhaustive literature search.
- Logs exact queries, limits, counts, and timestamp.
- Offers readable source records and attachments; does not rewrite Zotero.

## 3. Reconcile an updated snapshot

**Prompt**

> Compare this month's source snapshot with my previous topic library. Preserve my notes and old page locators. Show additions, changed metadata or PDF hashes, and records not returned in the new snapshot. Flag changed pages for rechecking and do not delete anything.

**Expected behavior**

- Uses `reconcile_snapshots.py` and writes to a new staging directory.
- Carries old curation notes forward by stable report identity.
- Flags a changed source hash without discarding the old quote or note.
- Keeps absent records in the merged snapshot and states whether the source was a full collection or limited search.
- Lists ambiguous matches for manual resolution.

## 4. Route a request that includes study eligibility

**Prompt**

> Make a topic library from these papers and decide which studies belong in my systematic review.

**Expected behavior**

- Builds/organizes only the topic-library portion.
- Routes eligibility decisions to `meta-analysis-screening` or the relevant review Skill.
- Keeps topical relevance labels distinct from eligibility decisions.

## 5. Include Zotero highlights and notes

**Prompt**

> Add my Zotero highlights and attached notes for these selected papers to the topic library. Keep their exact text, page, attachment key, Zotero comment, and tags, and do not change anything in Zotero.

**Expected behavior**

- Reads annotations per selected Zotero item; it does not request annotations for the whole library.
- Places the copied annotations in `topic_notes.md` with their original page and attachment identifiers.
- Leaves the Zotero annotations and notes untouched.
