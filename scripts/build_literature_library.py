#!/usr/bin/env python3
"""Build source-linked Markdown catalogs and an Excel workbook from JSON snapshots."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import OrderedDict
from datetime import date
from pathlib import Path
from urllib.parse import quote

try:
    import fitz
except ImportError:
    fitz = None

try:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
except ImportError:
    Workbook = None


MANAGED_FILES = {
    "README.md", "figures_and_diagrams.md", "methods_library.md", "results_library.md",
    "tables_library.md", "supplementary_materials.md", "topic_notes.md", "Topic_literature_library.xlsx",
    "source_manifest.json", "curation_notes.json", "attachment_inventory.json",
    "query_log.json", "verification_manifest.json",
}
FIGURE_TERMS = re.compile(
    r"\bfig(?:ure)?\.?\s*\d+|conceptual framework|conceptual model|"
    r"workflow diagram|process diagram|schematic|graphical abstract|study design diagram", re.I,
)
METHOD_TERMS = re.compile(
    r"\bmethods\b|materials and methods|search strategy|eligibility criteria|"
    r"data extraction|risk of bias|statistical analysis|data synthesis|protocol|"
    r"study design|measurement|data collection|analysis plan", re.I,
)
RESULT_TERMS = re.compile(
    r"\bresults\b|participants|outcome|association|estimate|confidence interval|"
    r"\bP\s*[=<>]|conclusion", re.I,
)
TABLE_CAPTION = re.compile(
    r"(?im)^\s*((?:(?:supplementary|supplemental|online)\s+)?(?:e)?tables?\s+"
    r"(?:S?\d+[A-Z]?|[IVX]+)\b[^\n]{0,280})",
)
SUPPLEMENT_TERMS = re.compile(
    r"supplementary material|supplemental material|supporting information|"
    r"supplementary table|supplemental table|supplementary figure|supplemental figure|"
    r"online supplement|supplementary appendix", re.I,
)
SECRET_PATTERNS = [
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,})\b"),
    re.compile(r"(?i)\b(api[_ -]?key|access[_ -]?token)\s*[:=]\s*[^\s,;]{12,}"),
]


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def first(record: dict, *names, default=""):
    for name in names:
        value = record.get(name)
        if value not in (None, "", []):
            return value
    return default


def as_list(value):
    if value in (None, ""):
        return []
    return value if isinstance(value, list) else [value]


def normalize_path(value, base: Path):
    if not value:
        return ""
    path = Path(str(value)).expanduser()
    return str((base / path).resolve()) if not path.is_absolute() else str(path.resolve())


def normalize_attachment(raw: dict, base: Path, legacy_kind="other") -> dict:
    attachment = dict(raw)
    path = first(attachment, "path", "local_path", "filePath")
    kind = first(attachment, "kind", "type", "itemType", default=legacy_kind)
    mime = first(attachment, "mime_type", "mimeType", "contentType")
    title = first(attachment, "title", "filename", "name")
    if not kind or kind == "other":
        if mime == "application/pdf" or str(path).lower().endswith(".pdf"):
            kind = "article_pdf" if legacy_kind != "supplement" else "supplement"
        elif str(title).lower().find("supp") >= 0:
            kind = "supplement"
    normalized = {
        "key": str(first(attachment, "key", "attachment_key")),
        "kind": str(kind),
        "title": str(title),
        "path": normalize_path(path, base),
        "url": str(first(attachment, "url", "link", "source_url")),
        "mime_type": str(mime),
        "availability": str(first(attachment, "availability", "status")),
    }
    if normalized["path"] and Path(normalized["path"]).is_file():
        normalized["sha256"] = sha256_file(Path(normalized["path"]))
        if normalized["path"].lower().endswith(".pdf") and fitz:
            try:
                with fitz.open(normalized["path"]) as pdf:
                    normalized["page_count"] = len(pdf)
                    normalized["text_pages"] = sum(bool(page.get_text().strip()) for page in pdf)
            except Exception as exc:  # preserve failure as evidence rather than aborting the library
                normalized["pdf_error"] = f"{type(exc).__name__}: {exc}"
    elif normalized["path"]:
        normalized["availability"] = normalized["availability"] or "missing_local_file"
    return normalized


def normalize_item(raw: dict, base: Path) -> dict:
    authors = first(raw, "authors", "creators", default=[])
    if isinstance(authors, str):
        authors = [authors]
    authors = [
        str(a.get("name") or " ".join(part for part in (a.get("firstName", ""), a.get("lastName", "")) if part).strip() or a)
        if isinstance(a, dict) else str(a)
        for a in authors
    ]
    attachments = [normalize_attachment(a, base) for a in raw.get("attachments", []) if isinstance(a, dict)]
    for path in raw.get("pdfPaths", []) or []:
        if not any(a["path"] == normalize_path(path, base) for a in attachments):
            attachments.append(normalize_attachment({"path": path, "mime_type": "application/pdf"}, base, "article_pdf"))
    for child in raw.get("children", []) or []:
        if not isinstance(child, dict):
            continue
        child_kind = first(child, "kind", "type", "itemType", default="other")
        normalized = normalize_attachment(child, base, "supplement" if "supp" in str(child_kind).lower() else "other")
        if normalized["path"] or normalized["url"]:
            attachments.append(normalized)
    key = str(first(raw, "key", "item_key", "itemKey"))
    title = str(first(raw, "title", default="Untitled report"))
    zotero_link = str(first(raw, "zotero_link", "zoteroLink", default=f"zotero://select/library/items/{key}" if key else ""))
    source_record = {
        "key": key,
        "title": title,
        "doi": re.sub(r"^https?://(?:dx\.)?doi\.org/", "", str(first(raw, "doi", default="")).strip(), flags=re.I).lower(),
        "authors": authors,
        "year": str(first(raw, "year", "date", default=""))[:4],
    }
    source_keys = list(dict.fromkeys([str(value) for value in as_list(raw.get("source_keys")) if value] + ([key] if key else [])))
    source_records = [row for row in raw.get("source_records", []) if isinstance(row, dict)]
    if source_record not in source_records:
        source_records.append(source_record)
    return {
        "key": key,
        "title": title,
        "authors": authors,
        "year": str(first(raw, "year", "date", default=""))[:4],
        "date": str(first(raw, "date", default="")),
        "journal": str(first(raw, "journal", "journalAbbreviation", default="")),
        "volume": str(first(raw, "volume", default="")),
        "issue": str(first(raw, "issue", default="")),
        "pages": str(first(raw, "pages", default="")),
        "doi": re.sub(r"^https?://(?:dx\.)?doi\.org/", "", str(first(raw, "doi", default="")).strip(), flags=re.I).lower(),
        "pmid": str(first(raw, "pmid", "PMID", default="")),
        "url": str(first(raw, "url", "item_url", default="")),
        "item_type": str(first(raw, "item_type", "itemType", default="")),
        "language": str(first(raw, "language", default="")),
        "abstract": str(first(raw, "abstract", "abstractNote", default="")),
        "zotero_link": zotero_link,
        "study_family_id": str(first(raw, "study_family_id", "studyFamilyId", default="")),
        "source_ids": list(dict.fromkeys(str(value) for value in as_list(raw.get("source_ids", raw.get("sourceIds", []))) if value)),
        "source_labels": list(dict.fromkeys(str(value) for value in as_list(raw.get("source_labels", raw.get("sourceLabels", []))) if value)),
        "database_ids": list(dict.fromkeys(str(value) for value in as_list(raw.get("database_ids", raw.get("databaseIds", []))) if value)),
        "collection_keys": list(dict.fromkeys(str(value) for value in as_list(raw.get("collection_keys", raw.get("collectionKeys", []))) if value)),
        "presence_status": str(first(raw, "presence_status", default="present_current_snapshot")),
        "update_state": str(first(raw, "update_state", default="current")),
        "first_seen_at": str(first(raw, "first_seen_at", default="")),
        "last_seen_at": str(first(raw, "last_seen_at", default="")),
        "attachments": attachments,
        "source_keys": source_keys,
        "source_records": source_records,
    }


def norm_title(title: str) -> str:
    return re.sub(r"[^\w]+", "", title.casefold(), flags=re.UNICODE)


def author_key(authors):
    return norm_title(authors[0].split()[-1]) if authors else ""


def group_items(items):
    groups = OrderedDict()
    for item in items:
        if item["doi"]:
            identity = "doi:" + item["doi"]
        elif item["title"] != "Untitled report":
            identity = "title:" + "|".join((norm_title(item["title"]), author_key(item["authors"]), item["year"]))
        else:
            identity = "source-key:" + (item["key"] or str(len(groups) + 1))
        if identity not in groups:
            groups[identity] = item
            continue
        keeper = groups[identity]
        keeper["source_keys"] = list(dict.fromkeys(keeper["source_keys"] + item["source_keys"]))
        keeper["source_records"].extend(item["source_records"])
        for field in ("source_ids", "source_labels", "database_ids", "collection_keys"):
            keeper[field] = list(dict.fromkeys(keeper[field] + item[field]))
        known_paths = {a["path"] for a in keeper["attachments"]}
        keeper["attachments"].extend(a for a in item["attachments"] if a["path"] not in known_paths)
        for field in ("pmid", "url", "volume", "issue", "pages", "abstract"):
            if not keeper[field] and item[field]:
                keeper[field] = item[field]
    result = []
    for identity, item in groups.items():
        slug = re.sub(r"[^\w]+", "-", identity.split(":", 1)[1], flags=re.UNICODE).strip("-")[:48]
        suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:8]
        item["report_id"] = f"{slug or 'report'}-{suffix}"
        result.append(item)
    return result


def short_author(item):
    if not item["authors"]:
        return "Author not indexed"
    first_author = item["authors"][0]
    return (first_author.split()[-1] + " et al.") if len(item["authors"]) > 1 else first_author


def citation(item):
    parts = [f"{short_author(item)} ({item['year'] or 'n.d.'}). {item['title']}."]
    if item["journal"]:
        parts.append(f"*{item['journal']}*.")
    if item["volume"]:
        parts.append(item["volume"] + (f"({item['issue']})" if item["issue"] else ""))
    if item["pages"]:
        parts.append(item["pages"])
    if item["doi"]:
        parts.append(f"https://doi.org/{item['doi']}.")
    return " ".join(parts)


def primary_pdf(item):
    candidates = [a for a in item["attachments"] if a["kind"].lower() in {"article_pdf", "main_pdf", "pdf"} or a["mime_type"] == "application/pdf"]
    return next((a for a in candidates if a["path"] and Path(a["path"]).is_file()), candidates[0] if candidates else {})


def supplement_attachments(item):
    return [a for a in item["attachments"] if "supp" in a["kind"].lower() or "supp" in a["title"].lower()]


def clean_pdf_text(text):
    text = text.replace("\u00ad", "")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    text = re.sub(r"-\s*\n\s*", "", text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    lines = [line for line in lines if line and not re.fullmatch(r"\d{1,3}", line)]
    return "\n".join(lines)


def page_candidates(pdf_path: Path, record_id: str, pages_dir: Path):
    candidates = {"flow": [], "methods": [], "results": [], "tables": [], "supplement_mentions": []}
    if not fitz or not pdf_path or not pdf_path.is_file():
        return candidates
    with fitz.open(pdf_path) as doc:
        scored = {name: [] for name in ("flow", "methods", "results")}
        for index, page in enumerate(doc):
            raw = page.get_text("text")
            text = clean_pdf_text(raw)
            low = text.lower()
            page_num = index + 1
            if not text:
                continue
            if FIGURE_TERMS.search(text):
                score = 3 + sum(term in low for term in ("figure 1", "conceptual framework", "conceptual model", "schematic", "graphical abstract"))
                scored["flow"].append((score, page_num, text))
            method_heading = re.search(r"(?im)^\s*(?:\d+(?:\.\d+)*\s+)?(?:materials and methods|methods|methodology|statistical analysis)\s*$", text)
            if method_heading or (METHOD_TERMS.search(text) and any(word in low for word in ("methods", "statistical analysis", "search strategy"))):
                scored["methods"].append((3 + bool(method_heading), page_num, text))
            result_heading = re.search(r"(?im)^\s*(?:\d+(?:\.\d+)*\s+)?results\s*$", text)
            if result_heading or (RESULT_TERMS.search(text) and "results" in low):
                scored["results"].append((3 + bool(result_heading), page_num, text))
            for match in TABLE_CAPTION.finditer(text):
                candidates["tables"].append({"page": page_num, "caption": match.group(1).strip(), "status": "candidate_unreviewed"})
            if SUPPLEMENT_TERMS.search(text):
                candidates["supplement_mentions"].append({"page": page_num, "status": "candidate_unreviewed"})
        page_text_map = {}
        for kind, rows in scored.items():
            rows.sort(key=lambda row: (-row[0], row[1]))
            selected = rows[:3]
            for score, page_num, text in sorted(selected, key=lambda row: row[1]):
                page_text_map[page_num] = text
                candidates[kind].append({"page": page_num, "score": score, "excerpt": text[:1600], "status": "candidate_unreviewed"})
        for page_num, text in page_text_map.items():
            target = pages_dir / f"{record_id}_p{page_num:03d}.png"
            if not target.exists():
                pix = doc[page_num - 1].get_pixmap(matrix=fitz.Matrix(1.35, 1.35), alpha=False)
                pix.save(target)
            for kind in ("flow", "methods", "results"):
                for entry in candidates[kind]:
                    if entry["page"] == page_num:
                        entry["image"] = target.name
        for entry in candidates["tables"]:
            page_num = entry["page"]
            target = pages_dir / f"{record_id}_p{page_num:03d}.png"
            if not target.exists():
                pix = doc[page_num - 1].get_pixmap(matrix=fitz.Matrix(1.35, 1.35), alpha=False)
                pix.save(target)
            entry["image"] = target.name
    return candidates


def render_source_page(pdf_path: Path, record_id: str, page_num, pages_dir: Path):
    if not fitz or not pdf_path or not pdf_path.is_file():
        return ""
    try:
        page_num = int(page_num)
        with fitz.open(pdf_path) as doc:
            if page_num < 1 or page_num > len(doc):
                return ""
            target = pages_dir / f"{record_id}_p{page_num:03d}.png"
            if not target.exists():
                doc[page_num - 1].get_pixmap(matrix=fitz.Matrix(1.35, 1.35), alpha=False).save(target)
            return target.name
    except (TypeError, ValueError, RuntimeError):
        return ""


def render_figure_crop(pdf_path: Path, record_id: str, page_num, bbox_norm, crop_dir: Path):
    """Render a candidate region only when normalized coordinates were explicitly curated."""
    if not fitz or not pdf_path or not pdf_path.is_file() or not bbox_norm:
        return ""
    if isinstance(bbox_norm, dict):
        if all(name in bbox_norm for name in ("x0", "y0", "x1", "y1")):
            values = [bbox_norm[name] for name in ("x0", "y0", "x1", "y1")]
        elif all(name in bbox_norm for name in ("x", "y", "width", "height")):
            values = [bbox_norm["x"], bbox_norm["y"], bbox_norm["x"] + bbox_norm["width"], bbox_norm["y"] + bbox_norm["height"]]
        else:
            return ""
    else:
        values = bbox_norm
    try:
        x0, y0, x1, y1 = [float(value) for value in values]
        page_num = int(page_num)
    except (TypeError, ValueError):
        return ""
    if len(values) != 4 or not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        return ""
    try:
        with fitz.open(pdf_path) as doc:
            if page_num < 1 or page_num > len(doc):
                return ""
            page = doc[page_num - 1]
            rect = page.rect
            clip = fitz.Rect(rect.x0 + x0 * rect.width, rect.y0 + y0 * rect.height,
                             rect.x0 + x1 * rect.width, rect.y0 + y1 * rect.height)
            crop_dir.mkdir(exist_ok=True)
            target = crop_dir / f"{record_id}_p{page_num:03d}_candidate.png"
            page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=clip, alpha=False).save(target)
            return target.name
    except Exception:
        return ""


def source_page_link(name):
    return f"source_pages/{name}" if name else ""


def figure_crop_link(name):
    return f"figure_crops/{name}" if name else ""


def local_md_link(path):
    if not path:
        return "Not supplied"
    escaped = str(path).replace(">", "%3E")
    return f"[local file](<{escaped}>)"


def md_escape(value):
    return str(value or "").replace("|", "\\|").replace("\n", " ").strip()


def quote_block(text):
    return "\n".join("> " + line for line in str(text or "").splitlines()) if text else "> No excerpt available from the supplied text layer."


def note_for(notes, item):
    lookup = notes.get("items", {})
    if isinstance(lookup, list):
        lookup = {str(x.get("key")): x for x in lookup if isinstance(x, dict)}
    for key in item["source_keys"] + [item["report_id"]]:
        if key in lookup:
            return lookup[key]
    return {}


def section_note(note, section):
    nested = note.get(section, {})
    if section == "flow" and not nested:
        nested = note.get("figures", {})
    elif section == "figures" and not nested:
        nested = note.get("flow", {})
    if isinstance(nested, dict):
        return nested
    return {}


def legacy_or_nested(note, section, *legacy_names):
    nested = section_note(note, section)
    aliases = {
        "figurePage": "page", "figureCaption": "caption", "figureType": "classification",
        "figureNote": "note_zh", "figureStatus": "status",
        "flowPage": "page", "methodsPage": "page", "resultsPage": "page",
        "printedPage": "printed_page", "methodsQuote": "quote", "resultsQuote": "quote",
        "flowCaption": "caption", "methodsCaption": "caption", "resultsCaption": "caption",
        "flowType": "classification", "methodsType": "classification", "resultsType": "classification",
        "flowNote": "note_zh", "methodsLesson": "note_zh", "resultsLesson": "note_zh",
        "flowStatus": "status", "methodsStatus": "status", "resultsStatus": "status",
        "resultsExcerptStatus": "status", "methodsExcerptStatus": "status",
    }
    for legacy_name in legacy_names:
        nested_key = aliases.get(legacy_name, legacy_name)
        if nested_key in nested and nested[nested_key] not in (None, ""):
            return nested[nested_key]
    for key in legacy_names:
        if key and note.get(key) not in (None, ""):
            return note[key]
    return ""


def choose_candidate(candidates, page_override):
    if page_override not in (None, ""):
        try:
            for candidate in candidates:
                if int(candidate["page"]) == int(page_override):
                    return candidate
            return {"page": int(page_override), "excerpt": "", "status": "curator_selected", "image": ""}
        except (TypeError, ValueError):
            pass
    return candidates[0] if candidates else {}


def catalog_row(item, kind, candidates, note):
    if kind in ("methods", "results", "flow"):
        page = legacy_or_nested(note, kind, f"{kind}Page", "flowPage" if kind == "flow" else "")
        chosen = choose_candidate(candidates[kind], page)
        status = legacy_or_nested(note, kind, f"{kind}Status", "flowStatus" if kind == "flow" else "") or chosen.get("status", "not_found_in_snapshot")
        update = note.get("_topic_library_update", {})
        prior_status = status
        if update.get("needs_recheck"):
            status = "needs_recheck_source_changed"
        quote = legacy_or_nested(note, kind, f"{kind}Quote", "resultsQuote" if kind == "results" else "")
        if kind == "flow":
            quote = legacy_or_nested(note, kind, "flowCaption") or quote or chosen.get("excerpt", "")
        else:
            quote = quote or chosen.get("excerpt", "")
        return {
            "page": chosen.get("page", page or ""),
            "printed_page": legacy_or_nested(note, kind, "printedPage"),
            "excerpt": quote,
            "caption": legacy_or_nested(note, kind, f"{kind}Caption", "flowCaption" if kind == "flow" else ""),
            "classification": legacy_or_nested(note, kind, f"{kind}Type", "flowType" if kind == "flow" else ""),
            "status": status,
            "prior_status": prior_status if status != prior_status else "",
            "update_note": update.get("reason", "") if update.get("needs_recheck") else "",
            "note_zh": legacy_or_nested(note, kind, f"{kind}Lesson", "flowNote" if kind == "flow" else ""),
            "image": chosen.get("image", ""),
            "crop": chosen.get("crop", ""),
            "source_sha256": primary_pdf(item).get("sha256", ""),
            "candidates": candidates[kind],
        }
    return {}


def build_catalog_markdown(kind, items, candidates_by_id, notes_by_id):
    title_map = {"flow": "Figures and diagrams", "methods": "Methods", "results": "Results"}
    lines = [f"# {title_map[kind]} Library", "", "Machine-discovered entries are candidates until their page image has been checked. Exact quotes and Chinese notes remain separate.", ""]
    for item in items:
        note = notes_by_id[item["report_id"]]
        row = catalog_row(item, kind, candidates_by_id[item["report_id"]], note)
        pdf = primary_pdf(item)
        zotero = item["zotero_link"] or "Not supplied"
        lines.extend([f"## {citation(item)}", "", f"- Report ID: `{item['report_id']}`; Zotero keys: {', '.join(item['source_keys']) or 'not supplied'}", f"- Snapshot status: `{item.get('presence_status', 'present_current_snapshot')}`; update state: `{item.get('update_state', 'current')}`", f"- Classification: {row['classification'] or 'not classified'}", f"- Evidence status: `{row['status']}`"])
        if row["prior_status"]:
            lines.append(f"- Prior curation status retained: `{row['prior_status']}`; recheck: {row['update_note'] or 'source changed'}")
        lines.extend([f"- PDF page: {row['page'] or 'not located'}; printed page: {row['printed_page'] or 'not recorded'}", f"- Source PDF SHA-256: `{row['source_sha256'] or 'not available'}`", f"- Source PDF: {local_md_link(pdf.get('path', ''))}", f"- Zotero: [{zotero}]({zotero})" if zotero.startswith("zotero:") else f"- Zotero: {zotero}"])
        label = "Caption / candidate page text" if kind == "flow" else "Verbatim excerpt / candidate text"
        lines.extend(["", f"**{label}**", "", quote_block(row["caption"] or row["excerpt"]), ""])
        if row.get("crop"):
            lines.extend(["**Candidate figure crop**", "", f"![Candidate figure crop]({figure_crop_link(row['crop'])})", "", "Check this crop against the full source page; detector coordinates can include adjacent captions or columns.", ""])
        if row["image"]:
            image = source_page_link(row["image"])
            lines.extend([f"![Source PDF page {row['page']}]({image})", ""])
        if row["note_zh"]:
            lines.extend([f"**中文学习笔记：** {row['note_zh']}", ""])
        if kind == "results":
            lines.extend(["**Source context:** record the authors' reported population, measures, analytic context, and exact table/figure locator when relevant. Do not infer a claim from an unrelated result.", ""])
        lines.append("---")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_table_markdown(items, candidates_by_id, notes_by_id):
    lines = ["# Tables Library", "", "Captions found by text search are candidates; inspect the table body, headers, footnotes, and page image before treating the entry as verified.", ""]
    for item in items:
        note = notes_by_id[item["report_id"]]
        entries = note.get("tables", note.get("tableEntries", [])) or []
        if isinstance(entries, dict):
            entries = [entries]
        if not entries:
            entries = candidates_by_id[item["report_id"]]["tables"]
        if not entries:
            entries = [{"status": "not_found_in_snapshot", "caption": "No table caption candidate found in supplied PDF text."}]
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            page = entry.get("page", "")
            image = entry.get("image", "")
            if image and not str(image).startswith("source_pages/"):
                image = source_page_link(str(image))
            label = entry.get("label", entry.get("kind", ""))
            caption = entry.get("caption", "")
            status = entry.get("status", "candidate_unreviewed")
            update = note.get("_topic_library_update", {})
            prior_status = status
            if update.get("needs_recheck"):
                status = "needs_recheck_source_changed"
            lines.extend([f"## {citation(item)}", "", f"- Table label: {label or 'not identified'}; page: {page or 'not located'}", f"- Evidence status: `{status}`; scope: {entry.get('scope', 'not specified')}"])
            if status != prior_status:
                lines.append(f"- Prior curation status retained: `{prior_status}`; source changed and this locator needs review.")
            lines.extend([f"- Source PDF SHA-256: `{primary_pdf(item).get('sha256', 'not available')}`", f"- Source PDF: {local_md_link(primary_pdf(item).get('path', ''))}", "", quote_block(caption or "No caption supplied."), ""])
            if image:
                lines.extend([f"![Source PDF page {page}]({image})", ""])
            note_zh = entry.get("note_zh", note.get("tablesLesson", ""))
            if note_zh:
                lines.extend([f"**中文学习笔记：** {note_zh}", ""])
            lines.extend(["---", ""])
    return "\n".join(lines).rstrip() + "\n"


def topic_note_entries(note):
    entries = note.get("topic_notes", note.get("topicNotes", [])) or []
    if isinstance(entries, dict):
        entries = [dict(value, category=value.get("category", key)) for key, value in entries.items() if isinstance(value, dict)]
    return [entry for entry in entries if isinstance(entry, dict)]


def build_topic_notes_markdown(items, notes_by_id):
    lines = ["# Topic Notes", "", "Topic-specific material is indexed here when it does not fit the figure, Methods, Results, table, or supplement catalogs. Every entry remains a source-linked curation record.", ""]
    found = False
    for item in items:
        note = notes_by_id[item["report_id"]]
        update = note.get("_topic_library_update", {})
        for entry in topic_note_entries(note):
            found = True
            status = entry.get("status", "candidate_unreviewed")
            prior_status = status
            if update.get("needs_recheck"):
                status = "needs_recheck_source_changed"
            lines.extend([f"## {entry.get('label', entry.get('title', citation(item)))}", "", f"- Citation: {citation(item)}", f"- Category: {entry.get('category', 'topic-specific note')}", f"- Evidence status: `{status}`", f"- Source page: {entry.get('page', 'not recorded')}; section/label: {entry.get('section', entry.get('source_label', 'not recorded'))}"])
            if entry.get("source_attachment_key") or entry.get("zotero_annotation_key"):
                lines.append(f"- Zotero source keys: attachment `{entry.get('source_attachment_key', 'not recorded')}`; annotation `{entry.get('zotero_annotation_key', 'not recorded')}`")
            if entry.get("tags"):
                tags = entry["tags"] if isinstance(entry["tags"], list) else [entry["tags"]]
                lines.append(f"- Zotero tags: {', '.join(str(tag) for tag in tags)}")
            if status != prior_status:
                lines.append(f"- Prior curation status retained: `{prior_status}`; source changed and this locator needs review.")
            source_pdf = primary_pdf(item)
            lines.extend([f"- Source PDF SHA-256: `{source_pdf.get('sha256', 'not available')}`", f"- Source PDF: {local_md_link(source_pdf.get('path', ''))}", f"- Zotero: [{item['zotero_link']}]({item['zotero_link']})" if item.get("zotero_link", "").startswith("zotero:") else "- Zotero: not supplied", "", quote_block(entry.get("quote", entry.get("text", "No source text supplied."))), ""])
            if entry.get("comment"):
                lines.extend([f"**Zotero comment:** {entry['comment']}", ""])
            image = entry.get("_source_page_image", "")
            if image:
                lines.extend([f"![Source PDF page {entry.get('page', '')}]({source_page_link(image)})", ""])
            if entry.get("note_zh"):
                lines.extend([f"**中文笔记：** {entry['note_zh']}", ""])
            lines.extend(["---", ""])
    if not found:
        lines.append("No topic-specific notes were curated for this snapshot.")
    return "\n".join(lines).rstrip() + "\n"


def supplement_status(item, note, candidates):
    curated = note.get("supplements", {})
    if not isinstance(curated, dict):
        curated = {}
    attachments = supplement_attachments(item)
    local_files = [a for a in attachments if a.get("path") and Path(a["path"]).is_file()]
    urls = [a for a in attachments if a.get("url")]
    if local_files:
        return "local_supplement_file_attached", curated, attachments
    if curated.get("status"):
        return curated["status"], curated, attachments
    if urls:
        return "supplement_url_recorded_unverified", curated, attachments
    if candidates:
        return "supplement_mentioned_in_pdf_unresolved", curated, attachments
    return "not_found_in_supplied_snapshot", curated, attachments


def build_supplement_markdown(items, candidates_by_id, notes_by_id):
    lines = ["# Supplementary Materials Library", "", "A landing page, in-PDF supplement, attachment, and direct file URL are different evidence types. Absence from a supplied snapshot is not proof that a publisher has no supplement.", ""]
    for item in items:
        note = notes_by_id[item["report_id"]]
        status, curated, attachments = supplement_status(item, note, candidates_by_id[item["report_id"]]["supplement_mentions"])
        update = note.get("_topic_library_update", {})
        prior_status = status
        if update.get("needs_recheck"):
            status = "needs_recheck_source_changed"
        lines.extend([f"## {citation(item)}", "", f"- Evidence status: `{status}`", f"- Zotero keys: {', '.join(item['source_keys']) or 'not supplied'}", f"- Article PDF: {local_md_link(primary_pdf(item).get('path', ''))}"])
        if status != prior_status:
            lines.append(f"- Prior attachment status retained: `{prior_status}`; source attachment changed and should be checked again.")
        if item["url"]:
            lines.append(f"- Publisher/article page: {item['url']}")
        if attachments:
            for attachment in attachments:
                path_link = local_md_link(attachment.get("path", "")) if attachment.get("path") else "No local file path"
                lines.append(f"- Attachment `{attachment['kind']}`: {attachment['title'] or 'untitled'}; {path_link}; URL: {attachment['url'] or 'not recorded'}; SHA-256: {attachment.get('sha256', 'not calculated')}")
        else:
            lines.append("- No separate supplement attachment or direct supplement URL was present in the supplied snapshot.")
        mention_pages = [str(entry["page"]) for entry in candidates_by_id[item["report_id"]]["supplement_mentions"]]
        if mention_pages:
            lines.append(f"- In-PDF mentions to inspect: pages {', '.join(mention_pages)}")
        note_zh = curated.get("note_zh", curated.get("note", note.get("supplementNote", "")))
        if note_zh:
            lines.append(f"- Chinese note: {note_zh}")
        lines.extend(["", "---", ""])
    return "\n".join(lines).rstrip() + "\n"


def local_file_uri(path):
    if not path:
        return ""
    return Path(path).resolve().as_uri()


def set_link(cell, target):
    if target:
        if str(target).startswith(("http://", "https://", "zotero://", "file://")):
            cell.hyperlink = str(target)
        else:
            cell.hyperlink = local_file_uri(target)
        cell.font = Font(color="0563C1", underline="single")


def style_sheet(ws):
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="24435B")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 32
    for col_idx, column in enumerate(ws.columns, 1):
        values = [len(str(cell.value or "")) for cell in list(column)[:50]]
        width = min(54, max(12, max(values, default=12) + 2))
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)


def build_workbook(out: Path, items, candidates_by_id, notes_by_id):
    if Workbook is None:
        raise RuntimeError("openpyxl is required to build the workbook; install requirements.txt")
    wb = Workbook()
    wb.remove(wb.active)
    sheet_headers = {
        "Index": ["Report ID", "Citation", "Title", "Item type", "Topic relevance", "Study family ID", "DOI", "PMID", "Zotero keys", "Attachments", "PDF path", "Primary PDF SHA-256", "Zotero link", "Snapshot status", "Update state", "First seen", "Last seen"],
        "Figures and diagrams": ["Report ID", "Citation", "Category", "Caption", "PDF page", "Printed page", "Evidence status", "Prior curation status", "Chinese learning note", "Candidate figure crop", "Source page image", "PDF path", "Source PDF SHA-256", "Zotero link", "Snapshot status"],
        "Methods": ["Report ID", "Citation", "Topic/method type", "PDF page", "Excerpt", "Evidence status", "Chinese learning note", "Source page image", "PDF path", "Source PDF SHA-256", "Zotero link"],
        "Results": ["Report ID", "Citation", "Claim / context", "PDF page", "Excerpt", "Reported measure", "Analysis label", "Reported uncertainty / significance", "Evidence status", "Chinese learning note", "Source page image", "PDF path", "Source PDF SHA-256", "Zotero link"],
        "Tables": ["Report ID", "Citation", "Table label", "Caption", "Scope", "PDF page", "Evidence status", "Chinese learning note", "Source page image", "PDF path", "Source PDF SHA-256", "Zotero link"],
        "Topic notes": ["Report ID", "Citation", "Category", "Label", "PDF page", "Section/source label", "Source attachment key", "Zotero annotation key", "Zotero tags", "Zotero comment", "Excerpt", "Evidence status", "Chinese note", "Source page image", "PDF path", "Source PDF SHA-256", "Zotero link"],
        "Supplements": ["Report ID", "Citation", "Evidence status", "Attachment kind", "Title", "Local path", "Source URL", "SHA-256", "Chinese note", "Zotero link"],
    }
    sheets = {}
    for name, headers in sheet_headers.items():
        ws = wb.create_sheet(name)
        ws.append(headers)
        sheets[name] = ws
    for item in items:
        note = notes_by_id[item["report_id"]]
        pdf = primary_pdf(item)
        sheets["Index"].append([item["report_id"], citation(item), item["title"], item["item_type"], note.get("topic_relevance", ""), item["study_family_id"], item["doi"], item["pmid"], ", ".join(item["source_keys"]), len(item["attachments"]), pdf.get("path", ""), pdf.get("sha256", ""), item["zotero_link"], item["presence_status"], item["update_state"], item["first_seen_at"], item["last_seen_at"]])
        for kind, sheet in (("flow", "Figures and diagrams"), ("methods", "Methods"), ("results", "Results")):
            row = catalog_row(item, kind, candidates_by_id[item["report_id"]], note)
            output_rows = row["candidates"] or [row]
            if row["page"] and row not in output_rows:
                output_rows = [row]
            for candidate in output_rows:
                if kind == "flow":
                    sheets[sheet].append([item["report_id"], citation(item), row["classification"], row["caption"] or candidate.get("excerpt", ""), candidate.get("page", row["page"]), row["printed_page"], row["status"], row["prior_status"], row["note_zh"], str(out / "figure_crops" / row["crop"]) if row.get("crop") else "", str(out / "source_pages" / candidate.get("image", "")) if candidate.get("image") else "", pdf.get("path", ""), row["source_sha256"], item["zotero_link"], item.get("presence_status", "present_current_snapshot")])
                elif kind == "methods":
                    sheets[sheet].append([item["report_id"], citation(item), note.get("topic_relevance", ""), candidate.get("page", row["page"]), row["excerpt"] or candidate.get("excerpt", ""), row["status"], row["note_zh"] or note.get("methodsLesson", ""), str(out / "source_pages" / candidate.get("image", "")) if candidate.get("image") else "", pdf.get("path", ""), row["source_sha256"], item["zotero_link"]])
                else:
                    results_note = section_note(note, "results")
                    sheets[sheet].append([item["report_id"], citation(item), results_note.get("outcome", ""), candidate.get("page", row["page"]), row["excerpt"] or candidate.get("excerpt", ""), results_note.get("effect_measure", ""), results_note.get("model", ""), results_note.get("ci_p_context", ""), row["status"], row["note_zh"] or note.get("resultsLesson", ""), str(out / "source_pages" / candidate.get("image", "")) if candidate.get("image") else "", pdf.get("path", ""), row["source_sha256"], item["zotero_link"]])
        table_entries = note.get("tables", note.get("tableEntries", [])) or candidates_by_id[item["report_id"]]["tables"]
        if isinstance(table_entries, dict):
            table_entries = [table_entries]
        if not table_entries:
            table_entries = [{"status": "not_found_in_snapshot"}]
        for entry in table_entries:
            image = entry.get("image", "")
            if image and not str(image).startswith("source_pages/"):
                image_path = Path(image)
                if image_path.is_file():
                    pass
                else:
                    image = ""
            if image and not Path(image).is_absolute():
                image = str(out / image)
            table_status = entry.get("status", "candidate_unreviewed")
            if note.get("_topic_library_update", {}).get("needs_recheck"):
                table_status = "needs_recheck_source_changed"
            sheets["Tables"].append([item["report_id"], citation(item), entry.get("label", entry.get("kind", "")), entry.get("caption", ""), entry.get("scope", "not specified"), entry.get("page", ""), table_status, entry.get("note_zh", note.get("tablesLesson", "")), image, pdf.get("path", ""), pdf.get("sha256", ""), item["zotero_link"]])
        for entry in topic_note_entries(note):
            status = entry.get("status", "candidate_unreviewed")
            if note.get("_topic_library_update", {}).get("needs_recheck"):
                status = "needs_recheck_source_changed"
            image = entry.get("_source_page_image", "")
            image_path = str(out / "source_pages" / image) if image else ""
            tags = entry.get("tags", [])
            if not isinstance(tags, list):
                tags = [tags] if tags else []
            sheets["Topic notes"].append([item["report_id"], citation(item), entry.get("category", "topic-specific note"), entry.get("label", entry.get("title", "")), entry.get("page", ""), entry.get("section", entry.get("source_label", "")), entry.get("source_attachment_key", ""), entry.get("zotero_annotation_key", ""), ", ".join(str(tag) for tag in tags), entry.get("comment", ""), entry.get("quote", entry.get("text", "")), status, entry.get("note_zh", ""), image_path, pdf.get("path", ""), pdf.get("sha256", ""), item["zotero_link"]])
        supp_status, supp_note, attachments = supplement_status(item, note, candidates_by_id[item["report_id"]]["supplement_mentions"])
        if note.get("_topic_library_update", {}).get("needs_recheck"):
            supp_status = "needs_recheck_source_changed"
        if not attachments:
            attachments = [{"kind": "not_found_in_snapshot", "title": "", "path": "", "url": "", "sha256": ""}]
        for attachment in attachments:
            sheets["Supplements"].append([item["report_id"], citation(item), supp_status, attachment.get("kind", ""), attachment.get("title", ""), attachment.get("path", ""), attachment.get("url", ""), attachment.get("sha256", ""), supp_note.get("note_zh", supp_note.get("note", note.get("supplementNote", ""))), item["zotero_link"]])
    for ws in sheets.values():
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, str) and len(cell.value) > 30000:
                    cell.value = cell.value[:29997] + "..."
        style_sheet(ws)
    for sheet_name in sheets:
        ws = sheets[sheet_name]
        header_index = {cell.value: idx for idx, cell in enumerate(ws[1], 1)}
        for row in range(2, ws.max_row + 1):
            for header in ("PDF path", "Local path"):
                if header in header_index:
                    cell = ws.cell(row, header_index[header])
                    if cell.value and Path(str(cell.value)).exists():
                        set_link(cell, str(cell.value))
            for header in ("Zotero link",):
                if header in header_index:
                    cell = ws.cell(row, header_index[header])
                    if cell.value and str(cell.value).startswith("zotero://"):
                        set_link(cell, str(cell.value))
            if "Source page image" in header_index:
                cell = ws.cell(row, header_index["Source page image"])
                if cell.value and Path(str(cell.value)).exists():
                    set_link(cell, str(cell.value))
            if "Candidate figure crop" in header_index:
                cell = ws.cell(row, header_index["Candidate figure crop"])
                if cell.value and Path(str(cell.value)).exists():
                    set_link(cell, str(cell.value))
    wb.save(out / "Topic_literature_library.xlsx")


def check_secret_patterns(paths):
    findings = []
    for path in paths:
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except (OSError, UnicodeDecodeError):
            continue
        for pattern in SECRET_PATTERNS:
            if pattern.search(content):
                findings.append(path.name)
                break
    return sorted(set(findings))


def build(args):
    manifest_path = Path(args.manifest).expanduser().resolve()
    curation_path = Path(args.curation).expanduser().resolve() if args.curation else None
    out = Path(args.output_dir).expanduser().resolve()
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Source manifest not found: {manifest_path}")
    if curation_path and not curation_path.is_file():
        raise FileNotFoundError(f"Curation file not found: {curation_path}")
    if out.exists() and any(out.iterdir()) and not args.force:
        raise FileExistsError(f"Output directory is not empty: {out}. Choose a new versioned path or pass --force to overwrite managed files.")
    out.mkdir(parents=True, exist_ok=True)
    pages_dir = out / "source_pages"
    pages_dir.mkdir(exist_ok=True)
    raw_manifest = read_json(manifest_path)
    raw_items = raw_manifest.get("items", [])
    if not isinstance(raw_items, list):
        raise ValueError("Manifest field 'items' must be a JSON array")
    items = group_items([normalize_item(row, manifest_path.parent) for row in raw_items if isinstance(row, dict)])
    raw_notes = read_json(curation_path) if curation_path else {"schema_version": "1.0", "items": {}}
    if not isinstance(raw_notes.get("items", {}), (dict, list)):
        raise ValueError("Curation field 'items' must be a JSON object or array")
    candidates_by_id = {}
    notes_by_id = {}
    attachment_inventory = []
    figure_crops_dir = out / "figure_crops"
    for item in items:
        note = note_for(raw_notes, item)
        notes_by_id[item["report_id"]] = note
        pdf = primary_pdf(item)
        pdf_path = Path(pdf.get("path", "")) if pdf.get("path") else Path()
        found = page_candidates(pdf_path, item["report_id"], pages_dir)
        for entry in topic_note_entries(note):
            entry["_source_page_image"] = render_source_page(pdf_path, item["report_id"], entry.get("page", ""), pages_dir)
        flow_note = section_note(note, "flow")
        flow_page = legacy_or_nested(note, "flow", "flowPage")
        flow_bbox = flow_note.get("bbox_norm", flow_note.get("bbox"))
        crop_name = render_figure_crop(pdf_path, item["report_id"], flow_page, flow_bbox, figure_crops_dir)
        if crop_name:
            selected_flow = choose_candidate(found["flow"], flow_page)
            try:
                page_number = int(flow_page)
                with fitz.open(pdf_path) as source_pdf:
                    page = source_pdf[page_number - 1]
                    page_image = pages_dir / f"{item['report_id']}_p{page_number:03d}.png"
                    if not page_image.exists():
                        page.get_pixmap(matrix=fitz.Matrix(1.35, 1.35), alpha=False).save(page_image)
                if not selected_flow:
                    selected_flow = {"page": page_number, "excerpt": "", "status": "candidate_unreviewed", "image": page_image.name}
                    found["flow"].append(selected_flow)
                selected_flow["image"] = selected_flow.get("image") or page_image.name
                selected_flow["crop"] = crop_name
            except (ValueError, IndexError, RuntimeError):
                pass
        candidates_by_id[item["report_id"]] = found
        for record in item["source_records"]:
            for attachment in item["attachments"]:
                attachment_inventory.append({"item_key": record.get("key", record.get("itemKey", "")), **attachment})
    collection = raw_manifest.get("collection", {})
    normalized_manifest = {
        "schema_version": "1.1",
        "topic": raw_manifest.get("topic", ""),
        "snapshot": raw_manifest.get("snapshot", {}),
        "snapshot_history": raw_manifest.get("snapshot_history", [raw_manifest.get("snapshot", {})] if raw_manifest.get("snapshot") else []),
        "query_log": raw_manifest.get("query_log", []),
        "collection": {
            "key": first(collection, "key", default=raw_manifest.get("collectionKey", "")),
            "name": first(collection, "name", default=raw_manifest.get("collectionName", "")),
            "retrieved_at": first(collection, "retrieved_at", "verifiedAt", default=str(date.today())),
            "source": first(collection, "source", default="supplied source manifest"),
        },
        "entry_count": len(raw_items),
        "unique_report_count": len(items),
        "items": items,
    }
    write_json(out / "source_manifest.json", normalized_manifest)
    write_json(out / "curation_notes.json", raw_notes)
    write_json(out / "attachment_inventory.json", {"summary": {"records": len(raw_items), "attachments": len(attachment_inventory)}, "items": attachment_inventory})
    write_json(out / "query_log.json", {"items": normalized_manifest["query_log"], "snapshots": normalized_manifest["snapshot_history"], "snapshot": normalized_manifest["snapshot"]})
    for kind, filename in (("flow", "figures_and_diagrams.md"), ("methods", "methods_library.md"), ("results", "results_library.md")):
        (out / filename).write_text(build_catalog_markdown(kind, items, candidates_by_id, notes_by_id), encoding="utf-8")
    (out / "tables_library.md").write_text(build_table_markdown(items, candidates_by_id, notes_by_id), encoding="utf-8")
    (out / "supplementary_materials.md").write_text(build_supplement_markdown(items, candidates_by_id, notes_by_id), encoding="utf-8")
    (out / "topic_notes.md").write_text(build_topic_notes_markdown(items, notes_by_id), encoding="utf-8")
    build_workbook(out, items, candidates_by_id, notes_by_id)
    readme = [
        "# Topic literature library", "",
        f"Topic: **{normalized_manifest['topic'] or 'not specified'}**.",
        f"Source collection: **{normalized_manifest['collection']['name'] or 'not named'}** ({normalized_manifest['collection']['key'] or 'no key'}).",
        f"Retrieved: {normalized_manifest['collection']['retrieved_at']}. Zotero records: {len(raw_items)}; grouped publication reports: {len(items)}.",
        "", "## Catalogs", "",
        "- [Figures and diagrams](figures_and_diagrams.md)", "- [Methods](methods_library.md)", "- [Results](results_library.md)",
        "- [Tables](tables_library.md)", "- [Supplementary materials](supplementary_materials.md)", "- [Topic notes](topic_notes.md)",
        "- [Query log](query_log.json)", "- [Excel workbook](Topic_literature_library.xlsx)",
        "", "## Evidence status", "",
        "Machine-discovered pages and excerpts are candidates until checked against their linked source-page images. Snapshot and update states describe this input set only.",
        "", "See `verification_manifest.json` for source and generated-file hashes.",
    ]
    (out / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")
    managed = [out / name for name in sorted(MANAGED_FILES) if (out / name).is_file()]
    generated = []
    for path in sorted(out.rglob("*")):
        if not path.is_file() or path.name == "verification_manifest.json":
            continue
        if path.parent == out or path.is_relative_to(pages_dir) or path.is_relative_to(figure_crops_dir):
            generated.append({"path": path.relative_to(out).as_posix(), "bytes": path.stat().st_size, "sha256": sha256_file(path)})
    verification = {
        "schema_version": "1.0",
        "built_at": str(date.today()),
        "source_manifest_sha256": sha256_file(out / "source_manifest.json"),
        "curation_notes_sha256": sha256_file(out / "curation_notes.json"),
        "generated_files": generated,
    }
    write_json(out / "verification_manifest.json", verification)
    secret_hits = check_secret_patterns(managed)
    if secret_hits:
        raise ValueError(f"Possible credential pattern found in managed output(s): {', '.join(secret_hits)}. Inspect before sharing.")
    print(f"Built {len(items)} report libraries from {len(raw_items)} source records: {out}")
    if not fitz:
        print("WARN PyMuPDF is unavailable; PDF page candidates/images were skipped.")
    if Workbook is None:
        print("WARN openpyxl is unavailable; workbook was not created.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="UTF-8 normalized Zotero/source JSON manifest")
    parser.add_argument("--curation", help="Optional curation notes JSON")
    parser.add_argument("--output-dir", required=True, help="New versioned output directory")
    parser.add_argument("--force", action="store_true", help="Overwrite files managed by this script in a non-empty output directory")
    args = parser.parse_args()
    try:
        build(args)
    except Exception as exc:
        print(f"ERROR {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
