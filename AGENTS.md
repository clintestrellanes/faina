# FAINA — fAInancial Tracker (Agent Guidelines)

> **Cross-Device Invariant:** This repository runs on both Linux PC and Android Termux. ALWAYS use **repo-relative paths** (`data/ledger.json`, `data/inbox/queue.json`, `data/audit_log.jsonl`, `faina.py`). NEVER hardcode machine-specific home paths like `/home/...` or `/data/data/com.termux/...`.

---

## 1. Two-Repo Security Architecture (Public App + Private `data/`)

- **Outer Repo (`faina/`):** Open-source application code (`core/`, `web/`, `faina.py`, `.agents/`). **`data/` is gitignored** and blocked by `.githooks/pre-commit` so personal financial records NEVER leak into the public repository.
- **Nested Private Vault (`faina/data/`):** Standalone Git repository pointing to the user's **Private** GitHub repo containing `ledger.json`, `inbox/queue.json`, and `audit_log.jsonl`.
  - `python3 faina.py startup` & `python3 faina.py update` run 2-way semantic sync strictly inside **`data/`**.
  - `python3 faina.py upgrade` pulls app updates in **`faina/`** without touching `data/`.

---

## 2. Canonical Data & Spreadsheet Schema

FAINA tracks personal finances matching the exact 7 Google Sheets columns:
`Date` | `Item / Description` | `Category` | `Type / Mode` | `Payment Method` | `Amount` | `Day of the Week`

- **Ledger Store:** `data/ledger.json` (Years, Months, Expenses, Metadata options, currency `PHP` / `₱`).
- **Quick Expense List (AI Digest Queue):** `data/inbox/queue.json` (includes top-level `ai_message` and per-item `context`, plus any loose raw `data/inbox/*.txt` files).
- **Immutable Audit Log:** `data/audit_log.jsonl` (append-only NDJSON).

---

## 3. Mandatory CLI-First Mutation Invariant

- **ALWAYS mutate financial data through `python3 faina.py ... --actor agy-agent`** rather than editing `data/ledger.json`, `data/inbox/queue.json`, or `data/audit_log.jsonl` directly.
- Using `faina.py` guarantees UUID generation, automatic `day_of_week`, auto-creation of Year/Month sets, sync-safe tombstones, and complete `before`/`after` audit logs.

---

## 4. Quick Expense List Digest Workflow

When the user asks to **"check and digest the list"**, **"digest my expenses"**, or **"process inbox"**, activate `.agents/skills/digest-expense-list/SKILL.md`:
1. Run `python3 faina.py startup --json` to pull & merge the latest saved list from the user's private `data/` repo.
2. Read all pending items & AI context via `python3 faina.py inbox list --json` (check both top-level `ai_message` and per-item `context`).
3. Parse each raw item into structured 7-column fields and insert via `python3 faina.py add --actor agy-agent --source ai-digest ...`.
4. **Remove the digested items & clear the AI message** via `python3 faina.py inbox digest-complete --ids ... --expense-ids ... --actor agy-agent --json` (or `--all`).
5. Run `python3 faina.py update "digest: processed N expenses from list"` so GitHub and the user's phone dashboard immediately reflect the new expenses and emptied list.

---

## 5. Sync & Safety Rules

- **NEVER run `git push --force`**. Always sync financial data via `python3 faina.py startup` and `python3 faina.py update`.
- **NEVER force-add `data/`** or commit `.faina-device.json`, `.env`, `credentials.json`, or `token.json` to the public app repository.
- For financial math and reports, ALWAYS query `python3 faina.py viewt --json` rather than manually summing JSON files in your head.
