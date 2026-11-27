#!/usr/bin/env python3
"""Build and reconcile two temporary synthetic snapshots; no user files are read."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    import fitz
except ImportError:
    print("ERROR Install PyMuPDF from requirements.txt before running the demo.", file=sys.stderr)
    raise SystemExit(2)


SKILL_DIR = Path(__file__).resolve().parents[1]


def create_pdf(path: Path, title: str, result_text: str):
    document = fitz.open()
    page = document.new_page(width=612, height=792)
    page.insert_textbox(
        fitz.Rect(50, 50, 560, 410),
        f"{title}\n\nMethods\nFictional sensor data were collected and summarized.\n\n"
        f"Results\n{result_text}\n\nTable 1. Fictional measurement summary.\n",
        fontsize=10,
        fontname="helv",
    )
    page.insert_textbox(fitz.Rect(50, 430, 560, 470), "Figure 1. Fictional conceptual framework.", fontsize=10, fontname="helv")
    rect = fitz.Rect(150, 500, 462, 690)
    page.draw_rect(rect, color=(0.18, 0.32, 0.43), width=1.2)
    page.insert_textbox(fitz.Rect(165, 530, 447, 660), "Wearable sensor\n↓\nSleep features\n↓\nResearch outcome", fontsize=12, fontname="helv", align=1)
    document.save(path)
    document.close()


def write_manifest(path: Path, snapshot_id: str, retrieved_at: str, items: list[dict]):
    for item in items:
        item.setdefault("source_ids", [snapshot_id])
    manifest = {
        "schema_version": "1.1",
        "topic": "wearable sleep measurement",
        "snapshot": {
            "id": snapshot_id,
            "retrieved_at": retrieved_at,
            "scope_type": "zotero_semantic_search",
            "scope": "wearable sleep measurement",
            "attachment_inventory_complete": True,
            "coverage_note": "Synthetic top-result set; not exhaustive",
        },
        "collection": {"key": "", "name": "", "retrieved_at": retrieved_at, "source": "synthetic Zotero semantic search"},
        "query_log": [{"id": snapshot_id, "source": "zotero_semantic_search", "query": "wearable sleep measurement", "retrieved_at": retrieved_at, "limit": 20, "returned": len(items)}],
        "items": items,
    }
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run(command):
    result = subprocess.run(command, text=True, capture_output=True)
    print(result.stdout, end="")
    if result.returncode:
        print(result.stderr, file=sys.stderr)
    return result.returncode


def main():
    with tempfile.TemporaryDirectory(prefix="topic-library-demo-") as temp:
        root = Path(temp)
        old_pdf = root / "article-one-v1.pdf"
        changed_pdf = root / "article-one-v2.pdf"
        absent_pdf = root / "article-two.pdf"
        new_pdf = root / "article-three.pdf"
        create_pdf(old_pdf, "Fictional wearable sleep study", "Fictional outcome A was described.")
        create_pdf(changed_pdf, "Fictional wearable sleep study", "Fictional outcome A was revised in the new file.")
        create_pdf(absent_pdf, "Fictional activity monitor study", "Fictional outcome B was described.")
        create_pdf(new_pdf, "Fictional sensor validation study", "Fictional outcome C was described.")

        old_items = [
            {
                "key": "DEMO0001", "title": "Fictional wearable sleep study", "authors": ["A. Example"],
                "year": "2025", "journal": "Journal of Synthetic Methods", "doi": "10.0000/example.2025.001",
                "item_type": "journalArticle", "zotero_link": "zotero://select/library/items/DEMO0001",
                "attachments": [{"key": "PDF00001", "kind": "article_pdf", "title": old_pdf.name, "path": str(old_pdf), "mime_type": "application/pdf"}],
            },
            {
                "key": "DEMO0002", "title": "Fictional activity monitor study", "authors": ["B. Sample"],
                "year": "2024", "journal": "Journal of Synthetic Methods", "doi": "10.0000/example.2024.002",
                "item_type": "journalArticle", "zotero_link": "zotero://select/library/items/DEMO0002",
                "attachments": [{"key": "PDF00002", "kind": "article_pdf", "title": absent_pdf.name, "path": str(absent_pdf), "mime_type": "application/pdf"}],
            },
        ]
        old_manifest_path = root / "source_manifest.old.json"
        write_manifest(old_manifest_path, "snapshot-1", "2026-01-01", old_items)
        old_curation_path = root / "curation_notes.old.json"
        old_curation_path.write_text(json.dumps({
            "schema_version": "1.1",
            "items": {
                "DEMO0001": {
                    "topic_relevance": "direct",
                    "figures": {"status": "visually_reviewed", "page": 1, "classification": "conceptual_framework", "bbox_norm": [0.24, 0.62, 0.76, 0.88], "reviewer": "Example curator", "reviewed_at": "2026-01-02", "note_zh": "已核对的旧批注，演示中应保留。"},
                    "methods": {"status": "visually_reviewed", "page": 1, "quote": "Fictional sensor data were collected and summarized.", "reviewer": "Example curator", "reviewed_at": "2026-01-02", "note_zh": "已核对方法，演示中保留原文和备注。"},
                    "topic_notes": [{"category": "Instrument", "label": "Fictional wearable", "page": 1, "section": "Methods", "quote": "Fictional sensor data were collected and summarized.", "comment": "Synthetic Zotero note.", "tags": ["instrument", "demo"], "source_attachment_key": "PDF00001", "zotero_annotation_key": "ANNOT001", "status": "curator_selected", "note_zh": "保留设备主题摘录。"}],
                }
            }
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        old_output = root / "library-v1"
        if run([sys.executable, str(SKILL_DIR / "scripts" / "build_literature_library.py"), "--manifest", str(old_manifest_path), "--curation", str(old_curation_path), "--output-dir", str(old_output)]):
            return 1
        if run([sys.executable, str(SKILL_DIR / "scripts" / "audit_literature_library.py"), str(old_output)]):
            return 1

        current_items = [
            {
                "key": "DEMOREC1", "title": "Fictional wearable sleep study", "authors": ["A. Example"],
                "year": "2025", "journal": "Journal of Synthetic Methods", "doi": "10.0000/example.2025.001",
                "item_type": "journalArticle", "zotero_link": "zotero://select/library/items/DEMOREC1",
                "attachments": [{"key": "PDF00001", "kind": "article_pdf", "title": changed_pdf.name, "path": str(changed_pdf), "mime_type": "application/pdf"}],
            },
            {
                "key": "DEMO0003", "title": "Fictional sensor validation study", "authors": ["C. Reader"],
                "year": "2026", "journal": "Journal of Synthetic Methods", "doi": "10.0000/example.2026.003",
                "item_type": "journalArticle", "zotero_link": "zotero://select/library/items/DEMO0003",
                "attachments": [{"key": "PDF00003", "kind": "article_pdf", "title": new_pdf.name, "path": str(new_pdf), "mime_type": "application/pdf"}],
            },
        ]
        current_manifest_path = root / "source_manifest.current.json"
        write_manifest(current_manifest_path, "snapshot-2", "2026-02-01", current_items)
        update_dir = root / "update-staging"
        if run([
            sys.executable, str(SKILL_DIR / "scripts" / "reconcile_snapshots.py"),
            "--previous", str(old_output / "source_manifest.json"),
            "--previous-curation", str(old_output / "curation_notes.json"),
            "--current", str(current_manifest_path),
            "--output-dir", str(update_dir),
        ]):
            return 1

        diff = json.loads((update_dir / "snapshot_diff.json").read_text(encoding="utf-8"))
        if diff["counts"].get("source_file_changed") != 1 or diff["counts"].get("new") != 1 or diff["counts"].get("not_returned_by_current_search") != 1:
            print(f"FAIL unexpected diff counts: {diff['counts']}", file=sys.stderr)
            return 1
        notes = json.loads((update_dir / "curation_notes.merged.json").read_text(encoding="utf-8"))
        updated_note = notes["items"]["DEMOREC1"]
        if updated_note["methods"]["status"] != "visually_reviewed" or not updated_note["_topic_library_update"]["needs_recheck"]:
            print("FAIL prior review status/note was not preserved and flagged for recheck", file=sys.stderr)
            return 1
        merged = json.loads((update_dir / "source_manifest.merged.json").read_text(encoding="utf-8"))
        absent = next((item for item in merged["items"] if item.get("doi") == "10.0000/example.2024.002"), None)
        if not absent or absent["presence_status"] != "not_returned_by_current_search":
            print("FAIL prior record was removed or misclassified", file=sys.stderr)
            return 1
        updated = next((item for item in merged["items"] if item.get("doi") == "10.0000/example.2025.001"), None)
        if not updated or set(updated.get("source_ids", [])) != {"snapshot-1", "snapshot-2"}:
            print("FAIL per-record source provenance was not preserved", file=sys.stderr)
            return 1
        if len(merged.get("query_log", [])) != 2 or len(merged.get("snapshot_history", [])) != 2:
            print("FAIL query log or snapshot history was not carried forward", file=sys.stderr)
            return 1

        new_output = root / "library-v2"
        if run([sys.executable, str(SKILL_DIR / "scripts" / "build_literature_library.py"), "--manifest", str(update_dir / "source_manifest.merged.json"), "--curation", str(update_dir / "curation_notes.merged.json"), "--output-dir", str(new_output)]):
            return 1
        if run([sys.executable, str(SKILL_DIR / "scripts" / "audit_literature_library.py"), str(new_output)]):
            return 1
        expected = ["figures_and_diagrams.md", "methods_library.md", "results_library.md", "tables_library.md", "supplementary_materials.md", "topic_notes.md", "Topic_literature_library.xlsx", "query_log.json"]
        missing = [name for name in expected if not (new_output / name).is_file()]
        if missing:
            print(f"FAIL expected outputs missing: {missing}", file=sys.stderr)
            return 1
        methods_text = (new_output / "methods_library.md").read_text(encoding="utf-8")
        if "needs_recheck_source_changed" not in methods_text or "visually_reviewed" not in methods_text or "Fictional sensor data were collected and summarized." not in methods_text:
            print("FAIL changed-source review state or prior status is not visible", file=sys.stderr)
            return 1
        if not list((new_output / "figure_crops").glob("*.png")):
            print("FAIL candidate figure crop missing", file=sys.stderr)
            return 1
        topic_notes_text = (new_output / "topic_notes.md").read_text(encoding="utf-8")
        if "Instrument" not in topic_notes_text or "needs_recheck_source_changed" not in topic_notes_text or "ANNOT001" not in topic_notes_text or "Synthetic Zotero note." not in topic_notes_text:
            print("FAIL topic-specific note or changed-source recheck state missing", file=sys.stderr)
            return 1
        print("PASS two-snapshot demo: new record, changed PDF, preserved note, and limited-search absence handled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
