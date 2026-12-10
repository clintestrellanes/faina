# FAINA — fAInancial Tracker

Zero-dependency, local-first, **AI-assisted financial tracker** with an editorial dark dashboard, full manual CRUD in both browser and terminal, and **conflict-free 2-way semantic Git sync** between your **Linux PC** and **Android Phone (Termux)**.

## Architecture: Public App + Private `data/` Vault

FAINA cleanly separates open-source application code from your personal finances so you can stay up to date with `faina upgrade` while keeping every peso strictly private:

```text
faina/                 ← Public open-source app repo (data/ is gitignored!)
└── data/              ← Your own Private GitHub repo (ledger.json, inbox/queue.json, audit_log.jsonl)
```

- **Local single-device use:** Clone `faina`, run `./setup.sh` — works immediately offline with zero extra repos.
- **Multi-device PC $\leftrightarrow$ Phone sync:** Create 1 empty **Private** GitHub repo (e.g. `faina-data`) and connect it once via `./setup.sh --data-repo <private-url>` or `faina connect-data <private-url>`.

---

## Key Features
- **Zero Dependencies:** Pure Python 3 standard library + Vanilla HTML/CSS/JS — clones and runs instantly on PC and Termux (`pkg install python git`).
- **Full Manual CRUD (HTML Dashboard + Terminal):** Manage **Expenses** (exact 7 Google Sheets columns), **Year & Month Sets** (with budget limits), **Custom Categories/Types/Payment Methods**, and **Quick Expense List** items.
- **Quick Expense List + AI Context $\rightarrow$ Antigravity Digest:** Drop raw expenses + an optional **Message / Context for AI** (e.g., *"Year 2025, Oct expenses"*) from your phone's dashboard or `faina log`, push via `Update`, then tell Antigravity (`agy`) to *"check and digest the list"* — it categorizes everything into your ledger, logs `INBOX_DIGEST`, and removes the digested list cleanly on both devices.
- **Conflict-Free 2-Way Git Sync:** Semantic 3-way JSON merger inside `data/` using UUID keys, UTC `updated_at` Last-Write-Wins, soft-delete tombstones, and CRDT audit log merging (zero force-pushes, zero JSON merge conflict markers).
- **Immutable Audit Log:** Every mutation, AI digest, and resolved conflict is logged to `data/audit_log.jsonl` with 1-click Undo/Restore.

---

## Quick Start

### 1. Local Setup (PC)
```bash
git clone https://github.com/clintestrellanes/faina.git ~/faina
cd ~/faina
./setup.sh
```

### 2. Connect Your Private Data Repo (for PC $\leftrightarrow$ Termux Sync)
Create an empty **Private** repo on GitHub (e.g. `faina-data`), then connect it:
```bash
faina connect-data https://github.com/<you>/faina-data.git
faina update "initial vault"
```

### 3. Clone on Android Termux
```bash
pkg update && pkg install python git
git clone https://github.com/clintestrellanes/faina.git ~/faina
cd ~/faina
./setup.sh --device phone --data-repo https://github.com/<you>/faina-data.git
```

### 4. Upgrade FAINA App Code Anytime (Without Touching `data/`)
```bash
faina upgrade
```

---

## Commands Reference (`faina help`)
- `faina startup` — 2-way semantic pull/merge on private `data/` vault
- `faina update "message"` — Merge, commit, and push private `data/` vault
- `faina connect-data <url>` — Connect or clone your private GitHub repo into `data/`
- `faina upgrade` — Pull latest open-source FAINA app updates (keeps `data/` untouched)
- `faina view` — Sync `data/` & start local HTML dashboard (`http://127.0.0.1:8765`)
- `faina viewt [YYYY|YYYY-MM|--overall|--years]` — View budget tracker right in terminal
- `faina add` / `faina show <id>` / `faina edit <id>` / `faina delete <id>` / `faina undo <id>`
- `faina period list|add-year|edit-year|delete-year|add-month|edit-month|delete-month`
- `faina log "145 jollibee" -m "Oct 2025"` / `faina inbox list|add|message|edit|delete|clear`
- `faina audit` / `faina import-csv file.csv` / `faina export-csv out.csv`
- Optional session bare commands (`startup`, `update`, `upgrade`, `viewt`, `view`, `help`): `source ./scripts/activate.sh`
