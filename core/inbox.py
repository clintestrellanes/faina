"""Sync-safe Quick Expense List (AI Digest Queue) CRUD for FAINA."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from core.audit import append_audit
from core.config import FainaPaths, get_device_config, get_paths, utc_now_iso
from core.models import default_queue, generate_id


class InboxStore:
    """Manages data/inbox/queue.json (+ optional raw data/inbox/*.txt drop-in files)."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = root
        self.paths: FainaPaths = get_paths(root)

    def ensure_initialized(self) -> dict[str, Any]:
        self.paths.inbox_dir.mkdir(parents=True, exist_ok=True)
        if not self.paths.queue_path.exists():
            data = default_queue()
            self._save_raw(data)
            return data
        return self.load()

    def load(self) -> dict[str, Any]:
        if not self.paths.queue_path.exists():
            return self.ensure_initialized()
        data = json.loads(self.paths.queue_path.read_text(encoding="utf-8"))
        data.setdefault("schema_version", 1)
        data.setdefault("ai_message", {"text": "", "updated_at": "", "device": ""})
        data.setdefault("items", {})
        return data

    def _save_raw(self, data: dict[str, Any]) -> None:
        self.paths.inbox_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.paths.queue_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, self.paths.queue_path)

    def _device(self, device: str | None) -> str:
        return device or get_device_config(self.root).get("device_id", "unknown")

    def resolve_item_id(self, id_or_prefix: str, *, include_deleted: bool = False) -> str:
        data = self.load()
        needle = id_or_prefix.strip()
        if needle in data["items"]:
            return needle
        matches = [
            iid
            for iid, rec in data["items"].items()
            if (include_deleted or (not rec.get("deleted", False) and not rec.get("digested", False)))
            and (iid.startswith(needle) or iid.removeprefix("inq_").startswith(needle))
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(f"Ambiguous list item ID '{id_or_prefix}'. Matches: {', '.join(matches[:5])}")
        raise KeyError(f"Pending list item '{id_or_prefix}' not found.")

    def get_ai_message(self) -> dict[str, Any]:
        data = self.load()
        msg = data.get("ai_message") or {}
        return {
            "text": str(msg.get("text", "")).strip(),
            "updated_at": str(msg.get("updated_at", "")),
            "device": str(msg.get("device", "")),
        }

    def set_ai_message(
        self,
        message: str,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        data = self.load()
        before = copy.deepcopy(data.get("ai_message") or {"text": "", "updated_at": "", "device": ""})
        cleaned = str(message or "").strip()
        dev = self._device(device)
        now = utc_now_iso()
        after = {"text": cleaned, "updated_at": now, "device": dev}
        data["ai_message"] = after
        self._save_raw(data)
        append_audit(
            "INBOX_MESSAGE",
            "inbox",
            "ai_message",
            f"Updated AI list message: '{cleaned[:70]}'" if cleaned else "Cleared AI list message",
            actor=actor,
            device=dev,
            before=before,
            after=after,
            root=self.root,
        )
        return after

    def add_items(
        self,
        raw_text: str,
        *,
        context: str = "",
        split_lines: bool = True,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> list[dict[str, Any]]:
        """Add one item or a multi-line expense list to data/inbox/queue.json."""
        text = str(raw_text).strip()
        if not text:
            raise ValueError("Expense list text cannot be empty.")

        if split_lines:
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        else:
            lines = [text]

        ctx = str(context or "").strip()
        data = self.load()
        dev = self._device(device)
        created: list[dict[str, Any]] = []

        for line in lines:
            now = utc_now_iso()
            iid = generate_id("inq")
            rec = {
                "id": iid,
                "text": line,
                "context": ctx,
                "device": dev,
                "created_at": now,
                "updated_at": now,
                "deleted": False,
                "deleted_at": None,
                "digested": False,
                "digested_at": None,
                "digested_expense_ids": [],
            }
            data["items"][iid] = rec
            created.append(rec)

        self._save_raw(data)
        append_audit(
            "INBOX_ADD",
            "inbox",
            created[0]["id"] if len(created) == 1 else f"batch:{len(created)}",
            f"Saved {len(created)} item(s) to Quick Expense List" + (f" (AI context: {ctx[:50]})" if ctx else ""),
            actor=actor,
            device=dev,
            after=[{"id": c["id"], "text": c["text"], "context": c["context"]} for c in created],
            root=self.root,
        )
        return created

    def list_txt_dropin_items(self) -> list[dict[str, Any]]:
        """Discover any raw .txt files dropped directly in data/inbox/."""
        if not self.paths.inbox_dir.exists():
            return []
        found: list[dict[str, Any]] = []
        for path in sorted(self.paths.inbox_dir.glob("*.txt")):
            if path.name.startswith("."):
                continue
            for idx, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                line = raw_line.strip()
                if not line:
                    continue
                found.append(
                    {
                        "id": f"txt:{path.name}:{idx}",
                        "text": line,
                        "device": "txt-file",
                        "storage": "txt_file",
                        "file_name": path.name,
                        "line_number": idx,
                        "created_at": "",
                        "updated_at": "",
                        "deleted": False,
                        "digested": False,
                    }
                )
        return found

    def list_active_items(self, include_txt_files: bool = True) -> list[dict[str, Any]]:
        data = self.load()
        active = [
            {**rec, "storage": "queue"}
            for rec in data["items"].values()
            if not rec.get("deleted", False) and not rec.get("digested", False)
        ]
        active.sort(key=lambda r: (str(r.get("created_at", "")), str(r.get("id", ""))))
        if include_txt_files:
            active.extend(self.list_txt_dropin_items())
        return active

    def update_item(
        self,
        id_or_prefix: str,
        new_text: str,
        *,
        context: str | None = None,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        cleaned = str(new_text).strip()
        if not cleaned:
            raise ValueError("Item text cannot be empty.")
        iid = self.resolve_item_id(id_or_prefix, include_deleted=False)
        data = self.load()
        rec = data["items"][iid]
        before = copy.deepcopy(rec)
        rec["text"] = cleaned
        if context is not None:
            rec["context"] = str(context).strip()
        rec["updated_at"] = utc_now_iso()
        self._save_raw(data)
        append_audit(
            "INBOX_EDIT",
            "inbox",
            iid,
            f"Edited pending list item {iid}",
            actor=actor,
            device=self._device(device),
            before=before,
            after=rec,
            root=self.root,
        )
        return rec

    def delete_item(
        self,
        id_or_prefix: str,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        iid = self.resolve_item_id(id_or_prefix, include_deleted=False)
        data = self.load()
        rec = data["items"][iid]
        before = copy.deepcopy(rec)
        now = utc_now_iso()
        rec["deleted"] = True
        rec["deleted_at"] = now
        rec["updated_at"] = now
        self._save_raw(data)
        append_audit(
            "INBOX_DELETE",
            "inbox",
            iid,
            f"Removed pending list item '{rec['text'][:60]}'",
            actor=actor,
            device=self._device(device),
            before=before,
            after=rec,
            root=self.root,
        )
        return rec

    def clear_all(
        self,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        data = self.load()
        now = utc_now_iso()
        dev = self._device(device)
        removed_items: list[dict[str, Any]] = []
        for rec in data["items"].values():
            if not rec.get("deleted", False) and not rec.get("digested", False):
                rec["deleted"] = True
                rec["deleted_at"] = now
                rec["updated_at"] = now
                removed_items.append({"id": rec["id"], "text": rec["text"]})
        had_msg = bool((data.get("ai_message") or {}).get("text", "").strip())
        old_msg = (data.get("ai_message") or {}).get("text", "")
        if had_msg:
            data["ai_message"] = {"text": "", "updated_at": now, "device": dev}
        self._save_raw(data)

        removed_txt_files: list[str] = []
        if self.paths.inbox_dir.exists():
            for path in sorted(self.paths.inbox_dir.glob("*.txt")):
                if not path.name.startswith("."):
                    removed_txt_files.append(path.name)
                    path.unlink(missing_ok=True)

        if removed_items or removed_txt_files or had_msg:
            append_audit(
                "INBOX_CLEAR",
                "inbox",
                "all",
                f"Cleared {len(removed_items)} list item(s) and {len(removed_txt_files)} .txt file(s)",
                actor=actor,
                device=dev,
                before={"items": removed_items, "txt_files": removed_txt_files, "ai_message": old_msg},
                after={"pending_count": 0},
                root=self.root,
            )
        return {"cleared_items": len(removed_items), "cleared_txt_files": len(removed_txt_files), "cleared_ai_message": had_msg}

    def mark_digested(
        self,
        *,
        item_ids: list[str] | None = None,
        expense_ids: list[str] | None = None,
        all_active: bool = False,
        clear_txt_files: bool = True,
        actor: str = "agy-agent",
        device: str | None = None,
    ) -> dict[str, Any]:
        """Remove digested items from the active list (sync-safe tombstones) and log INBOX_DIGEST."""
        data = self.load()
        now = utc_now_iso()
        dev = self._device(device)
        exp_ids = list(expense_ids or [])

        target_ids: list[str] = []
        if all_active:
            target_ids = [
                iid
                for iid, rec in data["items"].items()
                if not rec.get("deleted", False) and not rec.get("digested", False)
            ]
        elif item_ids:
            for raw_id in item_ids:
                if raw_id.startswith("txt:"):
                    continue
                target_ids.append(self.resolve_item_id(raw_id, include_deleted=False))

        digested_records: list[dict[str, Any]] = []
        for iid in target_ids:
            rec = data["items"][iid]
            rec["digested"] = True
            rec["digested_at"] = now
            rec["digested_expense_ids"] = exp_ids
            rec["deleted"] = True
            rec["deleted_at"] = now
            rec["updated_at"] = now
            digested_records.append({"id": iid, "text": rec["text"], "context": rec.get("context", "")})

        # Clear pinned AI list message once no active items remain
        remaining_active = [
            r for r in data["items"].values() if not r.get("deleted", False) and not r.get("digested", False)
        ]
        prev_ai_msg = str((data.get("ai_message") or {}).get("text", "")).strip()
        cleared_ai_msg = False
        if prev_ai_msg and (all_active or not remaining_active):
            data["ai_message"] = {"text": "", "updated_at": now, "device": dev}
            cleared_ai_msg = True

        self._save_raw(data)

        digested_txt_lines: list[dict[str, Any]] = []
        removed_txt_files: list[str] = []
        if clear_txt_files and self.paths.inbox_dir.exists():
            for path in sorted(self.paths.inbox_dir.glob("*.txt")):
                if path.name.startswith("."):
                    continue
                for idx, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                    ln = raw_line.strip()
                    if ln:
                        digested_txt_lines.append({"file": path.name, "line": idx, "text": ln})
                removed_txt_files.append(path.name)
                path.unlink(missing_ok=True)

        total_digested = len(digested_records) + len(digested_txt_lines)
        if total_digested > 0 or cleared_ai_msg:
            append_audit(
                "INBOX_DIGEST",
                "inbox",
                f"digest:{total_digested}",
                f"Digested & removed {total_digested} list item(s) -> {len(exp_ids)} expense(s)",
                actor=actor,
                device=dev,
                before={"ai_message": prev_ai_msg, "queue_items": digested_records, "txt_lines": digested_txt_lines},
                after={"expense_ids": exp_ids, "removed_txt_files": removed_txt_files, "cleared_ai_message": cleared_ai_msg},
                root=self.root,
            )

        return {
            "digested_queue_count": len(digested_records),
            "digested_txt_count": len(digested_txt_lines),
            "removed_txt_files": removed_txt_files,
            "cleared_ai_message": cleared_ai_msg,
            "expense_ids": exp_ids,
        }
