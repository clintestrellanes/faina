# FAINA — fAInancial Tracker

Zero-dependency, local-first, **AI-assisted financial tracker** with a dark editorial sidebar dashboard, full manual CRUD in both browser and terminal, and **conflict-free 2-way semantic Git sync** across your **PC / Laptop** and **Android Phone (Termux)**.

---

## Architecture: Public App + Private `data/` Vault

FAINA cleanly separates open-source application code from your personal finances so you can receive app updates anytime via `faina upgrade` while keeping every transaction strictly private:

```text
faina/                 ← Public open-source app repo (data/ is gitignored)
└── data/              ← Your own Private GitHub repo (ledger.json, inbox/queue.json, audit_log.jsonl)
```

- **Trying locally on 1 device:** Zero GitHub setup needed — works offline immediately with a local `data/` vault.
- **Syncing PC ↔ Phone / multiple devices:** `./setup.sh` walks you through signing into GitHub via `gh`, creating a **Private** `faina-data` repository automatically on your first device, and auto-cloning/linking it on every other device.

---

## Key Features
- **Zero Dependencies:** Pure Python 3 standard library + Vanilla HTML/CSS/JS — no `node_modules`, no `.venv`, no build step.
- **Full Manual CRUD (HTML Dashboard + Terminal):** Create, inspect, edit, soft-delete, and restore **Expenses** (exact 7 Google Sheets columns), **Year & Month Sets** (with annual/monthly budgets), **Custom Categories / Types / Payment Methods**, and **Quick Expense List** items.
- **Quick Expense List + AI Message → Antigravity Digest:** Save messy raw expenses + an optional **Message / Context for AI** (e.g., *"This list is from October 2025, all GCash"*) from your phone's dashboard or `faina log`, push via `Update`, then command Antigravity (`agy`) to *"check and digest the list"* — it converts every line into structured expenses, logs `INBOX_DIGEST`, and removes the digested list cleanly on all synced devices.
- **Conflict-Free 2-Way Semantic Git Sync:** 3-way record merger inside `data/` using UUID keys, UTC `updated_at` Last-Write-Wins, soft-delete tombstones, and CRDT audit log merging (zero force-pushes, zero JSON merge conflict markers).
- **Immutable Audit Log:** Every create, edit, delete, restore, AI digest, and resolved sync conflict is recorded in `data/audit_log.jsonl` with 1-click Undo/Restore.
- **Google Sheets Compatible:** Exact 7-column schema (`Date`, `Item / Description`, `Category`, `Type / Mode`, `Payment Method`, `Amount`, `Day of the Week`) with CSV import & export.

---

## One-Command Setup

### Android Phone (Termux) — All-in-One Command
Installs Python, Git, and GitHub CLI (`gh`), clones FAINA into Termux home (`~/faina`), walks you through GitHub login, and automatically creates or links your **Private** `faina-data` vault:

```bash
pkg update -y && pkg install -y python git gh && git clone https://github.com/clintestrellanes/faina.git ~/faina && cd ~/faina && ./setup.sh --device phone --gh
```

### Linux / macOS / Other PC — All-in-One Command
Clones FAINA, installs the global `faina` CLI, and runs the interactive GitHub CLI (`gh`) private vault walkthrough (creates `faina-data` on your first device, or auto-clones & links it on any additional PC/laptop):

```bash
git clone https://github.com/clintestrellanes/faina.git ~/faina && cd ~/faina && ./setup.sh --gh
```

### Local-Only Quick Try (No GitHub Sync Yet)
```bash
git clone https://github.com/clintestrellanes/faina.git ~/faina && cd ~/faina && ./setup.sh --local-only
```

*(You can enable multi-device sync anytime later by running `faina connect-data --gh`.)*

---

## Step-by-Step Setup Guide

### Step 1 — First Device (PC or Phone)
1. Run the one-command setup above (or clone and run `./setup.sh`).
2. When prompted by the `gh` wizard:
   - Sign in to GitHub via the 1-time 8-digit browser device code (`gh auth login`).
   - Accept the default private vault repo name (`faina-data`) or type your own.
   - FAINA creates the **Private** repo automatically, configures privacy-safe Git identity if missing, links it to `data/`, and pushes your initial vault.
3. Launch the dashboard or terminal tracker:
   ```bash
   faina view       # opens local HTML dashboard at http://127.0.0.1:8765
   faina viewt      # view budget summary directly in your terminal
   ```

### Step 2 — Second Device (Android Termux or Another PC)
1. Run the **Android Termux** or **Linux / macOS** one-command setup above on your second device.
2. Log in with the same GitHub account and enter the same vault name (`faina-data`).
3. FAINA detects your existing **Private** `faina-data` repo, clones it into `data/`, and your devices are immediately in 2-way sync.

*(Prefer linking a private repo URL manually without `gh`? Run `./setup.sh --data-repo https://github.com/<you>/faina-data.git` or `faina connect-data <url>`.)*

---

## Daily Workflows

### Outside on Your Phone → AI Digest
1. Open the dashboard (`faina view` → `http://127.0.0.1:8765`) and go to **Quick List** (or run `faina log "145 jollibee lunch gcash" -m "Oct 2025"` in Termux).
2. Add an optional **Message / Context for AI** (e.g., which year/month the list belongs to) and save your raw lines.
3. Click **Update** in the sidebar (or run `faina update "phone expenses"`).
4. Open Antigravity (`agy`) inside `~/faina` on your PC or Termux and say: **"check and digest the list"**.
5. Antigravity syncs, inserts every structured expense, removes the digested list + AI message, logs `INBOX_DIGEST`, and pushes back so both devices match.

### Upgrading FAINA App Code (Keeps `data/` Untouched)
```bash
faina upgrade
```

---

## Commands Reference (`faina help`)
- `faina startup` — 2-way semantic pull/merge on private `data/` vault + quick pulse
- `faina update ["message"]` — Merge, commit, and push private `data/` vault
- `faina connect-data --gh` — Interactive `gh` walkthrough (login + create/link PRIVATE `data/` repo)
- `faina connect-data <url>` — Manually connect or clone a private GitHub repo into `data/`
- `faina upgrade` — Pull latest open-source FAINA app updates (keeps `data/` untouched)
- `faina view [--port 8765]` — Sync `data/` & start local HTML dashboard (`http://127.0.0.1:8765`)
- `faina viewt [YYYY|YYYY-MM|--overall|--years]` — View budget tracker right in terminal
- `faina add` / `faina show <id>` / `faina edit <id>` / `faina delete <id>` / `faina undo <id>`
- `faina period list|add-year|edit-year|delete-year|add-month|edit-month|delete-month`
- `faina log "145 jollibee" -m "Oct 2025"` / `faina inbox list|add|message|edit|delete|clear`
- `faina audit` / `faina import-csv file.csv` / `faina export-csv out.csv`
- `faina status` / `faina help`
- Optional session bare commands (`startup`, `update`, `upgrade`, `viewt`, `view`, `help`): `source ./scripts/activate.sh`
