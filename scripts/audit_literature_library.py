#!/usr/bin/env python3
"""Check source files, local links, workbook sheets, and generated hashes."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None


REQUIRED_SHEETS = ("Index", "Figures and diagrams", "Methods", "Results", "Tables", "Supplements", "Topic notes")
LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*(?:<([^>]+)>|([^\s)]+))")
SECRET_PATTERNS = [
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,})\b"),
    re.compile(r"(?i)\b(api[_ -]?key|access[_ -]?token)\s*[:=]\s*[^\s,;]{12,}"),
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def local_path(target: str, base: Path):
    target = unquote(target.split("#", 1)[0])
    parsed = urlsplit(target)
    if parsed.scheme in {"http", "https", "zotero", "mailto"}:
        return None
    if parsed.scheme == "file":
        return Path(unquote(parsed.path))
    path = Path(target)
    return path if path.is_absolute() else (base / path).resolve()


class Audit:
    def __init__(self):
        self.failures = 0
        self.warnings = 0

    def report(self, ok: bool, message: str, warn=False):
        label = "PASS" if ok else ("WARN" if warn else "FAIL")
        print(f"{label}  {message}")
        if not ok:
            if warn:
                self.warnings += 1
            else:
                self.failures += 1


def run(root: Path):
    audit = Audit()
    manifest_path = root / "source_manifest.json"
    curation_path = root / "curation_notes.json"
    verify_path = root / "verification_manifest.json"
    workbook_path = root / "Topic_literature_library.xlsx"
    query_log_path = root / "query_log.json"
    for path in (manifest_path, curation_path, verify_path):
        audit.report(path.is_file(), f"required file exists: {path.name}")
    if not manifest_path.is_file():
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    curation = json.loads(curation_path.read_text(encoding="utf-8")) if curation_path.is_file() else {"items": {}}
    items = manifest.get("items", [])
    known_keys = {key for item in items for key in item.get("source_keys", [])}
    expected_count = manifest.get("unique_report_count", len(items))
    audit.report(len(items) == expected_count, f"unique report rows = {len(items)}; declared = {expected_count}")
    reviewer_gaps = []

    def inspect_review_fields(value, trail=""):
        if isinstance(value, dict):
            status = value.get("status")
            if status in {"visually_reviewed", "author_verified"}:
                if not value.get("reviewer") or not value.get("reviewed_at"):
                    reviewer_gaps.append(trail or "curation entry")
            for key, child in value.items():
                inspect_review_fields(child, f"{trail}/{key}" if trail else str(key))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                inspect_review_fields(child, f"{trail}[{index}]")

    inspect_review_fields(curation.get("items", {}))
    audit.report(not reviewer_gaps, f"human-verified entries include reviewer/date: {len(reviewer_gaps)} gap(s)", warn=True)
    for location in reviewer_gaps[:10]:
        print(f"  add reviewer/date: {location}")
    audit.report(bool(manifest.get("topic") or manifest.get("snapshot", {}).get("scope")), "topic or snapshot scope is recorded", warn=True)
    if query_log_path.is_file():
        try:
            query_log = json.loads(query_log_path.read_text(encoding="utf-8"))
            entries = query_log.get("items", [])
            audit.report(bool(entries) or bool(manifest.get("snapshot", {}).get("scope_type")), f"query/source log contains {len(entries)} entries or a declared non-search scope", warn=True)
        except (OSError, json.JSONDecodeError):
            audit.report(False, "query_log.json is valid JSON", warn=True)
    else:
        audit.report(False, "query_log.json exists", warn=True)
    pdf_missing = []
    hash_mismatch = []
    for item in items:
        for attachment in item.get("attachments", []):
            path_value = attachment.get("path", "")
            if not path_value:
                continue
            path = Path(path_value)
            if not path.is_file():
                pdf_missing.append(f"{item.get('report_id')}: {path_value}")
            elif attachment.get("sha256") and sha256(path) != attachment["sha256"]:
                hash_mismatch.append(f"{item.get('report_id')}: {path_value}")
    audit.report(not pdf_missing, f"declared local attachment files exist: {sum(bool(a.get('path')) for i in items for a in i.get('attachments', [])) - len(pdf_missing)} checked")
    audit.report(not hash_mismatch, f"declared source hashes match: {len(hash_mismatch)} mismatch(es)")
    for message in (pdf_missing + hash_mismatch)[:20]:
        print(f"  inspect: {message}")

    broken_links = []
    bad_zotero_links = []
    markdown_files = sorted(root.glob("*.md"))
    checked = 0
    for md_path in markdown_files:
        for match in LINK_RE.finditer(md_path.read_text(encoding="utf-8", errors="replace")):
            target = (match.group(1) or match.group(2)).strip()
            if target.startswith("zotero://select/library/items/"):
                key = target.rstrip("/").rsplit("/", 1)[-1]
                if key not in known_keys:
                    bad_zotero_links.append((md_path.name, key))
                continue
            path = local_path(target, md_path.parent)
            if path is not None:
                checked += 1
                if not path.exists():
                    broken_links.append((md_path.name, target))
    audit.report(not broken_links, f"Markdown local links resolve: {checked} checked in {len(markdown_files)} files")
    audit.report(not bad_zotero_links, f"Zotero item links use keys in source manifest: {len(bad_zotero_links)} invalid")
    for filename, target in (broken_links + bad_zotero_links)[:20]:
        print(f"  broken: {filename} -> {target}")

    if not workbook_path.is_file():
        audit.report(False, "workbook exists")
    elif load_workbook is None:
        audit.report(False, "openpyxl installed to audit workbook", warn=True)
    else:
        workbook = load_workbook(workbook_path, read_only=False, data_only=False)
        sheets_ok = all(name in workbook.sheetnames for name in REQUIRED_SHEETS)
        audit.report(sheets_ok, f"required workbook sheets present: {', '.join(workbook.sheetnames)}")
        if sheets_ok:
            row_failures = []
            for name in REQUIRED_SHEETS:
                row_count = max(0, workbook[name].max_row - 1)
                if name != "Topic notes" and row_count < expected_count:
                    row_failures.append(f"{name}={row_count} (< {expected_count})")
            audit.report(not row_failures, "each catalog has at least one row per report" + (f": {', '.join(row_failures)}" if row_failures else ""))
            broken_excel = []
            checked_excel = 0
            for sheet in workbook.worksheets:
                for row in sheet.iter_rows(min_row=2):
                    for cell in row:
                        target = cell.hyperlink.target if cell.hyperlink else ""
                        if not target:
                            continue
                        local = local_path(target, root)
                        if local is not None:
                            checked_excel += 1
                            if not local.exists():
                                broken_excel.append(f"{sheet.title}!{cell.coordinate}: {target}")
            audit.report(not broken_excel, f"workbook local hyperlinks resolve: {checked_excel} checked")
            for message in broken_excel[:20]:
                print(f"  broken: {message}")
        workbook.close()

    if verify_path.is_file():
        verify = json.loads(verify_path.read_text(encoding="utf-8"))
        source_ok = verify.get("source_manifest_sha256") == sha256(manifest_path)
        curation_ok = verify.get("curation_notes_sha256") == sha256(curation_path) if curation_path.is_file() else False
        audit.report(source_ok and curation_ok, "source manifest and curation hashes match")
        stale = []
        for entry in verify.get("generated_files", []):
            path = root / entry["path"]
            if not path.is_file() or sha256(path) != entry.get("sha256"):
                stale.append(entry["path"])
        audit.report(not stale, f"generated-file hashes match: {len(verify.get('generated_files', [])) - len(stale)}/{len(verify.get('generated_files', []))}")
        for path in stale[:20]:
            print(f"  stale or missing: {path}")

    secret_files = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".md", ".json", ".csv", ".txt"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if any(pattern.search(text) for pattern in SECRET_PATTERNS):
            secret_files.append(path.relative_to(root).as_posix())
    audit.report(not secret_files, "no obvious API-key/token patterns in text outputs")
    for name in secret_files[:20]:
        print(f"  inspect before sharing: {name}")

    print(f"\nAudit result: {'PASS' if audit.failures == 0 else 'FAIL'} ({audit.failures} failures, {audit.warnings} warnings)")
    return 1 if audit.failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library_dir", help="Generated library directory")
    args = parser.parse_args()
    root = Path(args.library_dir).expanduser().resolve()
    if not root.is_dir():
        print(f"ERROR directory not found: {root}", file=sys.stderr)
        return 2
    return run(root)


if __name__ == "__main__":
    raise SystemExit(main())
