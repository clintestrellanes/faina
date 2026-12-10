"""Append-only NDJSON audit log engine for FAINA."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from core.config import FainaPaths, get_device_config, get_paths, utc_now_iso
from core.models import generate_id


def append_audit(
    action: str,
    target_type: str,
    target_id: str,
    summary: str,
    *,
    actor: str = "user-cli",
    device: str | None = None,
    before: Any = None,
    after: Any = None,
    extra: dict[str, Any] | None = None,
    root: str | Path | None = None,
) -> dict[str, Any]:
    """Append a single immutable audit event line to data/audit_log.jsonl."""
    paths = get_paths(root)
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    dev = device or get_device_config(root).get("device_id", "unknown")

    entry: dict[str, Any] = {
        "event_id": generate_id("evt"),
        "timestamp": utc_now_iso(),
        "actor": actor,
        "device": dev,
        "action": action,
        "target_type": target_type,
        "target_id": str(target_id),
        "summary": summary,
        "before": before,
        "after": after,
    }
    if extra:
        entry["extra"] = extra

    line = json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n"
    with paths.audit_path.open("a", encoding="utf-8") as fh:
        fh.write(line)
    return entry


def parse_audit_text(text: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        obj = json.loads(line)
        if isinstance(obj, dict) and obj.get("event_id"):
            entries.append(obj)
    return entries


def read_audit_entries(
    root: str | Path | None = None,
    *,
    limit: int | None = None,
    action: str | None = None,
    actor: str | None = None,
    target_id: str | None = None,
    search: str | None = None,
    newest_first: bool = True,
) -> list[dict[str, Any]]:
    paths = get_paths(root)
    if not paths.audit_path.exists():
        return []

    raw_text = paths.audit_path.read_text(encoding="utf-8")
    entries = parse_audit_text(raw_text)

    if action:
        action_u = action.strip().upper()
        entries = [e for e in entries if str(e.get("action", "")).upper() == action_u]
    if actor:
        actor_l = actor.strip().lower()
        entries = [e for e in entries if str(e.get("actor", "")).lower() == actor_l]
    if target_id:
        tid = target_id.strip().lower()
        entries = [e for e in entries if tid in str(e.get("target_id", "")).lower()]
    if search:
        q = search.strip().lower()
        entries = [
            e
            for e in entries
            if q in str(e.get("summary", "")).lower()
            or q in str(e.get("action", "")).lower()
            or q in str(e.get("target_id", "")).lower()
            or q in str(e.get("device", "")).lower()
        ]

    entries.sort(key=lambda e: (str(e.get("timestamp", "")), str(e.get("event_id", ""))), reverse=newest_first)
    if limit is not None and limit > 0:
        entries = entries[:limit]
    return entries


def merge_audit_entries(
    local_entries: list[dict[str, Any]],
    remote_entries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """CRDT set-union merge keyed by event_id, ordered chronologically."""
    merged: dict[str, dict[str, Any]] = {}
    for entry in remote_entries:
        eid = entry.get("event_id")
        if eid:
            merged[str(eid)] = entry
    for entry in local_entries:
        eid = entry.get("event_id")
        if eid:
            merged[str(eid)] = entry
    result = list(merged.values())
    result.sort(key=lambda e: (str(e.get("timestamp", "")), str(e.get("event_id", ""))))
    return result


def write_audit_entries(entries: list[dict[str, Any]], root: str | Path | None = None) -> None:
    paths: FainaPaths = get_paths(root)
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    ordered = sorted(entries, key=lambda e: (str(e.get("timestamp", "")), str(e.get("event_id", ""))))
    tmp = paths.audit_path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for entry in ordered:
            fh.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
    os.replace(tmp, paths.audit_path)


def validate_audit_file(path: Path) -> list[str]:
    if not path.exists():
        return []
    errors: list[str] = []
    for idx, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if not isinstance(obj, dict) or not obj.get("event_id") or not obj.get("action"):
                errors.append(f"Line {idx}: missing 'event_id' or 'action'.")
        except json.JSONDecodeError as exc:
            errors.append(f"Line {idx}: invalid JSON ({exc}).")
    return errors
