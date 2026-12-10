"""Responsive ANSI terminal renderer for FAINA (PC & Termux widths)."""

from __future__ import annotations

import os
import shutil
import sys
from typing import Any


def _use_color() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    return sys.stdout.isatty()


class Style:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    EMBER = "\033[38;5;202m"
    WHITE = "\033[97m"
    GRAY = "\033[90m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    RED = "\033[31m"
    CYAN = "\033[36m"


def paint(text: str, *codes: str) -> str:
    if not _use_color() or not codes:
        return text
    return "".join(codes) + text + Style.RESET


def term_width() -> int:
    return max(44, min(116, shutil.get_terminal_size((84, 24)).columns))


def fmt_money(amount: float | None, symbol: str = "₱") -> str:
    if amount is None:
        return "—"
    return f"{symbol}{float(amount):,.2f}"


def progress_bar(percent: float | None, width: int = 18) -> str:
    if percent is None:
        return paint("no budget set", Style.GRAY)
    clamped = max(0.0, min(100.0, percent))
    filled = int(round((clamped / 100.0) * width))
    bar = "█" * filled + "░" * (width - filled)
    color = Style.RED if percent > 100 else (Style.EMBER if percent >= 80 else Style.GREEN)
    return f"{paint(bar, color)} {paint(f'{percent:5.1f}%', Style.BOLD, color)}"


def rule(char: str = "─") -> str:
    return paint(char * term_width(), Style.GRAY)


def header(title: str, subtitle: str = "") -> str:
    w = term_width()
    lines = [
        paint("━" * w, Style.GRAY),
        f"{paint('FAINA', Style.BOLD, Style.EMBER)} {paint('·', Style.GRAY)} {paint(title, Style.BOLD)}",
    ]
    if subtitle:
        lines.append(paint(subtitle, Style.DIM))
    lines.append(paint("━" * w, Style.GRAY))
    return "\n".join(lines)


def _truncate(text: str, max_len: int) -> str:
    if max_len <= 1:
        return text[:max_len]
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def render_breakdown(title: str, rows: list[dict[str, Any]], symbol: str = "₱", max_rows: int = 8) -> str:
    if not rows:
        return f"{paint(title, Style.BOLD)}\n  {paint('No entries yet.', Style.GRAY)}"
    w = term_width()
    narrow = w < 68
    bar_w = 10 if narrow else 16
    label_w = 15 if narrow else 22
    lines = [paint(title, Style.BOLD)]
    for row in rows[:max_rows]:
        pct = float(row.get("percent", 0.0))
        filled = int(round((min(100.0, pct) / 100.0) * bar_w))
        bar = paint("█" * filled, Style.EMBER if filled > 0 else Style.GRAY) + paint("░" * (bar_w - filled), Style.GRAY)
        lbl = _truncate(str(row["label"]), label_w).ljust(label_w)
        amt = fmt_money(row["total"], symbol).rjust(12)
        cnt = paint(f"({row['count']})", Style.GRAY)
        lines.append(f"  {lbl} {bar} {amt} {pct:5.1f}% {cnt}")
    return "\n".join(lines)


def render_years_table(by_year: list[dict[str, Any]], symbol: str = "₱") -> str:
    lines = [paint("Years Summary", Style.BOLD)]
    if not by_year:
        lines.append(f"  {paint('No year sets yet. Create one with: faina period add-year 2026', Style.GRAY)}")
        return "\n".join(lines)

    w = term_width()
    if w < 68:
        for y in by_year:
            bud = f" / {fmt_money(y['annual_budget'], symbol)}" if y["annual_budget"] is not None else ""
            lines.append(
                f"  {paint(str(y['year']), Style.BOLD)}  {fmt_money(y['total'], symbol)}{paint(bud, Style.GRAY)}  ({y['count']} txns)"
            )
    else:
        lines.append(
            paint(f"  {'Year':<8} {'Txns':>6} {'Total Spent':>15} {'Annual Budget':>15} {'Status'}", Style.DIM)
        )
        lines.append("  " + paint("─" * (w - 4), Style.GRAY))
        for y in by_year:
            lines.append(
                f"  {paint(str(y['year']), Style.BOLD):<8} {y['count']:>6} {fmt_money(y['total'], symbol):>15} "
                f"{fmt_money(y['annual_budget'], symbol):>15}  {progress_bar(y['budget_percent'], 14)}"
            )
    return "\n".join(lines)


def render_months_table(by_month: list[dict[str, Any]], symbol: str = "₱") -> str:
    lines = [paint("Months Breakdown", Style.BOLD)]
    if not by_month:
        lines.append(f"  {paint('No month sets yet. Create one with: faina period add-month 2026-12 --budget 10000', Style.GRAY)}")
        return "\n".join(lines)

    w = term_width()
    if w < 72:
        for m in reversed(by_month):
            bud = f" / {fmt_money(m['budget_limit'], symbol)}" if m["budget_limit"] is not None else ""
            lines.append(
                f"  {paint(m['key'], Style.BOLD)} {m['label'][:3]}  {fmt_money(m['total'], symbol)}{paint(bud, Style.GRAY)} ({m['count']})"
            )
    else:
        lines.append(
            paint(f"  {'Month':<10} {'Label':<16} {'Txns':>5} {'Spent':>14} {'Budget':>14} {'Usage'}", Style.DIM)
        )
        lines.append("  " + paint("─" * (w - 4), Style.GRAY))
        for m in reversed(by_month):
            lines.append(
                f"  {paint(m['key'], Style.BOLD):<10} {m['label']:<16} {m['count']:>5} "
                f"{fmt_money(m['total'], symbol):>14} {fmt_money(m['budget_limit'], symbol):>14}  "
                f"{progress_bar(m['budget_percent'], 14)}"
            )
    return "\n".join(lines)


def render_expenses_table(expenses: list[dict[str, Any]], symbol: str = "₱", limit: int = 30) -> str:
    lines = [paint(f"Expenses ({len(expenses)} total" + (f", showing {min(limit, len(expenses))}" if len(expenses) > limit else "") + ")", Style.BOLD)]
    if not expenses:
        lines.append(f"  {paint('No matching expenses.', Style.GRAY)}")
        return "\n".join(lines)

    w = term_width()
    shown = expenses[:limit]
    if w < 90:
        # Compact 2-line mobile/Termux layout
        for e in shown:
            sid = e["id"].removeprefix("exp_")[:6]
            lines.append(
                f"  {paint(sid, Style.GRAY)} {paint(e['date'], Style.BOLD)} ({e['day_of_week'][:3]}) "
                f"{paint(fmt_money(e['amount'], symbol), Style.BOLD, Style.EMBER)} — {_truncate(e['item'], max(16, w - 34))}"
            )
            lines.append(
                f"         {paint(e['category'] + ' · ' + e['type_mode'] + ' · ' + e['payment_method'], Style.DIM)}"
            )
    else:
        lines.append(
            paint(
                f"  {'ID':<8} {'Date':<10} {'Day':<4} {'Item / Description':<24} {'Category':<16} {'Type':<9} {'Payment':<12} {'Amount':>12}",
                Style.DIM,
            )
        )
        lines.append("  " + paint("─" * (w - 4), Style.GRAY))
        for e in shown:
            sid = e["id"].removeprefix("exp_")[:6]
            lines.append(
                f"  {paint(sid, Style.GRAY):<8} {e['date']:<10} {e['day_of_week'][:3]:<4} "
                f"{_truncate(e['item'], 24):<24} {_truncate(e['category'], 16):<16} "
                f"{_truncate(e['type_mode'], 9):<9} {_truncate(e['payment_method'], 12):<12} "
                f"{paint(fmt_money(e['amount'], symbol).rjust(12), Style.BOLD)}"
            )
    return "\n".join(lines)


def render_summary_block(summary: dict[str, Any], title: str) -> str:
    sym = summary.get("currency_symbol", "₱")
    parts = [header(title)]
    parts.append(
        f"  Total: {paint(fmt_money(summary['total_amount'], sym), Style.BOLD, Style.EMBER)}   "
        f"Txns: {paint(str(summary['count']), Style.BOLD)}   "
        f"Avg/Txn: {fmt_money(summary['average_per_transaction'], sym)}   "
        f"Avg/Active Day: {fmt_money(summary['average_per_day'], sym)}"
    )
    if summary.get("income_total", 0) > 0:
        parts.append(
            f"  Expenses Only: {fmt_money(summary['expense_only_total'], sym)}   "
            f"Income Entries: {paint(fmt_money(summary['income_total'], sym), Style.GREEN)}"
        )
    if summary.get("budget_limit") is not None:
        rem = summary["budget_remaining"]
        rem_color = Style.RED if rem is not None and rem < 0 else Style.GREEN
        parts.append(
            f"  Budget: {fmt_money(summary['budget_limit'], sym)}   "
            f"Remaining: {paint(fmt_money(rem, sym), Style.BOLD, rem_color)}   "
            f"{progress_bar(summary['budget_percent'], 16)}"
        )
    if summary.get("top_category"):
        tc = summary["top_category"]
        parts.append(
            f"  Top Category: {paint(tc['label'], Style.BOLD)} ({fmt_money(tc['total'], sym)} · {tc['percent']}%)"
        )
    return "\n".join(parts)


def render_help_manual() -> str:
    lines = [
        header("FAINA - fAInancial Tracker", "Zero-dependency AI-assisted financial tracker (PC + Termux + GitHub)"),
        "",
        paint("SYNC, VAULT & DASHBOARD", Style.BOLD, Style.EMBER),
        "  faina startup                   2-way semantic pull/merge on private data/ vault",
        "  faina update [\"commit msg\"]     Merge, commit & push private data/ vault to GitHub",
        "  faina connect-data --gh         Automatic GitHub CLI wizard (login + create/link PRIVATE data repo)",
        "  faina connect-data <url>        Manually connect or clone a private GitHub repo into data/",
        "  faina upgrade                   Pull latest open-source FAINA app updates (keeps data/ safe)",
        "  faina view [--port 8765]        Sync data/ vault & launch localhost HTML dashboard",
        "  faina viewt [scope] [filters]   View budget tracker right in your terminal",
        "  faina status                    Device, Data Vault sync, App version & Quick List status",
        "",
        paint("TERMINAL VIEW EXAMPLES (viewt)", Style.BOLD, Style.EMBER),
        "  faina viewt                     Overall + active year months + recent expenses",
        "  faina viewt --overall           All-time summary, categories, payment, weekdays",
        "  faina viewt --years             Year-by-year comparison table",
        "  faina viewt --year 2026         All months & totals for 2026 (or: faina viewt 2026)",
        "  faina viewt --month 2026-12     Full month detail + 7-col table (or: faina viewt 2026-12)",
        "  faina viewt -m 2026-12 --category Food --payment GCash --day Friday",
        "",
        paint("MANUAL EXPENSE CRUD", Style.BOLD, Style.EMBER),
        "  faina add [flags]               Add expense (flags or interactive prompt)",
        "  faina show <id>                 Inspect a single expense & its audit history",
        "  faina edit <id> [flags]         Update any field (flags or interactive prompt)",
        "  faina delete <id>               Soft-delete expense (sync-safe tombstone)",
        "  faina undo <id>                 Restore a soft-deleted expense or period set",
        "",
        paint("YEAR & MONTH SETS CRUD (period)", Style.BOLD, Style.EMBER),
        "  faina period list [--year YYYY] List all Year & Month sets with budgets",
        "  faina period add-year 2027 [--budget 120000]",
        "  faina period edit-year 2027 --budget 150000 --notes \"...\"",
        "  faina period delete-year 2027",
        "  faina period add-month 2026-12 --budget 10000",
        "  faina period edit-month 2026-12 --budget 12000",
        "  faina period delete-month 2026-12",
        "",
        paint("QUICK EXPENSE LIST / AI DIGEST QUEUE (inbox)", Style.BOLD, Style.EMBER),
        "  faina log \"145 jollibee\" -m \"Oct 2025\"  Quick offline capture + optional AI context",
        "  faina inbox list                        View pending items & pinned AI message",
        "  faina inbox add [\"lines\"] -m \"context\"  Add single/multi-line raw list + AI context",
        "  faina inbox message \"Year 2025 list\"    Set/update pinned AI message (--clear to remove)",
        "  faina inbox edit <id> \"text\" -m \"ctx\"   Edit a saved raw item and/or its AI context",
        "  faina inbox delete <id>                 Remove one pending item",
        "  faina inbox clear                       Clear all pending items & AI message",
        "",
        paint("AUDIT LOG & GOOGLE SHEETS CSV", Style.BOLD, Style.EMBER),
        "  faina audit [--limit 25] [--action EXPENSE_UPDATE] [--search text]",
        "  faina import-csv expenses.csv   Import 7-column Google Sheets CSV",
        "  faina export-csv [out.csv]      Export ledger back to Google Sheets CSV",
        "  faina help                      Show this command reference",
        "",
        paint("TIP (Bare Commands):", Style.BOLD),
        "  Run `source ./scripts/activate.sh` inside the repo to use bare `startup`, `update`,",
        "  `viewt`, `view`, `help`, and `flog` directly in your current shell session.",
    ]
    return "\n".join(lines)
