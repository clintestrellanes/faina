---
name: digest-expense-list
description: >-
  Use this skill whenever the user asks to check, parse, or digest their saved
  Quick Expense List or raw inbox expenses into structured ledger entries, and
  automatically remove the digested list afterward.
---

# Digest Expense List (Quick List $\rightarrow$ Structured Ledger)

## Goal
Read all pending raw expenses saved via the FAINA HTML Dashboard (`Quick List`), Termux (`faina log`), or loose `data/inbox/*.txt` files, convert each item into a structured 7-column expense record, **remove the digested items from the active list**, and sync back to GitHub.

## Exact Procedure

1. **Pull latest data from GitHub (2-way semantic sync):**
   ```bash
   python3 faina.py startup --json
   ```

2. **Read all pending items, AI context messages, and existing taxonomy options:**
   ```bash
   python3 faina.py inbox list --json
   ```
   Check BOTH:
   - Top-level `ai_message` (list-wide message/instructions from the user, e.g. *"These are all from October 2025"* or *"All paid via GCash"*).
   - Per-item `context` field on each item in `items` (batch-specific context such as overridden year/month/trip/payment rules). Per-item `context` overrides `ai_message` if both specify conflicting dates/rules; otherwise combine them!
   Also inspect the current dropdown taxonomy (`categories`, `types_modes`, `payment_methods`) from `data/ledger.json` (read-only) so every parsed entry maps cleanly to the user's existing labels.

   - If `count == 0`, tell the user the Quick Expense List is already empty and stop.

3. **Parse every pending raw item into the 7 spreadsheet columns:**
   - `Date`: Honor explicit date/month/year from the item text, per-item `context`, or top-level `ai_message` FIRST (e.g., if `context` says `"Year 2025, Oct"` and item says `"Oct 12 lunch 145"`, use `2025-10-12`); otherwise default to the item's `created_at` local date or today (`YYYY-MM-DD`).
   - `Item / Description`: Clean, readable merchant/item description (e.g., `"145 jbee lunch gcash"` $\rightarrow$ `"Jollibee Lunch"`).
   - `Category`: Best match from existing `metadata.categories` (e.g., `Food & Dining`, `Transportation`, `Groceries`, `Bills & Utilities`, `School & Work`, `Health`, `Entertainment`, `Shopping`, `Savings / Transfer`, `Miscellaneous`).
   - `Type / Mode`: Best match from `metadata.types_modes` (`Need`, `Want`, `Fixed`, `Variable`, `Income`, `Transfer`).
   - `Payment Method`: Extract from text (`gcash` $\rightarrow$ `GCash`, `maya` $\rightarrow$ `Maya`, `card`/`debit` $\rightarrow$ `Debit Card`, `bank` $\rightarrow$ `Bank Transfer`; default `Cash` if unspecified).
   - `Amount`: Numeric value in PHP (handle split math if specified, e.g., `"300 coffee split 2"` $\rightarrow$ `150.00` with note `"Split 2 ways from 300"`).
   - `Day of the Week`: Auto-computed by `faina.py` from `Date`.

   > If a line is genuinely ambiguous (e.g. missing an amount entirely), ask the user before digesting that specific item — digest the unambiguous items only if requested, and leave the ambiguous item's ID out of `digest-complete` so it isn't deleted!

4. **Insert each parsed expense via CLI (NEVER hand-edit JSON):**
   ```bash
   python3 faina.py add \
     --date "YYYY-MM-DD" \
     --item "Jollibee Lunch" \
     --category "Food & Dining" \
     --type "Need" \
     --payment "GCash" \
     --amount 145 \
     --notes "" \
     --source ai-digest \
     --actor agy-agent \
     --json
   ```
   Collect each returned expense `"id"` (`exp_...`).

5. **Remove the digested items from the active Quick Expense List:**
   ```bash
   python3 faina.py inbox digest-complete \
     --ids <inq_id_1> <inq_id_2> \
     --expense-ids <exp_id_1> <exp_id_2> \
     --actor agy-agent \
     --json
   ```
   *(If all active items + `.txt` files were digested, you may pass `--all` along with `--expense-ids ...`.)*
   This cleanly removes them from the HTML dashboard & CLI list using sync-safe tombstones and logs a full `INBOX_DIGEST` record in `data/audit_log.jsonl`.

6. **Sync & Push back to GitHub:**
   ```bash
   python3 faina.py update "digest: processed <N> expenses from Quick List" --json
   ```

7. **Report Results:**
   Present a concise Markdown table showing every digested expense (`Date`, `Day`, `Item`, `Category`, `Type`, `Payment`, `Amount`), confirm the Quick List is now cleared (`0 pending`), and show the updated month total.
