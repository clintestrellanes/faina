---
name: sync-recovery
description: >-
  Use this skill whenever the user asks to inspect audit history, review resolved
  2-way sync conflicts, undo/restore deleted expenses or period sets, or troubleshoot Git sync in FAINA.
---

# FAINA 2-Way Sync & Audit Recovery

## Steps

1. **Inspect Sync Status:**
   ```bash
   python3 faina.py status --json
   ```

2. **Review Sync Merges or Concurrent Conflicts:**
   ```bash
   python3 faina.py audit --action CONFLICT_RESOLVED --limit 20 --json
   python3 faina.py audit --action SYNC_MERGE --limit 10 --json
   ```
   Each `CONFLICT_RESOLVED` event includes the full `before` (losing snapshot) and `after` (winning snapshot) so nothing is ever lost. If the user prefers the losing version's values, re-apply them via `python3 faina.py edit <id> ... --actor agy-agent`.

3. **Find & Restore Soft-Deleted Items:**
   ```bash
   python3 faina.py audit --action EXPENSE_DELETE --limit 20 --json
   python3 faina.py undo <exp_id> --actor agy-agent
   ```
   For deleted Year or Month sets:
   ```bash
   python3 faina.py undo <YYYY> --type year --actor agy-agent
   python3 faina.py undo <YYYY-MM> --type month --actor agy-agent
   ```

4. **Inspect Previously Digested Quick Lists:**
   ```bash
   python3 faina.py audit --action INBOX_DIGEST --limit 10 --json
   ```
   Shows the exact original raw list lines and the `expense_ids` created from them.

5. **Push Recovery Changes:**
   ```bash
   python3 faina.py update "recovery: restored item via audit log"
   ```
