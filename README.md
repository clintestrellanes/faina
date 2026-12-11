<div align="center">

# FAINA — fAInancial Tracker

**Zero-dependency, local-first, AI-assisted personal financial tracker with a dark editorial dashboard, full terminal & browser CRUD, and conflict-free 2-way Git sync across PC and Android Termux.**

[![Python 3 Stdlib](https://img.shields.io/badge/Python-3.10%2B%20Stdlib-090a0b?style=flat-square&logo=python&logoColor=white)](#prerequisites)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero-847dff?style=flat-square)](#why-faina)
[![Platforms](https://img.shields.io/badge/Platforms-Linux%20%7C%20macOS%20%7C%20Android%20Termux-00b3dd?style=flat-square)](#one-command-setup)
[![License: MIT](https://img.shields.io/badge/License-MIT-2e2e2e?style=flat-square)](LICENSE)

[One-Command Setup](#one-command-setup) • [Visual Tour](#visual-tour) • [Architecture & Sync](#architecture-public-app--private-data-vault) • [Daily Workflows](#daily-workflows) • [CLI Reference](#complete-cli-reference) • [Antigravity AI](#antigravity-agent-skills--hooks)

<br />

<img src="docs/media/dashboard-overview.png" alt="FAINA Desktop Overview Dashboard" width="100%" />

</div>

---

## Why FAINA?

> *"I made FAINA because I want full control and personalization — and you can have that too. Plus, with AI agents, you get your own secretary working for you. This way, I can handle my finances easily: I just review and check, with as little manual input as possible."*

**FAINA is an AI-agent harness and financial right hand.** Rather than being another rigid cloud finance app, it gives your LLMs and coding agents (like Antigravity, Claude Code, or any CLI-capable agent) structured tools, guardrails, audit logging, and conflict-free Git sync so they handle the tedious logging, categorization, and reporting — while you keep full ownership and simply review, verify, and stay in control.

Most personal finance trackers force you to choose between **cloud subscription apps that own your data**, **clunky mobile spreadsheets**, or **heavy self-hosted stacks**. FAINA takes a local-first, agent-ready approach:

- **Zero dependencies & zero build step:** Pure Python 3 standard library + vanilla HTML/CSS/JS. No `node_modules`, no `.venv`, no `pip install`, no hosted database — clones in seconds on both desktop and Android Termux.
- **Public App + Private `data/` Vault:** Open-source app code (`faina/`) stays cleanly separated from your personal financial records (`faina/data/` in your own **Private** GitHub repo). Upgrade FAINA anytime via `faina upgrade` without ever touching or exposing your finances.
- **Full manual CRUD + AI-assisted capture:** Add, edit, filter, soft-delete, and restore **Expenses**, **Year/Month Sets**, **Custom Categories/Types/Payments**, and **Quick Expense List** items from either the browser dashboard (protected by a universal CRUD confirmation modal) or the terminal CLI.
- **Built for real mobile life (Quick List + AI Context):** Jot messy raw expenses + an optional **Message / Context for AI** (e.g., *"Year 2025 — October trip, all GCash"*) on your phone while outside, push via `Update`, and command Antigravity (`agy`) to *"check and digest the list"* — it categorizes every entry into your 7-column ledger, logs `INBOX_DIGEST`, and removes the digested list cleanly across all devices.
- **Conflict-free 2-way semantic Git sync:** Record-level 3-way JSON merger using UUID keys, UTC `updated_at` Last-Write-Wins, soft-delete tombstones, and CRDT NDJSON audit logging — zero force-pushes and zero JSON merge conflict markers even after concurrent offline edits on PC and phone.
- **Google Sheets compatible:** Matches the exact 7 spreadsheet columns (`Date`, `Item / Description`, `Category`, `Type / Mode`, `Payment Method`, `Amount`, auto-computed `Day of the Week`) with 1-click CSV import & export.

---

## Visual Tour

### Interactive Walkthrough (Browser Dashboard)

> Switching from All-Time to December 2026 Daily Spend, tapping graph points for live values, checking the Quick Expense List with pinned AI context, inspecting the 7-column ledger, confirming an expense create modal, browsing Period Sets, and reviewing the Audit Log.

<p align="center">
  <img src="docs/media/faina-walkthrough.gif" alt="FAINA Dashboard Interactive Walkthrough" width="100%" />
</p>

### Mobile & Android Termux Experience

> Designed specifically for narrow phone viewports: compact single-row sticky header that **auto-hides when scrolling down and reappears on scroll up**, toggleable **Period** drawer, slide-over sidebar, and **pressable/tappable Daily Spend & Weekly Rhythm graph points** with large touch hit targets and live readout bars.

<p align="center">
  <img src="docs/media/mobile-showcase.png" alt="FAINA Mobile Views: Overview, Tappable Daily Spend Chart, and Quick List with AI Context" width="100%" />
</p>

### Terminal Budget Tracker & Sync Status (`faina viewt` · `faina status` · `faina inbox`)

> Full colored ANSI terminal UI that adapts automatically to both narrow Termux phone terminals and wide desktop monitors — including budget progress bars, category/payment/weekday splits, unsynced `data/` change alerts, and a ready-to-copy clone command for new devices.

<p align="center">
  <img src="docs/media/terminal-showcase.png" alt="FAINA Terminal CLI Showcase: faina status, faina inbox list, and faina viewt 2026-12" width="100%" />
</p>

### Dashboard Views Deep Dive

<details open>
<summary><strong>1. Quick Expense List + AI Message / Context</strong> (Phone / PC Capture → Antigravity Digest)</summary>
<br />
<p>Paste raw lines with per-batch <code>AI CONTEXT</code> or pin an overall <code>PINNED MESSAGE FOR AI</code> (e.g., overriding year, month, or default payment method). Edit, delete, or manually convert any line right in the browser — or let Antigravity digest and remove the list automatically.</p>
<img src="docs/media/dashboard-quick-list.png" alt="FAINA Quick Expense List with Pinned AI Message and Context Pills" width="100%" />
</details>

<details>
<summary><strong>2. 7-Column Expense Ledger & Universal CRUD Confirmation Modal</strong></summary>
<br />
<p>Multi-facet live search & filters across Category, Type/Mode, Payment Method, and Day of the Week, with CSV Import/Export. Every create, update, delete, restore, and bulk import shows a clean summary confirmation modal before writing.</p>
<img src="docs/media/dashboard-expenses.png" alt="FAINA 7-Column Expense Ledger" width="100%" />
<br /><br />
<img src="docs/media/dashboard-confirm-modal.png" alt="FAINA Universal CRUD Confirmation Modal" width="100%" />
</details>

<details>
<summary><strong>3. Years & Months Budget Sets + Custom Taxonomy Manager</strong></summary>
<br />
<p>Create explicit Year and Month sets with annual/monthly budget limits, track utilization bars, jump straight into any period's overview, and customize Categories, Types/Modes, and Payment Methods on the fly.</p>
<img src="docs/media/dashboard-sets.png" alt="FAINA Years and Months Sets Manager" width="100%" />
</details>

<details>
<summary><strong>4. Immutable Audit Log & 1-Click Restore</strong></summary>
<br />
<p>Every mutation (manual web, manual CLI, AI digest, CSV import, or 2-way sync merge) writes an immutable NDJSON event with <code>before</code>/<code>after</code> JSON snapshots and 1-click Restore on deleted items.</p>
<img src="docs/media/dashboard-audit.png" alt="FAINA Immutable Audit Log" width="100%" />
</details>

---

## Architecture: Public App + Private `data/` Vault

FAINA keeps **open-source application code** and **your private financial database** in two completely decoupled Git repositories nested cleanly inside a single folder:

```mermaid
flowchart LR
    subgraph DeviceA["PC / Laptop (~/faina)"]
        A_APP["faina/ (Public App Repo)<br/>CLI · Server · Web UI · .agents/"]
        A_DATA["faina/data/ (Nested Private Repo)<br/>ledger.json · inbox/queue.json · audit_log.jsonl"]
    end

    subgraph GitHub["GitHub"]
        GH_PUB["Public App Repo<br/>clintestrellanes/faina"]
        GH_PRIV["Your Private Vault Repo<br/>&lt;you&gt;/faina-data (PRIVATE)"]
    end

    subgraph DeviceB["Android Termux (~/faina)"]
        B_APP["faina/ (Public App Repo)<br/>faina upgrade"]
        B_DATA["faina/data/ (Nested Private Repo)<br/>faina startup / faina update"]
    end

    GH_PUB -. "faina upgrade (git pull)" .-> A_APP
    GH_PUB -. "faina upgrade (git pull)" .-> B_APP
    A_DATA <== "2-Way Semantic Sync" ==> GH_PRIV
    B_DATA <== "2-Way Semantic Sync" ==> GH_PRIV
```

### Folder Structure on Disk

```text
~/faina/                                ← PUBLIC app repo (`data/` is gitignored & blocked by pre-commit)
├── faina.py                            ← Executable CLI (symlinked to `faina` in PATH)
├── setup.sh                            ← Cross-platform PC + Termux installer & interactive `gh` wizard
├── scripts/activate.sh                 ← Optional session bare commands (`startup`, `update`, `viewt`, `view`, `help`)
├── core/                               ← Pure Python 3 stdlib engine (store, inbox, audit, sync_engine, server, gh_wizard)
├── web/                                ← Dark editorial responsive HTML/CSS/JS dashboard
├── .githooks/pre-commit                ← Hard-blocks accidentally staging `data/` or secrets into public repo
├── .agents/                            ← Antigravity rules, skills (`digest-expense-list`, `financial-insights`, `sync-recovery`) & hooks
├── tests/                              ← Built-in `unittest` suite (CRUD, REST API, `gh` wizard, 2-device Git divergence)
│
└── data/                               ← YOUR PRIVATE Git repo (`<you>/faina-data`)
    ├── .git/                             Completely independent Git history
    ├── ledger.json                       Years, Months, Expenses, Custom Categories / Types / Payments
    ├── audit_log.jsonl                   Append-only CRDT audit trail
    └── inbox/
        └── queue.json                    Quick Expense List + pinned AI message
```

### How 2-Way Semantic Sync Prevents Conflicts

| Concurrent Offline Scenario | How `core/sync_engine.py` Resolves It | Data Loss? |
|---|---|---|
| PC adds Expense A; Phone adds Expense B | Both UUIDs merged cleanly into `ledger.json` | None |
| PC creates `2026-12`; Phone creates `2027-01` | Union of `years` & `months` maps | None |
| Both edit the same expense while offline | Newer UTC `updated_at` wins; **losing snapshot saved in `audit_log.jsonl` as `CONFLICT_RESOLVED`** | Zero |
| Phone deletes an expense at T2; PC still had T1 | Soft-delete tombstone (`deleted: true, updated_at: T2`) propagates deletion cleanly (restorable via `faina undo`) | Reversible |
| Phone saves Quick List (`inq_1`, `inq_2`); PC Antigravity digests & removes them while Phone adds `inq_3` offline | `inq_1`, `inq_2` + old AI message disappear from Phone too; offline `inq_3` is preserved; raw text logged under `INBOX_DIGEST` | Zero |
| Both devices append to `audit_log.jsonl` | CRDT set-union keyed by `event_id`, sorted chronologically | Conflict-free |
| Offline (no Wi-Fi / mobile data) | `git fetch` caught gracefully → continues locally; syncs cleanly on next `startup` / `update` | None |

---

## Prerequisites

| Platform | Required Packages | Install Command |
|---|---|---|
| **Arch Linux** | `python`, `git`, `github-cli` *(optional for `--gh`)* | `sudo pacman -S python git github-cli` |
| **Ubuntu / Debian** | `python3`, `git`, `gh` *(optional for `--gh`)* | `sudo apt install python3 git gh` |
| **macOS** | `python3`, `git`, `gh` *(optional for `--gh`)* | `brew install python git gh` |
| **Android (Termux)** | `python`, `git`, `gh` *(from F-Droid Termux)* | `pkg update -y && pkg install -y python git gh` |

> **Termux Tip:** Always clone into your Termux native home directory (`~/faina`, i.e., `/data/data/com.termux/files/home/faina`) — **not** `~/storage/shared` (`/sdcard`), because Android shared storage breaks symlinks and executable permissions.

---

## One-Command Setup

### Android Phone (Termux) — All-in-One Command
Installs Python, Git, and GitHub CLI (`gh`), clones FAINA into `~/faina`, signs you into GitHub, and **automatically creates or links your Private `faina-data` vault**:

```bash
pkg update -y && pkg install -y python git gh && git clone https://github.com/clintestrellanes/faina.git ~/faina && cd ~/faina && ./setup.sh --device phone --gh
```

### Linux / macOS / Other PC — All-in-One Command
Clones FAINA, symlinks `faina` into `~/.local/bin/faina`, and launches the guided `gh` private vault wizard (creates `faina-data` on your first device, or auto-clones & links it on any additional PC/laptop):

```bash
git clone https://github.com/clintestrellanes/faina.git ~/faina && cd ~/faina && ./setup.sh --gh
```

### Local-Only Quick Try (Zero GitHub Setup Required)
Works 100% offline immediately on a single device; you can enable multi-device sync anytime later via `faina connect-data --gh`:

```bash
git clone https://github.com/clintestrellanes/faina.git ~/faina && cd ~/faina && ./setup.sh --local-only
```

---

## Step-by-Step Setup Guide

### Step 1 — Set Up Your First Device (PC or Phone)
1. Run the one-command setup above (or clone and run `./setup.sh` interactively).
2. The built-in **`gh` Private Vault Wizard** walks you through:
   - Logging into GitHub via a 1-time 8-digit browser device code (`gh auth login --web --git-protocol https`) and wiring passwordless Git HTTPS (`gh auth setup-git`).
   - Auto-configuring `git user.name` and a privacy-safe `users.noreply.github.com` email if unset on your device.
   - Naming your private data repository (default: `faina-data`). FAINA **refuses to link any public repo** as your data vault so personal finances can never leak accidentally.
   - Creating the **Private** repo, linking it into `~/faina/data/`, and pushing your initial vault.
3. Verify everything is wired up:
   ```bash
   faina status    # shows both App Repo & Private Data Repo URLs + clone command for other devices
   faina view      # starts the local HTML dashboard at http://127.0.0.1:8765
   faina viewt     # opens the colored terminal budget tracker
   ```

### Step 2 — Connect a Second Device (Android Termux or Another PC)
You have two fast options:
- **Option A — Automatic via `gh`:** Run the Android Termux or PC one-command setup above, log into the same GitHub account, and enter your vault name (`faina-data`). FAINA detects that the private repo already exists and clones it straight into `data/`.
- **Option B — Copy-paste from `faina status`:** Run `faina status` on your first device and copy the printed **`Clone on another device:`** command directly onto your second device:
  ```bash
  git clone https://github.com/clintestrellanes/faina.git ~/faina && cd ~/faina && ./setup.sh --data-repo https://github.com/<you>/faina-data.git
  ```

### Step 3 — Optional Bare Commands (`startup`, `update`, `viewt`, `view`, `help`)
- **Per-session bare commands** (does not permanently shadow `/usr/bin/view` or Bash's `help`):
  ```bash
  source ~/faina/scripts/activate.sh
  # Now run: startup | update "msg" | upgrade | viewt | view | help | flog
  # Restore default shell anytime with: faina_deactivate
  ```
- **Permanent non-colliding shell aliases in `~/.bashrc`** (`startup`, `update`, `viewt`, `fview`, `fhelp`, `flog`):
  ```bash
  ./setup.sh --bare --local-only
  ```

---

## Daily Workflows

### 1. Phone Outside → Quick List + AI Context → Antigravity Digest
1. **Capture on Phone (works 100% offline):**
   - **Browser:** Run `faina view --no-sync` in Termux → open `http://127.0.0.1:8765` → **Quick List** → type an optional **Message / Context for AI** (e.g., *"Year 2026 — Dec weekend trip, all GCash"*) + paste your raw lines → click **Save to List →**.
   - **Terminal (3-second capture):**
     ```bash
     faina log "165 iced matcha + croissant" -m "Dec 11, 2026"
     faina inbox message "Year 2026 — Dec 11 errands, GCash unless noted"
     ```
2. **Push when online:** Click **↑ Update** in the dashboard sidebar or run `faina update "phone quick list"`.
3. **Digest with Antigravity (`agy` on PC or Termux):** Open `agy` inside `~/faina` and say:
   > *"Check and digest the list"*
4. Antigravity automatically syncs (`faina startup`), reads your Quick List + AI context/message (`faina inbox list --json`), inserts every structured 7-column expense (`faina add --actor agy-agent --source ai-digest`), **removes the digested list & pinned AI message** (`faina inbox digest-complete`), logs `INBOX_DIGEST`, and pushes back (`faina update`) so both your PC and phone immediately show the updated dashboard and an empty Quick List.

### 2. 100% Manual CRUD (Zero AI Needed)
- **Browser Dashboard (`faina view`):** Add, edit, soft-delete, and restore Expenses, Year/Month Sets, Custom Categories/Types/Payments, and Quick List items (including **Convert →** to manually convert a raw Quick List line into a structured expense).
- **Terminal CLI:**
  ```bash
  faina period add-month 2026-12 --budget 10000
  faina add --date 2026-12-11 --item "Ramen Dinner" --category "Food & Dining" --type Want --payment GCash --amount 495
  faina edit <short-id> --amount 510 --notes "added gyoza"
  faina delete <short-id>     # soft-delete tombstone (undo anytime with: faina undo <short-id>)
  faina update "logged dinner"
  ```

### 3. Google Sheets 7-Column CSV Round-Trip
FAINA natively matches the exact 7 spreadsheet columns:
`Date` | `Item / Description` | `Category` | `Type / Mode` | `Payment Method` | `Amount` | `Day of the Week`

```bash
faina import-csv ~/Downloads/expenses.csv          # auto-creates Year/Month sets & skips duplicates
faina export-csv december-2026.csv --month 2026-12 # exports clean 7-column CSV
```
*(Also available directly inside the **Expenses** tab via **Import CSV** and **Export CSV**.)*

### 4. Upgrading FAINA App Code (Safe for Private `data/`)
Pull new dashboard features, bug fixes, and CLI improvements on PC or Termux without touching a single file inside `data/`:
```bash
faina upgrade
```

---

## Antigravity Agent Skills & Hooks

Cloning FAINA automatically equips Antigravity (`agy`) with cross-device repo-relative rules, specialized skills, and lifecycle hooks:

| Component | Path | Purpose |
|---|---|---|
| **Workspace Rules** | [AGENTS.md](AGENTS.md) (`GEMINI.md` symlink) | Enforces repo-relative paths (PC + Termux), 7-column schema, and CLI-first mutations so audit logs and sync tombstones stay intact. |
| **Skill: Digest List** | [.agents/skills/digest-expense-list/SKILL.md](.agents/skills/digest-expense-list/SKILL.md) | Pulls `data/`, reads `ai_message` & per-item `context`, parses raw shorthand into structured expenses, clears the digested list, and pushes. |
| **Skill: Financial Insights** | [.agents/skills/financial-insights/SKILL.md](.agents/skills/financial-insights/SKILL.md) | Queries exact pre-aggregated metrics via `faina viewt --json` for budget burn rate, category trends, and weekday habits without math errors. |
| **Skill: Sync Recovery** | [.agents/skills/sync-recovery/SKILL.md](.agents/skills/sync-recovery/SKILL.md) | Inspects `data/audit_log.jsonl`, reviews `CONFLICT_RESOLVED` snapshots, and restores deleted expenses or sets. |
| **Hook: `SessionStart`** | [.agents/hooks/session_start.py](.agents/hooks/session_start.py) | Runs fast 2-way sync on `agy` launch and injects active month spend + pending Quick List count & pinned AI message. |
| **Hook: `PreToolUse`** | [.agents/hooks/protect_ledger.py](.agents/hooks/protect_ledger.py) | Prompts confirmation if an agent tries to hand-edit `data/ledger.json`, `queue.json`, or `audit_log.jsonl` instead of using `faina.py`. |
| **Hook: `PostToolUse`** | [.agents/hooks/validate_ledger.py](.agents/hooks/validate_ledger.py) | Verifies JSON/JSONL schema integrity after mutations. |

---

## Complete CLI Reference

Run `faina help` anytime for an on-screen cheat sheet.

### Sync, Vault & Dashboard

| Command | Description |
|---|---|
| `faina startup` | 2-way semantic pull/merge on private `data/` vault + quick spending & Quick List pulse |
| `faina update ["msg"]` | Validate, merge remote, commit, and push private `data/` vault to GitHub |
| `faina connect-data --gh [--repo name]` | Interactive `gh` wizard (login + create/link PRIVATE `data/` repo) |
| `faina connect-data <url>` | Manually connect or clone a private GitHub repo into `data/` |
| `faina upgrade` | Pull latest open-source FAINA app updates in outer repo (keeps `data/` untouched) |
| `faina view [--port 8765] [--no-sync] [--open]` | Sync `data/` and launch the local HTML CRUD dashboard |
| `faina status [--json]` | Show App & Data remote URLs, unsynced `data/` file alerts, totals, Quick List count, and clone command |
| `faina help` | Display categorized CLI command reference |

### Terminal Analytics (`viewt`)

| Command | Description |
|---|---|
| `faina viewt` | All-time totals + Years table + Months table + top categories + recent expenses |
| `faina viewt --overall` | Complete all-time summary across Years, Months, Categories, Types, Payments, and Days of the Week |
| `faina viewt --years` | Year-by-year comparison table with annual budgets |
| `faina viewt 2026` *(or `--year 2026`)* | Full breakdown of all months and totals in 2026 |
| `faina viewt 2026-12` *(or `--month 2026-12`)* | Detailed monthly tracker, budget bar, category/payment/weekday bars, and itemized 7-column table |
| `faina viewt 2026-12 -c Food -p GCash --day Fri --json` | Combine filters (`--category`, `--type`, `--payment`, `--day`, `--search`, `--limit`, `--json`) |

### Manual CRUD, Quick List, Audit & CSV

| Command | Description |
|---|---|
| `faina add [flags]` | Add expense via flags (`--date`, `--item`, `--category`, `--type`, `--payment`, `--amount`, `--notes`) or interactive prompts |
| `faina show <id>` | Inspect a single expense (supports short ID prefixes) and its audit history |
| `faina edit <id> [flags]` | Update fields via flags or interactive prompt (auto-recomputes `day_of_week` when date changes) |
| `faina delete <id>` / `faina undo <id>` | Soft-delete an expense (tombstone) or restore a deleted expense / period set (`--type year\|month`) |
| `faina period list\|add-year\|edit-year\|delete-year\|add-month\|edit-month\|delete-month` | Full CRUD for Year & Month sets and budget caps |
| `faina log "<text>" [-m "AI context"]` | 3-second offline capture into Quick Expense List (`data/inbox/queue.json`) |
| `faina inbox list\|add\|message\|edit\|delete\|clear\|digest-complete` | Full CRUD on pending Quick Expense List items & pinned AI message |
| `faina audit [--limit 25] [--action TYPE] [--actor WHO] [--search TEXT]` | Inspect immutable audit trail |
| `faina import-csv <file>` / `faina export-csv [out.csv]` | Google Sheets 7-column CSV import & export |

---

## Testing & Verification

Run the built-in zero-dependency test suite (covers Store/Inbox/Audit CRUD, CSV round-trip, HTTP REST API, `gh` onboarding wizard, 2-device concurrent offline Git divergence merges, and `faina upgrade` data isolation):

```bash
cd ~/faina
python3 -m unittest discover -s tests -v
```

---

## Troubleshooting & FAQ

- **Changes I made on PC don't show up on my phone yet?**
  Run `faina status` on PC — if it shows `! Unsynced changes in data/`, run `faina update "msg"` to push. Then on Termux run `faina startup` (or `faina view`, which auto-syncs first). Local read commands like `faina viewt` and `faina inbox list` stay fast and 100% offline unless you run `startup`.
- **`faina: command not found` after `./setup.sh` on Linux?**
  Ensure `~/.local/bin` is in your `$PATH`: add `export PATH="$HOME/.local/bin:$PATH"` to `~/.bashrc` or `~/.zshrc` and restart your shell.
- **Accidentally deleted an expense or month set?**
  Nothing is permanently wiped. Open the **Audit Log** tab in the dashboard and click **Restore →**, or run `faina audit --action EXPENSE_DELETE` followed by `faina undo <id>`.
- **Want to reset or switch your private `data/` repository?**
  Run `faina connect-data --gh` (or `faina connect-data <new-private-url>`). Your outer `faina/` app code remains untouched.

---

## License

MIT License — see [LICENSE](LICENSE).
