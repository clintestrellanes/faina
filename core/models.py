"""Canonical schema definitions, normalization, and validators for FAINA."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any

from core.config import utc_now_iso

SCHEMA_VERSION = 1

DEFAULT_CURRENCY = "PHP"
DEFAULT_CURRENCY_SYMBOL = "₱"

DEFAULT_CATEGORIES = [
    "Food & Dining",
    "Transportation",
    "Groceries",
    "Bills & Utilities",
    "School & Work",
    "Health",
    "Entertainment",
    "Shopping",
    "Savings / Transfer",
    "Miscellaneous",
]

DEFAULT_TYPES_MODES = [
    "Need",
    "Want",
    "Fixed",
    "Variable",
    "Income",
    "Transfer",
]

DEFAULT_PAYMENT_METHODS = [
    "Cash",
    "GCash",
    "Maya",
    "Debit Card",
    "Credit Card",
    "Bank Transfer",
]

MONTH_NAMES = [
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

DAYS_OF_WEEK = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

CSV_HEADERS = [
    "Date",
    "Item / Description",
    "Category",
    "Type / Mode",
    "Payment Method",
    "Amount",
    "Day of the Week",
]


def generate_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def parse_date_flexible(raw: str) -> str:
    """Parse common spreadsheet / user date formats into strict YYYY-MM-DD."""
    text = str(raw).strip()
    if not text:
        raise ValueError("Date cannot be empty.")

    # Direct ISO prefix match (handles YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)
    iso_match = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if iso_match:
        y, m, d = int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3))
        dt = datetime(y, m, d)
        return dt.strftime("%Y-%m-%d")

    formats = [
        "%Y/%m/%d",
        "%m/%d/%Y",
        "%m-%d-%Y",
        "%d/%m/%Y",
        "%b %d, %Y",
        "%B %d, %Y",
        "%b %d %Y",
        "%B %d %Y",
        "%d %b %Y",
        "%d %B %Y",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    raise ValueError(f"Invalid date format '{raw}'. Use YYYY-MM-DD (e.g., 2026-12-10).")


def compute_day_of_week(date_str: str) -> str:
    """Return full English weekday name (Monday..Sunday) for a YYYY-MM-DD string."""
    dt = datetime.strptime(parse_date_flexible(date_str), "%Y-%m-%d")
    return DAYS_OF_WEEK[dt.weekday()]


def parse_amount(raw: Any) -> float:
    """Parse numeric or formatted currency strings (e.g. '₱1,250.50') into float."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        val = round(float(raw), 2)
    else:
        text = str(raw).strip()
        cleaned = re.sub(r"[₱$,\s]|php", "", text, flags=re.IGNORECASE)
        if not cleaned:
            raise ValueError("Amount cannot be empty.")
        try:
            val = round(float(cleaned), 2)
        except ValueError as exc:
            raise ValueError(f"Invalid amount '{raw}'.") from exc
    if val < 0:
        raise ValueError("Amount cannot be negative.")
    return val


def parse_optional_budget(raw: Any) -> float | None:
    if raw is None or str(raw).strip() == "":
        return None
    return parse_amount(raw)


def normalize_month_key(year: int, month: int) -> str:
    y = int(year)
    m = int(month)
    if y < 1900 or y > 2200:
        raise ValueError(f"Year out of range: {year}")
    if m < 1 or m > 12:
        raise ValueError(f"Month must be 1..12, got: {month}")
    return f"{y:04d}-{m:02d}"


def parse_month_key(raw: str) -> tuple[int, int, str]:
    text = str(raw).strip()
    match = re.match(r"^(\d{4})-(\d{1,2})$", text)
    if not match:
        raise ValueError(f"Invalid month key '{raw}'. Expected YYYY-MM (e.g., 2026-12).")
    y, m = int(match.group(1)), int(match.group(2))
    return y, m, normalize_month_key(y, m)


def month_label(year: int, month: int) -> str:
    return f"{MONTH_NAMES[int(month)]} {int(year)}"


def default_ledger(now: str | None = None) -> dict[str, Any]:
    ts = now or utc_now_iso()
    return {
        "schema_version": SCHEMA_VERSION,
        "currency": DEFAULT_CURRENCY,
        "currency_symbol": DEFAULT_CURRENCY_SYMBOL,
        "metadata": {
            "updated_at": ts,
            "categories": list(DEFAULT_CATEGORIES),
            "types_modes": list(DEFAULT_TYPES_MODES),
            "payment_methods": list(DEFAULT_PAYMENT_METHODS),
        },
        "years": {},
        "months": {},
        "expenses": {},
    }


def default_queue() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "ai_message": {
            "text": "",
            "updated_at": "",
            "device": "",
        },
        "items": {},
    }


def validate_ledger_dict(data: Any) -> list[str]:
    """Return list of schema errors (empty list means valid)."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Ledger root must be a JSON object."]
    for key in ("schema_version", "metadata", "years", "months", "expenses"):
        if key not in data:
            errors.append(f"Missing top-level key: '{key}'.")
    if not isinstance(data.get("years", {}), dict):
        errors.append("'years' must be an object.")
    if not isinstance(data.get("months", {}), dict):
        errors.append("'months' must be an object.")
    if not isinstance(data.get("expenses", {}), dict):
        errors.append("'expenses' must be an object.")
    meta = data.get("metadata")
    if not isinstance(meta, dict):
        errors.append("'metadata' must be an object.")
    else:
        for list_key in ("categories", "types_modes", "payment_methods"):
            if not isinstance(meta.get(list_key), list):
                errors.append(f"'metadata.{list_key}' must be a list.")

    for exp_id, exp in (data.get("expenses") or {}).items():
        if not isinstance(exp, dict):
            errors.append(f"Expense '{exp_id}' must be an object.")
            continue
        for req in ("id", "date", "item", "category", "type_mode", "payment_method", "amount", "day_of_week", "updated_at"):
            if req not in exp:
                errors.append(f"Expense '{exp_id}' missing required field '{req}'.")
    return errors


def validate_queue_dict(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Queue root must be a JSON object."]
    if "items" not in data or not isinstance(data["items"], dict):
        errors.append("Queue must contain an 'items' object.")
        return errors
    for item_id, item in data["items"].items():
        if not isinstance(item, dict):
            errors.append(f"Queue item '{item_id}' must be an object.")
            continue
        for req in ("id", "text", "created_at", "updated_at"):
            if req not in item:
                errors.append(f"Queue item '{item_id}' missing required field '{req}'.")
    return errors
