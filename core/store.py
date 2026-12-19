"""Atomic ledger store providing full CRUD for Years, Months, Expenses, Metadata, and CSV I/O."""

from __future__ import annotations

import copy
import csv
import io
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

from core.audit import append_audit
from core.config import FainaPaths, get_device_config, get_paths, utc_now_iso
from core.models import (
    CSV_HEADERS,
    DAYS_OF_WEEK,
    compute_day_of_week,
    default_ledger,
    generate_id,
    month_label,
    normalize_month_key,
    parse_amount,
    parse_date_flexible,
    parse_month_key,
    parse_optional_budget,
)


class LedgerStore:
    """Manages data/ledger.json with atomic writes, tombstones, and audit trails."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = root
        self.paths: FainaPaths = get_paths(root)

    def ensure_initialized(self) -> dict[str, Any]:
        self.paths.data_dir.mkdir(parents=True, exist_ok=True)
        if not self.paths.ledger_path.exists():
            data = default_ledger()
            self._save_raw(data)
            return data
        return self.load()

    def load(self) -> dict[str, Any]:
        if not self.paths.ledger_path.exists():
            return self.ensure_initialized()
        data = json.loads(self.paths.ledger_path.read_text(encoding="utf-8"))
        data.setdefault("years", {})
        data.setdefault("months", {})
        data.setdefault("expenses", {})
        data.setdefault("currency", "PHP")
        data.setdefault("currency_symbol", "₱")
        meta = data.setdefault("metadata", {})
        meta.setdefault("updated_at", utc_now_iso())
        meta.setdefault("categories", [])
        meta.setdefault("types_modes", [])
        meta.setdefault("payment_methods", [])
        return data

    def _save_raw(self, data: dict[str, Any]) -> None:
        self.paths.data_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.paths.ledger_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, self.paths.ledger_path)

    def _device(self, device: str | None) -> str:
        return device or get_device_config(self.root).get("device_id", "unknown")

    # ------------------------------------------------------------------
    # Metadata Options CRUD (Categories, Types/Modes, Payment Methods)
    # ------------------------------------------------------------------
    def _ensure_option(self, data: dict[str, Any], field: str, value: str, now: str) -> bool:
        val = value.strip()
        if not val:
            return False
        opts: list[str] = data["metadata"].setdefault(field, [])
        if any(o.lower() == val.lower() for o in opts):
            return False
        opts.append(val)
        data["metadata"]["updated_at"] = now
        return True

    def add_metadata_option(
        self,
        field: str,
        value: str,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> list[str]:
        if field not in ("categories", "types_modes", "payment_methods"):
            raise ValueError(f"Unsupported metadata field '{field}'.")
        val = value.strip()
        if not val:
            raise ValueError("Value cannot be empty.")
        data = self.load()
        now = utc_now_iso()
        before = list(data["metadata"].get(field, []))
        added = self._ensure_option(data, field, val, now)
        if added:
            self._save_raw(data)
            append_audit(
                "METADATA_ADD",
                "metadata",
                field,
                f"Added '{val}' to {field}",
                actor=actor,
                device=self._device(device),
                before=before,
                after=list(data["metadata"][field]),
                root=self.root,
            )
        return list(data["metadata"][field])

    def remove_metadata_option(
        self,
        field: str,
        value: str,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> list[str]:
        if field not in ("categories", "types_modes", "payment_methods"):
            raise ValueError(f"Unsupported metadata field '{field}'.")
        data = self.load()
        before = list(data["metadata"].get(field, []))
        after = [o for o in before if o.lower() != value.strip().lower()]
        if len(after) != len(before):
            data["metadata"][field] = after
            data["metadata"]["updated_at"] = utc_now_iso()
            self._save_raw(data)
            append_audit(
                "METADATA_REMOVE",
                "metadata",
                field,
                f"Removed '{value.strip()}' from {field}",
                actor=actor,
                device=self._device(device),
                before=before,
                after=after,
                root=self.root,
            )
        return after

    # ------------------------------------------------------------------
    # Year Sets CRUD
    # ------------------------------------------------------------------
    def _ensure_year_in_data(
        self,
        data: dict[str, Any],
        year: int,
        now: str,
        *,
        annual_budget: float | None = None,
        notes: str = "",
        explicit: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        y = int(year)
        if y < 1900 or y > 2200:
            raise ValueError(f"Year out of range: {year}")
        key = str(y)
        existing = data["years"].get(key)
        if existing and not existing.get("deleted", False):
            return existing, False

        record = {
            "year": y,
            "label": key,
            "annual_budget": annual_budget if explicit else (existing.get("annual_budget") if existing else None),
            "notes": notes if explicit else (existing.get("notes", "") if existing else ""),
            "created_at": existing["created_at"] if existing and existing.get("created_at") else now,
            "updated_at": now,
            "deleted": False,
            "deleted_at": None,
        }
        data["years"][key] = record
        return record, True

    def create_year(
        self,
        year: int,
        *,
        annual_budget: Any = None,
        notes: str = "",
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        data = self.load()
        now = utc_now_iso()
        budget_val = parse_optional_budget(annual_budget)
        key = str(int(year))
        existing = data["years"].get(key)
        if existing and not existing.get("deleted", False):
            raise ValueError(f"Year set '{key}' already exists.")
        before = copy.deepcopy(existing) if existing else None
        record, _ = self._ensure_year_in_data(
            data, int(year), now, annual_budget=budget_val, notes=notes.strip(), explicit=True
        )
        self._save_raw(data)
        append_audit(
            "YEAR_CREATE",
            "year",
            key,
            f"Created year set {key}" + (f" (budget ₱{budget_val:,.2f})" if budget_val is not None else ""),
            actor=actor,
            device=self._device(device),
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def update_year(
        self,
        year: int | str,
        *,
        annual_budget: Any = "__UNSET__",
        notes: str | None = None,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        data = self.load()
        key = str(int(year))
        record = data["years"].get(key)
        if not record or record.get("deleted", False):
            raise KeyError(f"Year set '{key}' not found.")
        before = copy.deepcopy(record)
        if annual_budget != "__UNSET__":
            record["annual_budget"] = parse_optional_budget(annual_budget)
        if notes is not None:
            record["notes"] = notes.strip()
        record["updated_at"] = utc_now_iso()
        self._save_raw(data)
        append_audit(
            "YEAR_UPDATE",
            "year",
            key,
            f"Updated year set {key}",
            actor=actor,
            device=self._device(device),
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def delete_year(
        self,
        year: int | str,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        data = self.load()
        key = str(int(year))
        record = data["years"].get(key)
        if not record or record.get("deleted", False):
            raise KeyError(f"Year set '{key}' not found.")
        active_expenses = [
            e for e in data["expenses"].values() if not e.get("deleted", False) and int(e["year"]) == int(year)
        ]
        if active_expenses:
            raise ValueError(
                f"Cannot delete year '{key}' while {len(active_expenses)} active expense(s) exist in it."
            )
        before = copy.deepcopy(record)
        now = utc_now_iso()
        record["deleted"] = True
        record["deleted_at"] = now
        record["updated_at"] = now
        self._save_raw(data)
        append_audit(
            "YEAR_DELETE",
            "year",
            key,
            f"Deleted year set {key}",
            actor=actor,
            device=self._device(device),
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def restore_year(
        self,
        year: int | str,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        data = self.load()
        key = str(int(year))
        record = data["years"].get(key)
        if not record:
            raise KeyError(f"Year set '{key}' not found.")
        before = copy.deepcopy(record)
        record["deleted"] = False
        record["deleted_at"] = None
        record["updated_at"] = utc_now_iso()
        self._save_raw(data)
        append_audit(
            "YEAR_RESTORE",
            "year",
            key,
            f"Restored year set {key}",
            actor=actor,
            device=self._device(device),
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def list_years(self, include_deleted: bool = False) -> list[dict[str, Any]]:
        data = self.load()
        items = [y for y in data["years"].values() if include_deleted or not y.get("deleted", False)]
        items.sort(key=lambda y: int(y["year"]), reverse=True)
        return items

    # ------------------------------------------------------------------
    # Month Sets CRUD
    # ------------------------------------------------------------------
    def _ensure_month_in_data(
        self,
        data: dict[str, Any],
        year: int,
        month: int,
        now: str,
        *,
        budget_limit: float | None = None,
        notes: str = "",
        explicit: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        key = normalize_month_key(year, month)
        self._ensure_year_in_data(data, year, now)
        existing = data["months"].get(key)
        if existing and not existing.get("deleted", False):
            return existing, False

        record = {
            "key": key,
            "year": int(year),
            "month": int(month),
            "label": month_label(year, month),
            "budget_limit": budget_limit if explicit else (existing.get("budget_limit") if existing else None),
            "notes": notes if explicit else (existing.get("notes", "") if existing else ""),
            "created_at": existing["created_at"] if existing and existing.get("created_at") else now,
            "updated_at": now,
            "deleted": False,
            "deleted_at": None,
        }
        data["months"][key] = record
        return record, True

    def create_month(
        self,
        year: int,
        month: int,
        *,
        budget_limit: Any = None,
        notes: str = "",
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        data = self.load()
        now = utc_now_iso()
        key = normalize_month_key(year, month)
        existing = data["months"].get(key)
        if existing and not existing.get("deleted", False):
            raise ValueError(f"Month set '{key}' already exists.")
        budget_val = parse_optional_budget(budget_limit)
        before = copy.deepcopy(existing) if existing else None
        record, _ = self._ensure_month_in_data(
            data, int(year), int(month), now, budget_limit=budget_val, notes=notes.strip(), explicit=True
        )
        self._save_raw(data)
        append_audit(
            "MONTH_CREATE",
            "month",
            key,
            f"Created month set {record['label']} ({key})"
            + (f" with budget ₱{budget_val:,.2f}" if budget_val is not None else ""),
            actor=actor,
            device=self._device(device),
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def update_month(
        self,
        month_key: str,
        *,
        budget_limit: Any = "__UNSET__",
        notes: str | None = None,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        _, _, key = parse_month_key(month_key)
        data = self.load()
        record = data["months"].get(key)
        if not record or record.get("deleted", False):
            raise KeyError(f"Month set '{key}' not found.")
        before = copy.deepcopy(record)
        if budget_limit != "__UNSET__":
            record["budget_limit"] = parse_optional_budget(budget_limit)
        if notes is not None:
            record["notes"] = notes.strip()
        record["updated_at"] = utc_now_iso()
        self._save_raw(data)
        append_audit(
            "MONTH_UPDATE",
            "month",
            key,
            f"Updated month set {record['label']} ({key})",
            actor=actor,
            device=self._device(device),
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def delete_month(
        self,
        month_key: str,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        _, _, key = parse_month_key(month_key)
        data = self.load()
        record = data["months"].get(key)
        if not record or record.get("deleted", False):
            raise KeyError(f"Month set '{key}' not found.")
        active_expenses = [
            e for e in data["expenses"].values() if not e.get("deleted", False) and e["month_key"] == key
        ]
        if active_expenses:
            raise ValueError(
                f"Cannot delete month '{key}' while {len(active_expenses)} active expense(s) exist in it."
            )
        before = copy.deepcopy(record)
        now = utc_now_iso()
        record["deleted"] = True
        record["deleted_at"] = now
        record["updated_at"] = now
        self._save_raw(data)
        append_audit(
            "MONTH_DELETE",
            "month",
            key,
            f"Deleted month set {record['label']} ({key})",
            actor=actor,
            device=self._device(device),
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def restore_month(
        self,
        month_key: str,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        y, _, key = parse_month_key(month_key)
        data = self.load()
        record = data["months"].get(key)
        if not record:
            raise KeyError(f"Month set '{key}' not found.")
        before = copy.deepcopy(record)
        now = utc_now_iso()
        self._ensure_year_in_data(data, y, now)
        record["deleted"] = False
        record["deleted_at"] = None
        record["updated_at"] = now
        self._save_raw(data)
        append_audit(
            "MONTH_RESTORE",
            "month",
            key,
            f"Restored month set {record['label']} ({key})",
            actor=actor,
            device=self._device(device),
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def list_months(self, year: int | None = None, include_deleted: bool = False) -> list[dict[str, Any]]:
        data = self.load()
        items = [m for m in data["months"].values() if include_deleted or not m.get("deleted", False)]
        if year is not None:
            items = [m for m in items if int(m["year"]) == int(year)]
        items.sort(key=lambda m: (int(m["year"]), int(m["month"])), reverse=True)
        return items

    # ------------------------------------------------------------------
    # Expenses CRUD
    # ------------------------------------------------------------------
    def resolve_expense_id(self, id_or_prefix: str, *, include_deleted: bool = True) -> str:
        data = self.load()
        needle = id_or_prefix.strip()
        if needle in data["expenses"]:
            return needle
        matches = [
            eid
            for eid, rec in data["expenses"].items()
            if (include_deleted or not rec.get("deleted", False))
            and (eid.startswith(needle) or eid.removeprefix("exp_").startswith(needle))
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(f"Ambiguous expense ID '{id_or_prefix}'. Matches: {', '.join(matches[:5])}")
        raise KeyError(f"Expense '{id_or_prefix}' not found.")

    def create_expense(
        self,
        *,
        date: str,
        item: str,
        category: str,
        type_mode: str,
        payment_method: str,
        amount: Any,
        notes: str = "",
        source: str = "manual-cli",
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        date_iso = parse_date_flexible(date)
        item_clean = item.strip()
        if not item_clean:
            raise ValueError("Item / Description cannot be empty.")
        cat_clean = category.strip() or "Miscellaneous"
        type_clean = type_mode.strip() or "Need"
        pay_clean = payment_method.strip() or "Cash"
        amount_val = parse_amount(amount)

        y = int(date_iso[0:4])
        m = int(date_iso[5:7])
        mkey = normalize_month_key(y, m)
        dow = compute_day_of_week(date_iso)
        now = utc_now_iso()
        dev = self._device(device)

        data = self.load()
        self._ensure_month_in_data(data, y, m, now)
        self._ensure_option(data, "categories", cat_clean, now)
        self._ensure_option(data, "types_modes", type_clean, now)
        self._ensure_option(data, "payment_methods", pay_clean, now)

        exp_id = generate_id("exp")
        record = {
            "id": exp_id,
            "date": date_iso,
            "year": y,
            "month": m,
            "month_key": mkey,
            "day_of_week": dow,
            "item": item_clean,
            "category": cat_clean,
            "type_mode": type_clean,
            "payment_method": pay_clean,
            "amount": amount_val,
            "notes": notes.strip(),
            "source": source,
            "device": dev,
            "created_at": now,
            "updated_at": now,
            "deleted": False,
            "deleted_at": None,
        }
        data["expenses"][exp_id] = record
        self._save_raw(data)

        sym = data.get("currency_symbol", "₱")
        append_audit(
            "EXPENSE_CREATE",
            "expense",
            exp_id,
            f"Added {sym}{amount_val:,.2f} — {item_clean} ({cat_clean} / {type_clean} / {pay_clean} on {date_iso})",
            actor=actor,
            device=dev,
            before=None,
            after=record,
            root=self.root,
        )
        return record

    def get_expense(self, id_or_prefix: str, *, include_deleted: bool = True) -> dict[str, Any]:
        exp_id = self.resolve_expense_id(id_or_prefix, include_deleted=include_deleted)
        return self.load()["expenses"][exp_id]

    def update_expense(
        self,
        id_or_prefix: str,
        patch: dict[str, Any],
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        exp_id = self.resolve_expense_id(id_or_prefix, include_deleted=False)
        data = self.load()
        record = data["expenses"][exp_id]
        before = copy.deepcopy(record)
        now = utc_now_iso()
        dev = self._device(device)

        if "date" in patch and patch["date"] is not None:
            date_iso = parse_date_flexible(patch["date"])
            y, m = int(date_iso[0:4]), int(date_iso[5:7])
            record["date"] = date_iso
            record["year"] = y
            record["month"] = m
            record["month_key"] = normalize_month_key(y, m)
            record["day_of_week"] = compute_day_of_week(date_iso)
            self._ensure_month_in_data(data, y, m, now)
        if "item" in patch and patch["item"] is not None:
            val = str(patch["item"]).strip()
            if not val:
                raise ValueError("Item / Description cannot be empty.")
            record["item"] = val
        if "category" in patch and patch["category"] is not None:
            val = str(patch["category"]).strip()
            if val:
                record["category"] = val
                self._ensure_option(data, "categories", val, now)
        if "type_mode" in patch and patch["type_mode"] is not None:
            val = str(patch["type_mode"]).strip()
            if val:
                record["type_mode"] = val
                self._ensure_option(data, "types_modes", val, now)
        if "payment_method" in patch and patch["payment_method"] is not None:
            val = str(patch["payment_method"]).strip()
            if val:
                record["payment_method"] = val
                self._ensure_option(data, "payment_methods", val, now)
        if "amount" in patch and patch["amount"] is not None:
            record["amount"] = parse_amount(patch["amount"])
        if "notes" in patch and patch["notes"] is not None:
            record["notes"] = str(patch["notes"]).strip()

        record["updated_at"] = now
        self._save_raw(data)

        sym = data.get("currency_symbol", "₱")
        append_audit(
            "EXPENSE_UPDATE",
            "expense",
            exp_id,
            f"Updated {exp_id}: {sym}{record['amount']:,.2f} — {record['item']} ({record['date']})",
            actor=actor,
            device=dev,
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def delete_expense(
        self,
        id_or_prefix: str,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        exp_id = self.resolve_expense_id(id_or_prefix, include_deleted=False)
        data = self.load()
        record = data["expenses"][exp_id]
        before = copy.deepcopy(record)
        now = utc_now_iso()
        dev = self._device(device)
        record["deleted"] = True
        record["deleted_at"] = now
        record["updated_at"] = now
        self._save_raw(data)

        sym = data.get("currency_symbol", "₱")
        append_audit(
            "EXPENSE_DELETE",
            "expense",
            exp_id,
            f"Deleted {sym}{record['amount']:,.2f} — {record['item']} ({record['date']})",
            actor=actor,
            device=dev,
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def restore_expense(
        self,
        id_or_prefix: str,
        *,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        exp_id = self.resolve_expense_id(id_or_prefix, include_deleted=True)
        data = self.load()
        record = data["expenses"][exp_id]
        before = copy.deepcopy(record)
        now = utc_now_iso()
        dev = self._device(device)
        self._ensure_month_in_data(data, int(record["year"]), int(record["month"]), now)
        record["deleted"] = False
        record["deleted_at"] = None
        record["updated_at"] = now
        self._save_raw(data)

        sym = data.get("currency_symbol", "₱")
        append_audit(
            "EXPENSE_RESTORE",
            "expense",
            exp_id,
            f"Restored {sym}{record['amount']:,.2f} — {record['item']} ({record['date']})",
            actor=actor,
            device=dev,
            before=before,
            after=record,
            root=self.root,
        )
        return record

    def list_expenses(
        self,
        *,
        year: int | None = None,
        month_key: str | None = None,
        date: str | None = None,
        category: str | None = None,
        type_mode: str | None = None,
        payment_method: str | None = None,
        day_of_week: str | None = None,
        search: str | None = None,
        include_deleted: bool = False,
    ) -> list[dict[str, Any]]:
        data = self.load()
        items = [e for e in data["expenses"].values() if include_deleted or not e.get("deleted", False)]

        if year is not None:
            items = [e for e in items if int(e["year"]) == int(year)]
        if month_key:
            _, _, mk = parse_month_key(month_key)
            items = [e for e in items if e["month_key"] == mk]
        if date:
            date_iso = parse_date_flexible(date)
            items = [e for e in items if e["date"] == date_iso]
        if category:
            cl = category.strip().lower()
            items = [e for e in items if cl in str(e.get("category", "")).lower()]
        if type_mode:
            tl = type_mode.strip().lower()
            items = [e for e in items if tl in str(e.get("type_mode", "")).lower()]
        if payment_method:
            pl = payment_method.strip().lower()
            items = [e for e in items if pl in str(e.get("payment_method", "")).lower()]
        if day_of_week:
            dl = day_of_week.strip().lower()
            items = [e for e in items if str(e.get("day_of_week", "")).lower().startswith(dl)]
        if search:
            q = search.strip().lower()
            items = [
                e
                for e in items
                if q in str(e.get("item", "")).lower()
                or q in str(e.get("category", "")).lower()
                or q in str(e.get("type_mode", "")).lower()
                or q in str(e.get("payment_method", "")).lower()
                or q in str(e.get("notes", "")).lower()
                or q in str(e.get("date", "")).lower()
                or q in str(e.get("id", "")).lower()
            ]

        items.sort(key=lambda e: (str(e["date"]), str(e["created_at"])), reverse=True)
        return items

    # ------------------------------------------------------------------
    # Analytics & Aggregation Engine
    # ------------------------------------------------------------------
    def summarize(
        self,
        *,
        year: int | None = None,
        month_key: str | None = None,
        date: str | None = None,
        category: str | None = None,
        type_mode: str | None = None,
        payment_method: str | None = None,
        day_of_week: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        data = self.load()
        expenses = self.list_expenses(
            year=year,
            month_key=month_key,
            date=date,
            category=category,
            type_mode=type_mode,
            payment_method=payment_method,
            day_of_week=day_of_week,
            search=search,
        )

        total_amount = round(sum(float(e["amount"]) for e in expenses), 2)
        income_total = round(
            sum(float(e["amount"]) for e in expenses if str(e.get("type_mode", "")).lower() == "income"),
            2,
        )
        expense_only_total = round(total_amount - income_total, 2)
        count = len(expenses)
        unique_dates = {e["date"] for e in expenses}
        active_days = len(unique_dates)
        avg_per_txn = round(total_amount / count, 2) if count else 0.0
        avg_per_day = round(total_amount / active_days, 2) if active_days else 0.0

        def group_sum(field: str) -> list[dict[str, Any]]:
            totals: dict[str, float] = defaultdict(float)
            counts: dict[str, int] = defaultdict(int)
            for e in expenses:
                key = str(e.get(field) or "Unspecified")
                totals[key] += float(e["amount"])
                counts[key] += 1
            rows = []
            for key, amt in totals.items():
                amt_r = round(amt, 2)
                pct = round((amt_r / total_amount) * 100, 1) if total_amount > 0 else 0.0
                rows.append({"label": key, "total": amt_r, "count": counts[key], "percent": pct})
            rows.sort(key=lambda r: r["total"], reverse=True)
            return rows

        by_category = group_sum("category")
        by_type_mode = group_sum("type_mode")
        by_payment = group_sum("payment_method")

        # Day of week always ordered Monday -> Sunday
        dow_totals: dict[str, float] = {d: 0.0 for d in DAYS_OF_WEEK}
        dow_counts: dict[str, int] = {d: 0 for d in DAYS_OF_WEEK}
        for e in expenses:
            d = e.get("day_of_week") or compute_day_of_week(e["date"])
            if d in dow_totals:
                dow_totals[d] += float(e["amount"])
                dow_counts[d] += 1
        by_day_of_week = [
            {
                "label": d,
                "short": d[:3],
                "total": round(dow_totals[d], 2),
                "count": dow_counts[d],
                "percent": round((dow_totals[d] / total_amount) * 100, 1) if total_amount > 0 else 0.0,
            }
            for d in DAYS_OF_WEEK
        ]

        # By Date (for daily trend chart)
        date_totals: dict[str, float] = defaultdict(float)
        date_counts: dict[str, int] = defaultdict(int)
        for e in expenses:
            date_totals[e["date"]] += float(e["amount"])
            date_counts[e["date"]] += 1
        by_date = [
            {"date": d, "total": round(date_totals[d], 2), "count": date_counts[d]}
            for d in sorted(date_totals.keys())
        ]

        # Year summaries (include explicitly created empty Year sets)
        year_totals: dict[int, float] = defaultdict(float)
        year_counts: dict[int, int] = defaultdict(int)
        for e in expenses:
            year_totals[int(e["year"])] += float(e["amount"])
            year_counts[int(e["year"])] += 1
        active_years = {
            int(y["year"]): y for y in data["years"].values() if not y.get("deleted", False)
        }
        all_year_nums = sorted(set(active_years.keys()) | set(year_totals.keys()), reverse=True)
        if year is not None:
            all_year_nums = [y for y in all_year_nums if y == int(year)]
        by_year = []
        for ynum in all_year_nums:
            yrec = active_years.get(ynum, {})
            ytot = round(year_totals.get(ynum, 0.0), 2)
            ybud = yrec.get("annual_budget")
            by_year.append(
                {
                    "year": ynum,
                    "label": str(ynum),
                    "total": ytot,
                    "count": year_counts.get(ynum, 0),
                    "annual_budget": ybud,
                    "budget_remaining": round(ybud - ytot, 2) if ybud is not None else None,
                    "budget_percent": round((ytot / ybud) * 100, 1) if ybud and ybud > 0 else None,
                    "notes": yrec.get("notes", ""),
                }
            )

        # Month summaries (include explicitly created empty Month sets)
        month_totals: dict[str, float] = defaultdict(float)
        month_counts: dict[str, int] = defaultdict(int)
        for e in expenses:
            month_totals[e["month_key"]] += float(e["amount"])
            month_counts[e["month_key"]] += 1
        active_months = {
            m["key"]: m for m in data["months"].values() if not m.get("deleted", False)
        }
        all_mkeys = sorted(set(active_months.keys()) | set(month_totals.keys()))
        if year is not None:
            all_mkeys = [k for k in all_mkeys if int(k[0:4]) == int(year)]
        if month_key:
            _, _, mk_target = parse_month_key(month_key)
            all_mkeys = [k for k in all_mkeys if k == mk_target]
        by_month = []
        for mk in all_mkeys:
            mrec = active_months.get(mk, {})
            my, mm = int(mk[0:4]), int(mk[5:7])
            mtot = round(month_totals.get(mk, 0.0), 2)
            mbud = mrec.get("budget_limit")
            by_month.append(
                {
                    "key": mk,
                    "year": my,
                    "month": mm,
                    "label": mrec.get("label") or month_label(my, mm),
                    "total": mtot,
                    "count": month_counts.get(mk, 0),
                    "budget_limit": mbud,
                    "budget_remaining": round(mbud - mtot, 2) if mbud is not None else None,
                    "budget_percent": round((mtot / mbud) * 100, 1) if mbud and mbud > 0 else None,
                    "notes": mrec.get("notes", ""),
                }
            )

        # Budget context for current scope
        scope_budget: float | None = None
        if month_key:
            _, _, mk_t = parse_month_key(month_key)
            scope_budget = active_months.get(mk_t, {}).get("budget_limit")
        elif year is not None:
            yrec = active_years.get(int(year), {})
            if yrec.get("annual_budget") is not None:
                scope_budget = yrec["annual_budget"]
            else:
                month_buds = [m["budget_limit"] for m in by_month if m.get("budget_limit") is not None]
                scope_budget = round(sum(month_buds), 2) if month_buds else None

        budget_remaining = round(scope_budget - total_amount, 2) if scope_budget is not None else None
        budget_percent = round((total_amount / scope_budget) * 100, 1) if scope_budget and scope_budget > 0 else None

        return {
            "currency": data.get("currency", "PHP"),
            "currency_symbol": data.get("currency_symbol", "₱"),
            "scope": {
                "year": int(year) if year is not None else None,
                "month_key": parse_month_key(month_key)[2] if month_key else None,
            },
            "total_amount": total_amount,
            "expense_only_total": expense_only_total,
            "income_total": income_total,
            "count": count,
            "active_days": active_days,
            "average_per_transaction": avg_per_txn,
            "average_per_day": avg_per_day,
            "budget_limit": scope_budget,
            "budget_remaining": budget_remaining,
            "budget_percent": budget_percent,
            "top_category": by_category[0] if by_category else None,
            "by_year": by_year,
            "by_month": by_month,
            "by_category": by_category,
            "by_type_mode": by_type_mode,
            "by_payment_method": by_payment,
            "by_day_of_week": by_day_of_week,
            "by_date": by_date,
        }

    # ------------------------------------------------------------------
    # Google Sheets CSV Export / Import
    # ------------------------------------------------------------------
    def export_csv(
        self,
        output_path: str | Path | None = None,
        *,
        year: int | None = None,
        month_key: str | None = None,
    ) -> str:
        expenses = self.list_expenses(year=year, month_key=month_key)
        # Chronological ascending order matches typical spreadsheets
        expenses.sort(key=lambda e: (str(e["date"]), str(e["created_at"])))
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(CSV_HEADERS)
        for e in expenses:
            writer.writerow(
                [
                    e["date"],
                    e["item"],
                    e["category"],
                    e["type_mode"],
                    e["payment_method"],
                    f"{float(e['amount']):.2f}",
                    e["day_of_week"],
                ]
            )
        csv_text = buf.getvalue()
        if output_path is not None:
            Path(output_path).write_text(csv_text, encoding="utf-8")
        return csv_text

    def import_csv(
        self,
        csv_source: str | Path,
        *,
        is_raw_text: bool = False,
        skip_duplicates: bool = True,
        actor: str = "user-cli",
        device: str | None = None,
    ) -> dict[str, Any]:
        if is_raw_text:
            raw_text = str(csv_source)
            src_label = "csv-upload"
        else:
            p = Path(csv_source)
            raw_text = p.read_text(encoding="utf-8-sig")
            src_label = p.name

        reader = csv.DictReader(io.StringIO(raw_text.lstrip("\ufeff")))
        if not reader.fieldnames:
            raise ValueError("CSV file has no headers.")

        def pick(row: dict[str, Any], candidates: tuple[str, ...]) -> str:
            lowered = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
            for cand in candidates:
                if cand in lowered and lowered[cand] is not None:
                    return str(lowered[cand]).strip()
            return ""

        existing_sigs = set()
        if skip_duplicates:
            for e in self.list_expenses():
                existing_sigs.add((e["date"], e["item"].lower(), round(float(e["amount"]), 2)))

        imported: list[dict[str, Any]] = []
        skipped = 0
        errors: list[str] = []

        for idx, row in enumerate(reader, start=2):
            raw_date = pick(row, ("date",))
            raw_item = pick(row, ("item / description", "item/description", "item", "description"))
            raw_amount = pick(row, ("amount", "price", "cost"))
            if not raw_date and not raw_item and not raw_amount:
                continue
            try:
                date_iso = parse_date_flexible(raw_date)
                amount_val = parse_amount(raw_amount)
                if not raw_item:
                    raise ValueError("Missing Item / Description")
                sig = (date_iso, raw_item.lower(), amount_val)
                if skip_duplicates and sig in existing_sigs:
                    skipped += 1
                    continue

                cat = pick(row, ("category",)) or "Miscellaneous"
                tmode = pick(row, ("type / mode", "type/mode", "type", "mode")) or "Need"
                pmethod = pick(row, ("payment method", "payment", "method")) or "Cash"
                notes = pick(row, ("notes", "note", "remarks"))

                rec = self.create_expense(
                    date=date_iso,
                    item=raw_item,
                    category=cat,
                    type_mode=tmode,
                    payment_method=pmethod,
                    amount=amount_val,
                    notes=notes,
                    source="csv-import",
                    actor=actor,
                    device=device,
                )
                imported.append(rec)
                existing_sigs.add(sig)
            except Exception as exc:
                errors.append(f"Row {idx}: {exc}")

        append_audit(
            "CSV_IMPORT",
            "ledger",
            src_label,
            f"Imported {len(imported)} expense(s) from {src_label} (skipped {skipped}, errors {len(errors)})",
            actor=actor,
            device=self._device(device),
            after={"imported_count": len(imported), "skipped": skipped, "errors": errors[:10]},
            root=self.root,
        )
        return {"imported": len(imported), "skipped": skipped, "errors": errors, "records": imported}
