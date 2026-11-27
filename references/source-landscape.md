# Comparable Tools and Guidance

This landscape narrows the product boundary: the Skill should orchestrate a source-linked topic library using the configured Zotero MCP and compatible search tools. It should not become another Zotero server, generic embedding search engine, or systematic-review workflow.

| Project/source | URL | Adjacent capability | Useful pattern | Gap this Skill addresses |
|---|---|---|---|---|
| Zotero Reader Skill | https://github.com/m3290698531-cpu/zotero-reader-skill | Search Zotero and read/locate PDF content | Direct item-to-full-text workflow | Topic snapshots, categorized reusable catalogs, and durable update history |
| Zotero MCP Search Skill | https://github.com/kerim/zotero-mcp-skill | Semantic search and Markdown output over Zotero | Query by topic and return citations | Source scope accounting, attachment provenance, curation states, and incremental reconciliation |
| Zotero Research Assistant | https://github.com/qiobn/zotero-research-assistant | Multi-source discovery and semantic indexing | Combine discovery and library search | Rebuildable evidence catalogs with per-page source hashes and preserved human notes |
| ZotPilot | https://github.com/xunhe730/ZotPilot | External discovery, Zotero organization, and incremental workflows | Close integration between discovery and Zotero library maintenance | Read-only default, cross-source snapshot provenance, and explicit handling of absent records |
| ZotSeek | https://github.com/introfini/ZotSeek | Zotero semantic retrieval and incremental indexing | Reuse a maintained index | Versioned topic-library content and change reports independent of index refresh |
| Better BibTeX | https://github.com/retorquere/zotero-better-bibtex | Stable citation keys and automatic exports | Reproducible export from Zotero changes | Source-page evidence and topic-specific curation |
| Zotero MCP Server | https://github.com/zaddyzad/zotero-mcp | MCP access to Zotero metadata and attachments | Use MCP as a tool boundary instead of duplicating the API | A user-facing workflow that records which operations succeeded and what each snapshot covers |
| Agent Skills specification | https://agentskills.io/specification | Portable Agent Skill structure | Small frontmatter, clear trigger, referenced procedures | Domain-specific contracts and synthetic update demonstration |

## Current runtime affordances

The configured Zotero MCP exposes read operations for collection listing, collection items, item metadata, child attachments, semantic search, exact/substring metadata search, PDF paths, outlines, page reads, page-layout candidates, and item-scoped annotations/notes. The Skill should discover the tools available at runtime and use only supported operations. It must not assume that the semantic index is populated or that a connector has access to all local PDFs.

The configured environment also exposes PubMed search and related-article discovery. Other sources should be used only through their actual connected MCP tools or an installed Skill that supports that database. User exports remain a valid path for unsupported databases.

## Positioning

Direct Zotero assistants generally focus on retrieval, indexing, or organizing items. This Skill owns the curation layer across a topic lifecycle: state what was searched, organize source-backed examples, tie each item to its Zotero record and page, and reconcile future snapshots while preserving human work. Its distinctive feature is not another search index; it is a transparent, reversible record of how a topic library changes.

Do not copy competitor prose, interfaces, or article figures. Use their product boundaries and MCP patterns as design references, then create original output from the user's authorized sources.
