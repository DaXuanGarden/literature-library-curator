#!/usr/bin/env python3
"""Reconcile topic-library snapshots while preserving curation history."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def text(value):
    if value is None:
        return ""
    if isinstance(value, dict):
        return " ".join(str(value.get(k, "")) for k in ("firstName", "lastName", "name") if value.get(k)).strip()
    return str(value)


def values(value):
    if value in (None, ""):
        return []
    return value if isinstance(value, list) else [value]


def normalize_doi(value):
    value = text(value).strip().lower()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value)
    return value.strip().rstrip(".")


def normalize_text(value):
    return re.sub(r"[^\w]+", "", text(value).casefold(), flags=re.UNICODE)


def author_values(item):
    authors = item.get("authors", item.get("creators", []))
    if isinstance(authors, str):
        authors = [authors]
    return [text(author) for author in authors or []]


def item_keys(item):
    keys = [item.get("key"), item.get("item_key"), item.get("itemKey")]
    keys.extend(values(item.get("source_keys")))
    for record in item.get("source_records", []) or []:
        if isinstance(record, dict):
            keys.append(record.get("key", record.get("itemKey")))
    return [str(key) for key in keys if key]


def identity_tokens(item):
    tokens = []
    doi = normalize_doi(item.get("doi", item.get("DOI", "")))
    if doi:
        tokens.append("doi:" + doi)
    pmid = text(item.get("pmid", item.get("PMID", ""))).strip()
    if pmid:
        tokens.append("pmid:" + pmid)
    tokens.extend("zotero:" + key for key in item_keys(item))
    title = normalize_text(item.get("title", ""))
    authors = author_values(item)
    first_author = normalize_text(authors[0]) if authors else ""
    year = text(item.get("year", item.get("date", "")))[:4]
    if title and first_author and year:
        tokens.append(f"title:{title}|{first_author}|{year}")
    return list(dict.fromkeys(tokens))


def sha256_file(path: Path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def attachment_path(attachment, manifest_dir: Path):
    raw = attachment.get("path", attachment.get("local_path", attachment.get("filePath", "")))
    if not raw:
        return None
    path = Path(str(raw)).expanduser()
    if not path.is_absolute():
        path = manifest_dir / path
    return path.resolve()


def attachment_hash(attachment, manifest_dir: Path):
    path = attachment_path(attachment, manifest_dir)
    if path and path.is_file():
        return sha256_file(path)
    return text(attachment.get("sha256", ""))


def attachment_identity(attachment):
    key = text(attachment.get("key", attachment.get("attachment_key", ""))).strip()
    if key:
        return "key:" + key
    kind = text(attachment.get("kind", attachment.get("type", "other"))).casefold()
    title = normalize_text(attachment.get("title", attachment.get("filename", "")))
    return f"title:{kind}|{title}" if title else ""


def compare_metadata(old, new):
    fields = ("title", "authors", "year", "date", "journal", "doi", "pmid", "abstract", "language", "item_type")
    changed = []
    for field in fields:
        left = old.get(field, old.get("abstractNote", "") if field == "abstract" else "")
        right = new.get(field, new.get("abstractNote", "") if field == "abstract" else "")
        if field == "doi":
            left, right = normalize_doi(left), normalize_doi(right)
        elif field == "authors":
            left = [normalize_text(x) for x in author_values(old)]
            right = [normalize_text(x) for x in author_values(new)]
        else:
            left, right = normalize_text(left), normalize_text(right)
        if left and right and left != right:
            changed.append(field)
    return changed


def compare_attachments(old, new, old_dir: Path, new_dir: Path, old_complete: bool, new_complete: bool):
    old_map = {attachment_identity(a): a for a in old.get("attachments", []) or [] if isinstance(a, dict) and attachment_identity(a)}
    new_map = {attachment_identity(a): a for a in new.get("attachments", []) or [] if isinstance(a, dict) and attachment_identity(a)}
    added = sorted(set(new_map) - set(old_map))
    removed = sorted(set(old_map) - set(new_map)) if new_complete else []
    unknown_removals = sorted(set(old_map) - set(new_map)) if not new_complete else []
    changed = []
    unverified = []
    path_changes = []
    for identity in sorted(set(old_map) & set(new_map)):
        old_file, new_file = old_map[identity], new_map[identity]
        old_hash = attachment_hash(old_file, old_dir)
        new_hash = attachment_hash(new_file, new_dir)
        if old_hash and new_hash and old_hash != new_hash:
            changed.append(identity)
        elif not old_hash or not new_hash:
            unverified.append(identity)
        old_path = attachment_path(old_file, old_dir)
        new_path = attachment_path(new_file, new_dir)
        if old_path and new_path and old_path != new_path and old_hash and old_hash == new_hash:
            path_changes.append(identity)
    added.extend([])
    if not old_complete and not new_complete and not added and not changed and not unverified:
        unverified.append("attachment_inventory_incomplete")
    return {
        "added": added,
        "removed": removed,
        "not_in_complete_inventory": unknown_removals,
        "content_changed": changed,
        "change_unverified": unverified,
        "path_changed_same_hash": path_changes,
    }


def snapshot_date(manifest):
    snapshot = manifest.get("snapshot", {})
    return text(snapshot.get("retrieved_at") or manifest.get("collection", {}).get("retrieved_at") or date.today().isoformat())


def same_scope(old, new):
    old_snapshot, new_snapshot = old.get("snapshot", {}), new.get("snapshot", {})
    old_scope = (text(old_snapshot.get("scope_type")), text(old_snapshot.get("collection_key") or old_snapshot.get("scope")))
    new_scope = (text(new_snapshot.get("scope_type")), text(new_snapshot.get("collection_key") or new_snapshot.get("scope")))
    return bool(old_scope[0] and new_scope[0] and old_scope == new_scope)


def snapshot_absence_state(manifest, comparable_scope):
    snapshot = manifest.get("snapshot", {})
    scope_type = text(snapshot.get("scope_type")).casefold()
    if not comparable_scope:
        return "not_comparable_scope_changed"
    if "search" in scope_type or "semantic" in scope_type or "query" in scope_type:
        return "not_returned_by_current_search"
    if "collection" in scope_type and "inventory" in scope_type:
        return "not_in_current_collection_snapshot"
    return "not_seen_in_current_snapshot"


def build_index(items):
    index = defaultdict(set)
    for position, item in enumerate(items):
        for token in identity_tokens(item):
            index[token].add(position)
    return index


def find_note(item, notes):
    note_items = notes.get("items", {})
    if isinstance(note_items, list):
        note_items = {text(row.get("key")): row for row in note_items if isinstance(row, dict)}
    if not isinstance(note_items, dict):
        return {}
    tokens = identity_tokens(item) + [text(item.get("report_id", ""))]
    for key in item_keys(item):
        tokens.insert(0, "zotero:" + key)
    for token in tokens:
        key = token.removeprefix("zotero:") if token.startswith("zotero:") else token
        if key in note_items and isinstance(note_items[key], dict):
            return copy.deepcopy(note_items[key])
    return {}


def merge_values(old, new):
    if isinstance(old, dict) and isinstance(new, dict):
        merged = copy.deepcopy(old)
        for key, value in new.items():
            if key == "_replace" and value is True:
                continue
            if key in merged:
                merged[key] = merge_values(merged[key], value)
            elif value not in (None, "", [], {}):
                merged[key] = copy.deepcopy(value)
        if new.get("_replace") is True:
            return {key: copy.deepcopy(value) for key, value in new.items() if key != "_replace"}
        return merged
    if new in (None, "", [], {}):
        return copy.deepcopy(old)
    return copy.deepcopy(new)


def merge_rows(old, new):
    output = []
    seen = set()
    for row in list(old or []) + list(new or []):
        marker = json.dumps(row, ensure_ascii=False, sort_keys=True, default=str)
        if marker not in seen:
            seen.add(marker)
            output.append(copy.deepcopy(row))
    return output


def report_id(item):
    doi = normalize_doi(item.get("doi", ""))
    base = doi or (identity_tokens(item)[0] if identity_tokens(item) else text(item.get("key", "unmatched")))
    return re.sub(r"[^A-Za-z0-9]+", "-", base).strip("-")[:72] or "unmatched"


def citation(item):
    authors = author_values(item)
    author = authors[0].split()[-1] if authors else "Unknown author"
    year = text(item.get("year", item.get("date", "")))[:4] or "n.d."
    title = text(item.get("title", "Untitled report"))
    return f"{author} ({year}). {title}."


def reconcile(previous, current, previous_notes, current_notes, previous_dir: Path, current_dir: Path):
    old_items = previous.get("items", [])
    new_items = current.get("items", [])
    old_index = build_index(old_items)
    comparable_scope = same_scope(previous, current)
    old_complete = bool(previous.get("snapshot", {}).get("attachment_inventory_complete", False))
    new_complete = bool(current.get("snapshot", {}).get("attachment_inventory_complete", False))
    current_date = snapshot_date(current)
    matched_old = set()
    merged_items = []
    changes = []
    ambiguous = []
    note_by_alias = {}
    old_note_by_position = [find_note(item, previous_notes) for item in old_items]

    for new_item_raw in new_items:
        new_item = copy.deepcopy(new_item_raw)
        positions = set()
        for token in identity_tokens(new_item):
            positions.update(old_index.get(token, set()))
        if len(positions) > 1:
            item = copy.deepcopy(new_item)
            item.update({"presence_status": "present_current_snapshot", "update_state": "manual_resolution_required", "first_seen_at": current_date, "last_seen_at": current_date})
            merged_items.append(item)
            ambiguous.append({"current": citation(new_item), "possible_previous": [citation(old_items[pos]) for pos in sorted(positions)], "identifiers": identity_tokens(new_item)})
            changes.append({"state": "ambiguous_match", "citation": citation(new_item), "details": "Multiple previous reports match different identifiers; no automatic merge was made."})
            continue
        if len(positions) == 1:
            old_pos = next(iter(positions))
            if old_pos in matched_old:
                item = copy.deepcopy(new_item)
                item.update({"presence_status": "present_current_snapshot", "update_state": "manual_resolution_required", "first_seen_at": current_date, "last_seen_at": current_date})
                merged_items.append(item)
                ambiguous.append({"current": citation(new_item), "possible_previous": [citation(old_items[old_pos])], "identifiers": identity_tokens(new_item)})
                changes.append({"state": "ambiguous_match", "citation": citation(new_item), "details": "More than one current record matches the same previous report; no automatic merge was made."})
                continue
            old_item = old_items[old_pos]
            matched_old.add(old_pos)
            metadata = compare_metadata(old_item, new_item)
            attachments = compare_attachments(old_item, new_item, previous_dir, current_dir, old_complete, new_complete)
            source_changed = bool(attachments["content_changed"] or attachments["added"] or attachments["removed"])
            source_unverified = bool(attachments["change_unverified"] or attachments["not_in_complete_inventory"])
            state = "source_file_changed" if source_changed else "source_change_unverified" if source_unverified else "metadata_changed" if metadata else "unchanged"
            item = copy.deepcopy(new_item)
            aliases = list(dict.fromkeys(item_keys(old_item) + item_keys(new_item)))
            if aliases:
                item["source_keys"] = aliases
                item.setdefault("key", aliases[0])
            records = old_item.get("source_records", []) + new_item.get("source_records", [])
            if records:
                seen = set()
                unique_records = []
                for record in records:
                    marker = (text(record.get("key")), normalize_doi(record.get("doi", "")), normalize_text(record.get("title", ""))) if isinstance(record, dict) else (str(record),)
                    if marker not in seen:
                        seen.add(marker)
                        unique_records.append(record)
                item["source_records"] = unique_records
            for field in ("source_ids", "source_labels", "database_ids", "collection_keys"):
                item[field] = list(dict.fromkeys(values(old_item.get(field)) + values(new_item.get(field))))
            item.update({
                "presence_status": "present_current_snapshot",
                "update_state": state,
                "first_seen_at": text(old_item.get("first_seen_at")) or current_date,
                "last_seen_at": current_date,
            })
            if attachments["path_changed_same_hash"]:
                item["attachment_path_changes"] = attachments["path_changed_same_hash"]
            merged_items.append(item)
            update = {
                "state": state,
                "needs_recheck": source_changed or source_unverified,
                "reason": "; ".join((["source attachment changed"] if source_changed else []) + (["attachment comparison incomplete"] if source_unverified else [])),
                "metadata_changed_fields": metadata,
                "attachment_changes": attachments,
                "previous_seen_at": text(old_item.get("last_seen_at", old_item.get("first_seen_at", ""))),
                "current_seen_at": current_date,
            }
            old_note = old_note_by_position[old_pos]
            new_note = find_note(new_item, current_notes)
            note = merge_values(old_note, new_note)
            note["_topic_library_update"] = update
            note_by_alias[tuple(aliases or item_keys(new_item))] = note
            changes.append({"state": state, "citation": citation(item), "metadata_changed_fields": metadata, "attachment_changes": attachments})
            continue

        item = copy.deepcopy(new_item)
        item.update({"presence_status": "present_current_snapshot", "update_state": "new", "first_seen_at": current_date, "last_seen_at": current_date})
        merged_items.append(item)
        new_note = find_note(new_item, current_notes)
        if new_note:
            new_note["_topic_library_update"] = {"state": "new", "needs_recheck": False, "reason": "New in this snapshot."}
            note_by_alias[tuple(item_keys(new_item))] = new_note
        changes.append({"state": "new", "citation": citation(item), "metadata_changed_fields": [], "attachment_changes": {"added": [], "removed": [], "content_changed": [], "change_unverified": [], "path_changed_same_hash": []}})

    absence_state = snapshot_absence_state(current, comparable_scope)
    for old_pos, old_item in enumerate(old_items):
        if old_pos in matched_old:
            continue
        item = copy.deepcopy(old_item)
        already_absent = text(item.get("presence_status", "")).startswith("not_")
        state = text(item.get("update_state", "")) if already_absent else absence_state
        item.update({"presence_status": state, "update_state": state})
        item["first_seen_at"] = text(item.get("first_seen_at")) or text(previous.get("snapshot", {}).get("retrieved_at"))
        item["last_seen_at"] = text(item.get("last_seen_at")) or text(previous.get("snapshot", {}).get("retrieved_at"))
        merged_items.append(item)
        note = old_note_by_position[old_pos]
        note["_topic_library_update"] = {"state": state, "needs_recheck": False, "reason": "Record was not returned by the current snapshot; prior curation is retained."}
        note_by_alias[tuple(item_keys(old_item))] = note
        changes.append({"state": state, "citation": citation(item), "details": "Retained in merged library; no record was deleted."})

    # Preserve unkeyed notes and organize all matched notes under every Zotero alias.
    merged_note_items = {}
    for aliases, note in note_by_alias.items():
        for key in aliases:
            if key:
                merged_note_items[key] = copy.deepcopy(note)
    for item in merged_items:
        aliases = item_keys(item)
        if not aliases:
            continue
        note = next((merged_note_items[key] for key in aliases if key in merged_note_items), None)
        if note:
            for key in aliases:
                merged_note_items.setdefault(key, copy.deepcopy(note))

    merged_manifest = copy.deepcopy(current)
    merged_manifest["schema_version"] = "1.1"
    merged_manifest["items"] = merged_items
    merged_manifest["snapshot"] = {
        **copy.deepcopy(current.get("snapshot", {})),
        "previous_snapshot_id": previous.get("snapshot", {}).get("id", ""),
        "reconciled_at": current_date,
        "scope_comparable": comparable_scope,
        "retains_unseen_records": True,
    }
    old_history = previous.get("snapshot_history") or ([previous.get("snapshot", {})] if previous.get("snapshot") else [])
    new_history = current.get("snapshot_history") or ([current.get("snapshot", {})] if current.get("snapshot") else [])
    merged_manifest["snapshot_history"] = merge_rows(old_history, new_history)
    merged_manifest["query_log"] = merge_rows(previous.get("query_log", []), current.get("query_log", []))
    merged_notes = {
        "schema_version": "1.1",
        "collection_note": merge_values(previous_notes.get("collection_note", ""), current_notes.get("collection_note", "")),
        "items": merged_note_items,
    }
    counts = defaultdict(int)
    for change in changes:
        counts[change["state"]] += 1
    return merged_manifest, merged_notes, changes, ambiguous, dict(counts), comparable_scope


def write_report(path: Path, previous, current, changes, ambiguous, counts, comparable_scope):
    old_scope = previous.get("snapshot", {}).get("scope", previous.get("collection", {}).get("name", "unspecified"))
    new_scope = current.get("snapshot", {}).get("scope", current.get("collection", {}).get("name", "unspecified"))
    lines = [
        "# Topic Library Snapshot Update", "",
        f"- Previous snapshot: `{previous.get('snapshot', {}).get('id', 'not recorded')}`; scope: {old_scope}",
        f"- Current snapshot: `{current.get('snapshot', {}).get('id', 'not recorded')}`; scope: {new_scope}",
        f"- Scope comparable: **{'yes' if comparable_scope else 'no'}**",
        "- Unseen records are retained in the merged manifest; this report does not delete Zotero items or old library content.",
        "", "## Change counts", "",
        "| State | Count |", "|---|---:|",
    ]
    for state in ("new", "unchanged", "metadata_changed", "source_file_changed", "source_change_unverified", "not_returned_by_current_search", "not_in_current_collection_snapshot", "not_seen_in_current_snapshot", "not_comparable_scope_changed", "manual_resolution_required"):
        if counts.get(state, 0):
            lines.append(f"| `{state}` | {counts[state]} |")
    lines.extend(["", "## Record details", ""])
    for change in changes:
        lines.extend([f"### {change['citation']}", "", f"- State: `{change['state']}`"])
        if change.get("metadata_changed_fields"):
            lines.append(f"- Metadata fields changed: {', '.join(change['metadata_changed_fields'])}")
        attachments = change.get("attachment_changes", {})
        for label, key in (("Attachment content changed", "content_changed"), ("Attachments added", "added"), ("Attachments removed from complete inventory", "removed"), ("Attachment changes unverified", "change_unverified"), ("Prior attachments omitted from incomplete inventory", "not_in_complete_inventory"), ("Path changed with identical hash", "path_changed_same_hash")):
            if attachments.get(key):
                lines.append(f"- {label}: {', '.join(attachments[key])}")
        if change.get("details"):
            lines.append(f"- Note: {change['details']}")
        lines.append("")
    if ambiguous:
        lines.extend(["## Manual identity review", ""])
        for match in ambiguous:
            lines.extend([f"- Current: {match['current']}", f"  Possible previous: {'; '.join(match['possible_previous'])}", f"  Identifiers: {', '.join(match['identifiers'])}"])
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, help="Previous source_manifest.json")
    parser.add_argument("--previous-curation", required=True, help="Previous curation_notes.json")
    parser.add_argument("--current", required=True, help="New frozen source manifest")
    parser.add_argument("--current-curation", help="Optional deliberate curation edits for the current snapshot")
    parser.add_argument("--output-dir", required=True, help="New staging directory for merged update files")
    parser.add_argument("--force", action="store_true", help="Overwrite the three managed files in a non-empty staging directory")
    args = parser.parse_args()
    try:
        previous_path = Path(args.previous).expanduser().resolve()
        previous_curation_path = Path(args.previous_curation).expanduser().resolve()
        current_path = Path(args.current).expanduser().resolve()
        current_curation_path = Path(args.current_curation).expanduser().resolve() if args.current_curation else None
        for path in (previous_path, previous_curation_path, current_path):
            if not path.is_file():
                raise FileNotFoundError(f"Required input not found: {path}")
        if current_curation_path and not current_curation_path.is_file():
            raise FileNotFoundError(f"Current curation file not found: {current_curation_path}")
        out = Path(args.output_dir).expanduser().resolve()
        managed = ("snapshot_diff.md", "snapshot_diff.json", "source_manifest.merged.json", "curation_notes.merged.json")
        if out.exists() and any(out.iterdir()) and not args.force:
            raise FileExistsError(f"Output directory is not empty: {out}; use a new staging path or --force")
        out.mkdir(parents=True, exist_ok=True)
        previous = read_json(previous_path)
        current = read_json(current_path)
        previous_notes = read_json(previous_curation_path)
        current_notes = read_json(current_curation_path) if current_curation_path else {"items": {}}
        merged, notes, changes, ambiguous, counts, comparable_scope = reconcile(
            previous, current, previous_notes, current_notes, previous_path.parent, current_path.parent,
        )
        write_json(out / "source_manifest.merged.json", merged)
        write_json(out / "curation_notes.merged.json", notes)
        diff = {
            "schema_version": "1.1",
            "previous_snapshot": previous.get("snapshot", {}),
            "current_snapshot": current.get("snapshot", {}),
            "snapshot_history_count": len(merged["snapshot_history"]),
            "query_log_entry_count": len(merged["query_log"]),
            "scope_comparable": comparable_scope,
            "counts": counts,
            "changes": changes,
            "ambiguous_matches": ambiguous,
            "retained_unseen_records": True,
        }
        write_json(out / "snapshot_diff.json", diff)
        write_report(out / "snapshot_diff.md", previous, current, changes, ambiguous, counts, comparable_scope)
        print(f"Reconciled {len(previous.get('items', []))} prior and {len(current.get('items', []))} current records into {len(merged.get('items', []))}: {out}")
        print("Counts: " + ", ".join(f"{key}={value}" for key, value in sorted(counts.items())))
    except Exception as exc:
        print(f"ERROR {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
