#!/usr/bin/env python3
"""FAINA — fAInancial Tracker CLI entrypoint."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# Ensure repo root is importable even when invoked via symlink from ~/.local/bin/faina
REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.audit import read_audit_entries
from core.config import get_device_config, get_paths, local_today_iso
from core.gh_wizard import run_gh_data_wizard
from core.inbox import InboxStore
from core.models import parse_month_key
from core.store import LedgerStore
from core.sync_engine import connect_data_repo, get_app_status, get_sync_status, sync_startup, sync_update, upgrade_app
from core.terminal_ui import (
    Style,
    fmt_money,
    header,
    paint,
    progress_bar,
    render_breakdown,
    render_expenses_table,
    render_help_manual,
    render_months_table,
    render_summary_block,
    render_years_table,
)


def _prompt(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    val = input(f"  {label}{suffix}: ").strip()
    return val if val else default


def _prompt_choice(label: str, options: list[str], default: str = "") -> str:
    if options:
        numbered = ", ".join(f"{i+1}:{opt}" for i, opt in enumerate(options))
        print(paint(f"  Options: {numbered}", Style.GRAY))
    raw = _prompt(f"{label} (number or custom text)", default)
    if raw.isdigit():
        idx = int(raw) - 1
        if 0 <= idx < len(options):
            return options[idx]
    return raw


def cmd_help(_args: argparse.Namespace) -> int:
    print(render_help_manual())
    return 0


def cmd_startup(args: argparse.Namespace) -> int:
    store = LedgerStore()
    inbox = InboxStore()
    store.ensure_initialized()
    inbox.ensure_initialized()

    res = sync_startup(timeout=args.timeout)
    today = local_today_iso()
    active_month = today[:7]
    summary = store.summarize(month_key=active_month)
    pending = inbox.list_active_items()
    dev = get_device_config().get("device_id", "unknown")

    if args.json:
        print(
            json.dumps(
                {
                    "sync": res,
                    "device": dev,
                    "active_month": active_month,
                    "month_total": summary["total_amount"],
                    "month_budget": summary["budget_limit"],
                    "pending_inbox_count": len(pending),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0 if res.get("ok") else 1

    print(header("Startup Sync", f"Device: {dev}"))
    status_color = Style.GREEN if res.get("ok") and not res.get("offline") else (Style.YELLOW if res.get("offline") else Style.RED)
    print(f"  Sync: {paint(res.get('message', ''), Style.BOLD, status_color)}")
    sym = summary.get("currency_symbol", "₱")
    print(
        f"  {active_month} Spend: {paint(fmt_money(summary['total_amount'], sym), Style.BOLD, Style.EMBER)} "
        f"({summary['count']} txns)  {progress_bar(summary['budget_percent'], 14)}"
    )
    if pending:
        print(
            f"  Quick Expense List: {paint(f'{len(pending)} pending item(s)', Style.BOLD, Style.EMBER)} "
            f"(run `faina inbox list` or ask Antigravity to digest)"
        )
    else:
        print(f"  Quick Expense List: {paint('0 pending items', Style.GRAY)}")
    return 0 if res.get("ok") else 1


def cmd_update(args: argparse.Namespace) -> int:
    store = LedgerStore()
    inbox = InboxStore()
    store.ensure_initialized()
    inbox.ensure_initialized()

    msg = args.message
    if not msg and args.words:
        msg = " ".join(args.words).strip()

    res = sync_update(commit_message=msg or None, timeout=args.timeout)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("ok") else 1

    color = Style.GREEN if res.get("ok") and not res.get("offline") else (Style.YELLOW if res.get("offline") else Style.RED)
    print(f"{paint('FAINA update:', Style.BOLD, Style.EMBER)} {paint(res.get('message', ''), color)}")
    return 0 if res.get("ok") else 1


def cmd_status(args: argparse.Namespace) -> int:
    store = LedgerStore()
    inbox = InboxStore()
    store.ensure_initialized()
    inbox.ensure_initialized()

    sync_info = get_sync_status()
    app_info = get_app_status()
    pending = inbox.list_active_items()
    today = local_today_iso()
    active_month = today[:7]
    month_sum = store.summarize(month_key=active_month)
    all_sum = store.summarize()
    dev = get_device_config()

    payload = {
        "device": dev,
        "data_git": sync_info,
        "app_git": app_info,
        "pending_inbox_count": len(pending),
        "active_month": active_month,
        "active_month_total": month_sum["total_amount"],
        "active_month_budget": month_sum["budget_limit"],
        "overall_total": all_sum["total_amount"],
        "overall_count": all_sum["count"],
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    sym = all_sum.get("currency_symbol", "₱")
    print(header("Status", f"Device: {dev['device_id']} ({dev['platform']})"))
    app_url = app_info.get("remote_url") or ""
    data_url = sync_info.get("remote_url") or ""
    data_git_str = (
        f"branch={sync_info['branch']} · dirty={sync_info['dirty']} · "
        f"ahead={sync_info['ahead']} · behind={sync_info['behind']}"
        if sync_info["is_git_repo"]
        else "not initialized"
    )
    app_git_str = (
        f"branch={app_info['branch']} @ {app_info['commit'] or '?'} · dirty={app_info['dirty']}"
        if app_info["is_git_repo"]
        else "not a git repo"
    )
    print(f"  App Repo:     {app_git_str}")
    print(f"  App Remote:   {paint(app_url, Style.CYAN) if app_url else paint('not configured', Style.GRAY)}")
    print(f"  Data Vault:   {data_git_str}")
    print(
        f"  Data Remote:  "
        + (
            paint(data_url, Style.CYAN)
            if data_url
            else paint("local only (connect via: faina connect-data --gh)", Style.GRAY)
        )
    )
    print(f"  Overall:      {paint(fmt_money(all_sum['total_amount'], sym), Style.BOLD)} ({all_sum['count']} expenses)")
    print(f"  {active_month}:      {paint(fmt_money(month_sum['total_amount'], sym), Style.BOLD, Style.EMBER)} ({month_sum['count']} expenses)")
    print(f"  Quick List:   {paint(str(len(pending)), Style.BOLD, Style.EMBER if pending else Style.GRAY)} pending item(s)")

    # Clear, unmistakable sync change alert
    changed = sync_info.get("changed_files") or []
    ahead = int(sync_info.get("ahead") or 0)
    behind = int(sync_info.get("behind") or 0)
    print()
    if changed or ahead > 0:
        print(f"  {paint('! Unsynced changes in data/ — ready to push:', Style.BOLD, Style.YELLOW)}")
        if changed:
            print(f"    Changed:    {paint(', '.join(changed), Style.WHITE)}")
        if ahead > 0:
            print(f"    Unpushed:   {paint(f'{ahead} local commit(s) ahead of origin', Style.WHITE)}")
        print(f"    Action:     {paint('faina update \"your commit message\"', Style.BOLD, Style.EMBER)}")
    elif behind > 0:
        print(f"  {paint(f'! Remote data/ has {behind} newer commit(s).', Style.BOLD, Style.YELLOW)}")
        print(f"    Action:     {paint('faina startup', Style.BOLD, Style.EMBER)}")
    elif data_url:
        print(f"  {paint('✓ No pending data changes (clean & synced with GitHub).', Style.GREEN)}")
    else:
        print(f"  {paint('✓ No pending data changes (local-only vault).', Style.GREEN)}")

    if app_url:
        clone_cmd = (
            f"git clone {app_url} ~/faina && cd ~/faina && ./setup.sh --data-repo {data_url}"
            if data_url
            else f"git clone {app_url} ~/faina && cd ~/faina && ./setup.sh --gh"
        )
        print()
        print(f"  {paint('Clone on another device:', Style.BOLD)}")
        print(f"    {paint(clone_cmd, Style.DIM)}")
    return 0


def cmd_connect_data(args: argparse.Namespace) -> int:
    if args.gh or not args.url:
        if not args.gh and not args.url:
            print(paint("Specify a private repo URL or pass --gh for automatic GitHub CLI setup.", Style.RED))
            return 1
        res = run_gh_data_wizard(repo_name=args.repo)
    else:
        res = connect_data_repo(args.url, timeout=args.timeout)

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("ok") else 1
    color = Style.GREEN if res.get("ok") else Style.RED
    print(f"{paint('FAINA data vault:', Style.BOLD, Style.EMBER)} {paint(res.get('message', ''), color)}")
    return 0 if res.get("ok") else 1


def cmd_upgrade(args: argparse.Namespace) -> int:
    res = upgrade_app(timeout=args.timeout)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("ok") else 1
    color = Style.GREEN if res.get("ok") else Style.YELLOW
    print(f"{paint('FAINA upgrade:', Style.BOLD, Style.EMBER)} {paint(res.get('message', ''), color)}")
    return 0 if res.get("ok") else 1


def cmd_viewt(args: argparse.Namespace) -> int:
    store = LedgerStore()
    store.ensure_initialized()

    year = args.year
    month_key = args.month

    # Support shorthand positional scope: `faina viewt 2026` or `faina viewt 2026-12`
    if args.scope:
        s = args.scope.strip().lower()
        if s in ("all", "overall"):
            args.overall = True
        elif s == "years":
            args.years = True
        elif re.match(r"^\d{4}$", s):
            year = int(s)
        elif re.match(r"^\d{4}-\d{1,2}$", s):
            _, _, month_key = parse_month_key(s)
        else:
            print(paint(f"Unknown viewt scope '{args.scope}'. Use YYYY, YYYY-MM, 'years', or 'overall'.", Style.RED))
            return 1

    if month_key:
        y_m, _, month_key = parse_month_key(month_key)
        year = y_m

    filters = dict(
        category=args.category,
        type_mode=args.type_mode,
        payment_method=args.payment,
        day_of_week=args.day,
        search=args.search,
    )

    summary = store.summarize(year=year, month_key=month_key, **filters)
    expenses = store.list_expenses(year=year, month_key=month_key, **filters)

    if args.json:
        print(json.dumps({"summary": summary, "expenses": expenses}, indent=2, ensure_ascii=False))
        return 0

    sym = summary.get("currency_symbol", "₱")

    if args.years:
        print(render_summary_block(summary, "All Years Overview"))
        print()
        print(render_years_table(summary["by_year"], sym))
        return 0

    if month_key:
        print(render_summary_block(summary, f"Month Tracker — {month_key}"))
        print()
        print(render_breakdown("By Category", summary["by_category"], sym))
        print()
        print(render_breakdown("By Type / Mode", summary["by_type_mode"], sym))
        print()
        print(render_breakdown("By Payment Method", summary["by_payment_method"], sym))
        print()
        print(render_breakdown("By Day of the Week", summary["by_day_of_week"], sym, max_rows=7))
        print()
        print(render_expenses_table(expenses, sym, limit=args.limit))
        return 0

    if year is not None:
        print(render_summary_block(summary, f"Year Tracker — {year}"))
        print()
        print(render_months_table(summary["by_month"], sym))
        print()
        print(render_breakdown("By Category", summary["by_category"], sym))
        print()
        print(render_breakdown("By Payment Method", summary["by_payment_method"], sym))
        print()
        print(render_expenses_table(expenses, sym, limit=args.limit))
        return 0

    if args.overall:
        print(render_summary_block(summary, "Overall Financial Summary (All-Time)"))
        print()
        print(render_years_table(summary["by_year"], sym))
        print()
        print(render_months_table(summary["by_month"], sym))
        print()
        print(render_breakdown("By Category", summary["by_category"], sym))
        print()
        print(render_breakdown("By Type / Mode", summary["by_type_mode"], sym))
        print()
        print(render_breakdown("By Payment Method", summary["by_payment_method"], sym))
        print()
        print(render_breakdown("By Day of the Week", summary["by_day_of_week"], sym, max_rows=7))
        return 0

    # Default dashboard overview: Overall + Years + Months + Recent Expenses
    print(render_summary_block(summary, "Budget Overview (All-Time)"))
    print()
    print(render_years_table(summary["by_year"], sym))
    print()
    print(render_months_table(summary["by_month"], sym))
    print()
    print(render_breakdown("Top Categories", summary["by_category"], sym, max_rows=6))
    print()
    print(render_expenses_table(expenses, sym, limit=args.limit))
    return 0


def cmd_view(args: argparse.Namespace) -> int:
    from core.server import run_server

    store = LedgerStore()
    inbox = InboxStore()
    store.ensure_initialized()
    inbox.ensure_initialized()

    if not args.no_sync:
        res = sync_startup(timeout=args.timeout)
        color = Style.GREEN if res.get("ok") and not res.get("offline") else Style.YELLOW
        print(f"{paint('FAINA sync:', Style.BOLD, Style.EMBER)} {paint(res.get('message', ''), color)}")

    port = args.port or int(get_device_config().get("default_port", 8765))
    run_server(host=args.host, port=port, open_browser=args.open)
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    store = LedgerStore()
    data = store.ensure_initialized()
    meta = data["metadata"]

    interactive = args.item is None or args.amount is None
    if interactive:
        print(header("Add Expense (Manual)"))
        date_val = args.date or _prompt("Date (YYYY-MM-DD)", local_today_iso())
        item_val = args.item or _prompt("Item / Description")
        amount_val = args.amount if args.amount is not None else _prompt("Amount")
        cat_val = args.category or _prompt_choice("Category", meta["categories"], meta["categories"][0] if meta["categories"] else "Miscellaneous")
        type_val = args.type_mode or _prompt_choice("Type / Mode", meta["types_modes"], meta["types_modes"][0] if meta["types_modes"] else "Need")
        pay_val = args.payment or _prompt_choice("Payment Method", meta["payment_methods"], meta["payment_methods"][0] if meta["payment_methods"] else "Cash")
        notes_val = args.notes if args.notes is not None else _prompt("Notes (optional)", "")
    else:
        date_val = args.date or local_today_iso()
        item_val = args.item
        amount_val = args.amount
        cat_val = args.category or "Miscellaneous"
        type_val = args.type_mode or "Need"
        pay_val = args.payment or "Cash"
        notes_val = args.notes or ""

    rec = store.create_expense(
        date=date_val,
        item=item_val,
        category=cat_val,
        type_mode=type_val,
        payment_method=pay_val,
        amount=amount_val,
        notes=notes_val,
        source=args.source,
        actor=args.actor,
    )
    if args.json:
        print(json.dumps(rec, indent=2, ensure_ascii=False))
        return 0

    sym = data.get("currency_symbol", "₱")
    print(
        f"{paint('✓ Added', Style.BOLD, Style.GREEN)} {paint(rec['id'], Style.GRAY)}  "
        f"{rec['date']} ({rec['day_of_week']})  {paint(fmt_money(rec['amount'], sym), Style.BOLD, Style.EMBER)} — "
        f"{rec['item']} [{rec['category']} · {rec['type_mode']} · {rec['payment_method']}]"
    )
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    store = LedgerStore()
    rec = store.get_expense(args.id, include_deleted=True)
    history = read_audit_entries(target_id=rec["id"], limit=15)
    if args.json:
        print(json.dumps({"expense": rec, "audit": history}, indent=2, ensure_ascii=False))
        return 0

    print(header(f"Expense {rec['id']}", "DELETED (tombstone)" if rec.get("deleted") else "Active record"))
    for k in ("date", "day_of_week", "item", "category", "type_mode", "payment_method", "amount", "notes", "source", "device", "created_at", "updated_at"):
        val = fmt_money(rec[k]) if k == "amount" else rec.get(k, "")
        print(f"  {paint(k + ':', Style.DIM):<22} {val}")
    if history:
        print()
        print(paint("Audit History:", Style.BOLD))
        for evt in history:
            print(f"  {paint(evt['timestamp'][:19], Style.GRAY)} [{evt['action']}] ({evt['actor']}@{evt['device']}) {evt['summary']}")
    return 0


def cmd_edit(args: argparse.Namespace) -> int:
    store = LedgerStore()
    data = store.ensure_initialized()
    meta = data["metadata"]
    current = store.get_expense(args.id, include_deleted=False)

    patch: dict[str, Any] = {}
    for field, arg_val in (
        ("date", args.date),
        ("item", args.item),
        ("category", args.category),
        ("type_mode", args.type_mode),
        ("payment_method", args.payment),
        ("amount", args.amount),
        ("notes", args.notes),
    ):
        if arg_val is not None:
            patch[field] = arg_val

    if not patch:
        print(header(f"Edit Expense {current['id']}", "Press Enter to keep current value"))
        patch["date"] = _prompt("Date (YYYY-MM-DD)", current["date"])
        patch["item"] = _prompt("Item / Description", current["item"])
        patch["amount"] = _prompt("Amount", str(current["amount"]))
        patch["category"] = _prompt_choice("Category", meta["categories"], current["category"])
        patch["type_mode"] = _prompt_choice("Type / Mode", meta["types_modes"], current["type_mode"])
        patch["payment_method"] = _prompt_choice("Payment Method", meta["payment_methods"], current["payment_method"])
        patch["notes"] = _prompt("Notes", current.get("notes", ""))

    updated = store.update_expense(current["id"], patch, actor=args.actor)
    if args.json:
        print(json.dumps(updated, indent=2, ensure_ascii=False))
        return 0
    print(
        f"{paint('✓ Updated', Style.BOLD, Style.GREEN)} {updated['id']}  "
        f"{updated['date']} ({updated['day_of_week']})  {fmt_money(updated['amount'])} — {updated['item']}"
    )
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    store = LedgerStore()
    rec = store.delete_expense(args.id, actor=args.actor)
    if args.json:
        print(json.dumps(rec, indent=2, ensure_ascii=False))
        return 0
    print(f"{paint('✓ Deleted', Style.BOLD, Style.YELLOW)} {rec['id']} — {rec['item']} ({fmt_money(rec['amount'])})")
    print(paint(f"  Undo anytime with: faina undo {rec['id']}", Style.GRAY))
    return 0


def cmd_undo(args: argparse.Namespace) -> int:
    store = LedgerStore()
    if args.target_type == "year":
        rec = store.restore_year(args.id, actor=args.actor)
        label = f"year {rec['year']}"
    elif args.target_type == "month":
        rec = store.restore_month(args.id, actor=args.actor)
        label = f"month {rec['key']}"
    else:
        rec = store.restore_expense(args.id, actor=args.actor)
        label = f"expense {rec['id']} ({rec['item']})"

    if args.json:
        print(json.dumps(rec, indent=2, ensure_ascii=False))
        return 0
    print(f"{paint('✓ Restored', Style.BOLD, Style.GREEN)} {label}")
    return 0


def cmd_period(args: argparse.Namespace) -> int:
    store = LedgerStore()
    store.ensure_initialized()

    action = args.period_cmd
    if action == "list":
        summary = store.summarize(year=args.year)
        if args.json:
            print(json.dumps({"years": summary["by_year"], "months": summary["by_month"]}, indent=2, ensure_ascii=False))
            return 0
        sym = summary.get("currency_symbol", "₱")
        print(header("Period Sets (Years & Months)"))
        print(render_years_table(summary["by_year"], sym))
        print()
        print(render_months_table(summary["by_month"], sym))
        return 0

    if action == "add-year":
        rec = store.create_year(args.year, annual_budget=args.budget, notes=args.notes or "", actor=args.actor)
        print(json.dumps(rec, indent=2) if args.json else f"{paint('✓ Created year set', Style.GREEN)} {rec['year']}")
        return 0
    if action == "edit-year":
        rec = store.update_year(
            args.year,
            annual_budget=args.budget if args.budget is not None else "__UNSET__",
            notes=args.notes,
            actor=args.actor,
        )
        print(json.dumps(rec, indent=2) if args.json else f"{paint('✓ Updated year set', Style.GREEN)} {rec['year']}")
        return 0
    if action == "delete-year":
        rec = store.delete_year(args.year, actor=args.actor)
        print(json.dumps(rec, indent=2) if args.json else f"{paint('✓ Deleted year set', Style.YELLOW)} {rec['year']}")
        return 0
    if action == "restore-year":
        rec = store.restore_year(args.year, actor=args.actor)
        print(json.dumps(rec, indent=2) if args.json else f"{paint('✓ Restored year set', Style.GREEN)} {rec['year']}")
        return 0

    if action == "add-month":
        y, m, _ = parse_month_key(args.month_key)
        rec = store.create_month(y, m, budget_limit=args.budget, notes=args.notes or "", actor=args.actor)
        print(json.dumps(rec, indent=2) if args.json else f"{paint('✓ Created month set', Style.GREEN)} {rec['label']} ({rec['key']})")
        return 0
    if action == "edit-month":
        rec = store.update_month(
            args.month_key,
            budget_limit=args.budget if args.budget is not None else "__UNSET__",
            notes=args.notes,
            actor=args.actor,
        )
        print(json.dumps(rec, indent=2) if args.json else f"{paint('✓ Updated month set', Style.GREEN)} {rec['label']} ({rec['key']})")
        return 0
    if action == "delete-month":
        rec = store.delete_month(args.month_key, actor=args.actor)
        print(json.dumps(rec, indent=2) if args.json else f"{paint('✓ Deleted month set', Style.YELLOW)} {rec['label']} ({rec['key']})")
        return 0
    if action == "restore-month":
        rec = store.restore_month(args.month_key, actor=args.actor)
        print(json.dumps(rec, indent=2) if args.json else f"{paint('✓ Restored month set', Style.GREEN)} {rec['label']} ({rec['key']})")
        return 0

    return 1


def cmd_log(args: argparse.Namespace) -> int:
    inbox = InboxStore()
    raw = " ".join(args.text).strip()
    if not raw:
        print("Enter raw expense lines (Ctrl-D when finished):")
        raw = sys.stdin.read().strip()
    created = inbox.add_items(raw, context=args.msg or "", split_lines=not args.no_split, actor=args.actor)
    if args.json:
        print(json.dumps(created, indent=2, ensure_ascii=False))
        return 0
    print(f"{paint('✓ Saved', Style.BOLD, Style.GREEN)} {len(created)} item(s) to Quick Expense List:")
    for item in created:
        ctx_tag = f"  {paint('[AI: ' + item['context'] + ']', Style.CYAN)}" if item.get("context") else ""
        print(f"  {paint(item['id'], Style.GRAY)}  {item['text']}{ctx_tag}")
    return 0


def cmd_inbox(args: argparse.Namespace) -> int:
    inbox = InboxStore()
    inbox.ensure_initialized()
    sub = args.inbox_cmd

    if sub == "list":
        items = inbox.list_active_items()
        ai_msg = inbox.get_ai_message()
        if args.json:
            print(json.dumps({"count": len(items), "ai_message": ai_msg["text"], "items": items}, indent=2, ensure_ascii=False))
            return 0
        print(header("Quick Expense List (Pending AI Digest)", f"{len(items)} pending item(s)"))
        if ai_msg["text"]:
            print(f"  {paint('AI MESSAGE:', Style.BOLD, Style.CYAN)} {ai_msg['text']}")
            print()
        if not items:
            print(f"  {paint('Empty! Add items via `faina log \"...\"` or the HTML dashboard.', Style.GRAY)}")
            return 0
        for item in items:
            sid = item["id"].removeprefix("inq_")[:8] if item["id"].startswith("inq_") else item["id"]
            ts = item.get("created_at", "")[:16].replace("T", " ")
            dev_tag = item.get("device", "?")
            print(f"  {paint(sid, Style.BOLD, Style.EMBER)}  {item['text']}  {paint(f'[{dev_tag} {ts}]', Style.GRAY)}")
            if item.get("context"):
                print(f"            {paint('AI context: ' + item['context'], Style.CYAN)}")
        return 0

    if sub == "add":
        if args.file:
            raw = Path(args.file).read_text(encoding="utf-8")
        elif args.text:
            raw = " ".join(args.text)
        else:
            print("Paste raw expense lines (Ctrl-D when finished):")
            raw = sys.stdin.read()
        created = inbox.add_items(raw, context=args.msg or "", split_lines=not args.no_split, actor=args.actor)
        if args.json:
            print(json.dumps(created, indent=2, ensure_ascii=False))
            return 0
        print(f"{paint('✓ Added', Style.GREEN)} {len(created)} pending item(s) to Quick Expense List.")
        return 0

    if sub == "message":
        msg_text = "" if args.clear else " ".join(args.text).strip()
        rec = inbox.set_ai_message(msg_text, actor=args.actor)
        if args.json:
            print(json.dumps(rec, indent=2, ensure_ascii=False))
            return 0
        if rec["text"]:
            print(f"{paint('✓ Saved AI list message:', Style.GREEN)} {rec['text']}")
        else:
            print(f"{paint('✓ Cleared AI list message.', Style.YELLOW)}")
        return 0

    if sub == "edit":
        rec = inbox.update_item(args.id, " ".join(args.text), context=args.msg, actor=args.actor)
        print(json.dumps(rec, indent=2) if args.json else f"{paint('✓ Updated', Style.GREEN)} {rec['id']}: {rec['text']}")
        return 0

    if sub == "delete":
        rec = inbox.delete_item(args.id, actor=args.actor)
        print(json.dumps(rec, indent=2) if args.json else f"{paint('✓ Removed', Style.YELLOW)} {rec['id']}: {rec['text']}")
        return 0

    if sub == "clear":
        res = inbox.clear_all(actor=args.actor)
        print(json.dumps(res, indent=2) if args.json else f"{paint('✓ Cleared', Style.YELLOW)} {res['cleared_items']} item(s) and {res['cleared_txt_files']} .txt file(s).")
        return 0

    if sub == "digest-complete":
        res = inbox.mark_digested(
            item_ids=args.ids,
            expense_ids=args.expense_ids,
            all_active=args.all,
            clear_txt_files=not args.keep_txt,
            actor=args.actor,
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        total = res["digested_queue_count"] + res["digested_txt_count"]
        print(f"{paint('✓ Digested & removed', Style.BOLD, Style.GREEN)} {total} pending item(s) -> {len(res['expense_ids'])} expense(s).")
        return 0

    return 1


def cmd_audit(args: argparse.Namespace) -> int:
    entries = read_audit_entries(
        limit=args.limit,
        action=args.action,
        actor=args.actor,
        target_id=args.target,
        search=args.search,
    )
    if args.json:
        print(json.dumps(entries, indent=2, ensure_ascii=False))
        return 0
    print(header("Audit Log", f"Showing {len(entries)} event(s)"))
    if not entries:
        print(f"  {paint('No audit events recorded yet.', Style.GRAY)}")
        return 0
    for e in entries:
        ts = e["timestamp"][:19].replace("T", " ")
        act = paint(f"{e['action']:<18}", Style.BOLD, Style.EMBER if "DELETE" in e["action"] or "CONFLICT" in e["action"] else Style.CYAN)
        who = paint(f"{e['actor']}@{e['device']}", Style.GRAY)
        print(f"  {paint(ts, Style.DIM)} {act} {e['summary']}  {who}")
    return 0


def cmd_import_csv(args: argparse.Namespace) -> int:
    store = LedgerStore()
    res = store.import_csv(args.file, skip_duplicates=not args.allow_duplicates, actor=args.actor)
    if args.json:
        print(json.dumps({k: v for k, v in res.items() if k != "records"}, indent=2, ensure_ascii=False))
        return 0
    print(f"{paint('✓ Imported', Style.GREEN)} {res['imported']} expense(s) (skipped {res['skipped']} duplicates, {len(res['errors'])} errors).")
    for err in res["errors"][:10]:
        print(paint(f"  ! {err}", Style.RED))
    return 0


def cmd_export_csv(args: argparse.Namespace) -> int:
    store = LedgerStore()
    csv_text = store.export_csv(args.output, year=args.year, month_key=args.month)
    if args.output:
        print(f"{paint('✓ Exported', Style.GREEN)} CSV to {args.output}")
    else:
        print(csv_text, end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="faina",
        description="FAINA — fAInancial Tracker CLI",
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="store_true", dest="show_help")
    sub = parser.add_subparsers(dest="command")

    # help
    p_help = sub.add_parser("help", add_help=False)
    p_help.set_defaults(func=cmd_help)

    # startup
    p_start = sub.add_parser("startup")
    p_start.add_argument("--timeout", type=int, default=12)
    p_start.add_argument("--json", action="store_true")
    p_start.set_defaults(func=cmd_startup)

    # update
    p_upd = sub.add_parser("update")
    p_upd.add_argument("words", nargs="*", help="Commit message")
    p_upd.add_argument("-m", "--message", default="")
    p_upd.add_argument("--timeout", type=int, default=15)
    p_upd.add_argument("--json", action="store_true")
    p_upd.set_defaults(func=cmd_update)

    # status
    p_stat = sub.add_parser("status")
    p_stat.add_argument("--json", action="store_true")
    p_stat.set_defaults(func=cmd_status)

    # connect-data (attach private GitHub repo to data/, manually or via gh CLI)
    p_cd = sub.add_parser("connect-data")
    p_cd.add_argument("url", nargs="?", default="", help="Private GitHub repository URL for your personal data/ vault")
    p_cd.add_argument("--gh", action="store_true", help="Interactive walkthrough using GitHub CLI (gh) to log in & create/link a private repo")
    p_cd.add_argument("--repo", default="", help="Repo name to use with --gh (default: faina-data)")
    p_cd.add_argument("--timeout", type=int, default=20)
    p_cd.add_argument("--json", action="store_true")
    p_cd.set_defaults(func=cmd_connect_data)

    # upgrade (pull latest open-source app updates in outer faina/ repo)
    p_upg = sub.add_parser("upgrade")
    p_upg.add_argument("--timeout", type=int, default=15)
    p_upg.add_argument("--json", action="store_true")
    p_upg.set_defaults(func=cmd_upgrade)

    # viewt
    p_vt = sub.add_parser("viewt")
    p_vt.add_argument("scope", nargs="?", help="Optional shorthand: YYYY, YYYY-MM, 'years', or 'overall'")
    p_vt.add_argument("-a", "--overall", action="store_true")
    p_vt.add_argument("--years", action="store_true")
    p_vt.add_argument("-y", "--year", type=int)
    p_vt.add_argument("-m", "--month", help="Month key YYYY-MM")
    p_vt.add_argument("-c", "--category")
    p_vt.add_argument("-t", "--type", dest="type_mode")
    p_vt.add_argument("-p", "--payment")
    p_vt.add_argument("--day", help="Day of week (e.g., Monday, Fri)")
    p_vt.add_argument("-s", "--search")
    p_vt.add_argument("--limit", type=int, default=30)
    p_vt.add_argument("--json", action="store_true")
    p_vt.set_defaults(func=cmd_viewt)

    # view
    p_view = sub.add_parser("view")
    p_view.add_argument("--host", default="127.0.0.1")
    p_view.add_argument("--port", type=int, default=0)
    p_view.add_argument("--no-sync", action="store_true")
    p_view.add_argument("--open", action="store_true")
    p_view.add_argument("--timeout", type=int, default=12)
    p_view.set_defaults(func=cmd_view)

    # add
    p_add = sub.add_parser("add")
    p_add.add_argument("--date", help="YYYY-MM-DD (defaults to today)")
    p_add.add_argument("--item", help="Item / Description")
    p_add.add_argument("--category")
    p_add.add_argument("--type", dest="type_mode", help="Type / Mode")
    p_add.add_argument("--payment", help="Payment Method")
    p_add.add_argument("--amount")
    p_add.add_argument("--notes")
    p_add.add_argument("--source", default="manual-cli")
    p_add.add_argument("--actor", default="user-cli")
    p_add.add_argument("--json", action="store_true")
    p_add.set_defaults(func=cmd_add)

    # show
    p_show = sub.add_parser("show")
    p_show.add_argument("id")
    p_show.add_argument("--json", action="store_true")
    p_show.set_defaults(func=cmd_show)

    # edit
    p_edit = sub.add_parser("edit")
    p_edit.add_argument("id")
    p_edit.add_argument("--date")
    p_edit.add_argument("--item")
    p_edit.add_argument("--category")
    p_edit.add_argument("--type", dest="type_mode")
    p_edit.add_argument("--payment")
    p_edit.add_argument("--amount")
    p_edit.add_argument("--notes")
    p_edit.add_argument("--actor", default="user-cli")
    p_edit.add_argument("--json", action="store_true")
    p_edit.set_defaults(func=cmd_edit)

    # delete
    p_del = sub.add_parser("delete")
    p_del.add_argument("id")
    p_del.add_argument("--actor", default="user-cli")
    p_del.add_argument("--json", action="store_true")
    p_del.set_defaults(func=cmd_delete)

    # undo
    p_undo = sub.add_parser("undo")
    p_undo.add_argument("id")
    p_undo.add_argument("--type", dest="target_type", choices=("expense", "year", "month"), default="expense")
    p_undo.add_argument("--actor", default="user-cli")
    p_undo.add_argument("--json", action="store_true")
    p_undo.set_defaults(func=cmd_undo)

    # period
    p_per = sub.add_parser("period")
    psub = p_per.add_subparsers(dest="period_cmd", required=True)

    p_pl = psub.add_parser("list")
    p_pl.add_argument("-y", "--year", type=int)
    p_pl.add_argument("--json", action="store_true")
    p_pl.set_defaults(func=cmd_period)

    for pname in ("add-year", "edit-year", "delete-year", "restore-year"):
        pp = psub.add_parser(pname)
        pp.add_argument("year", type=int)
        if pname in ("add-year", "edit-year"):
            pp.add_argument("--budget")
            pp.add_argument("--notes")
        pp.add_argument("--actor", default="user-cli")
        pp.add_argument("--json", action="store_true")
        pp.set_defaults(func=cmd_period)

    for pname in ("add-month", "edit-month", "delete-month", "restore-month"):
        pp = psub.add_parser(pname)
        pp.add_argument("month_key", help="YYYY-MM")
        if pname in ("add-month", "edit-month"):
            pp.add_argument("--budget")
            pp.add_argument("--notes")
        pp.add_argument("--actor", default="user-cli")
        pp.add_argument("--json", action="store_true")
        pp.set_defaults(func=cmd_period)

    # log (quick add to Quick Expense List)
    p_log = sub.add_parser("log")
    p_log.add_argument("text", nargs="*")
    p_log.add_argument("-m", "--msg", "--context", dest="msg", default="", help="Context/message for AI (e.g. 'Year 2025, Oct')")
    p_log.add_argument("--no-split", action="store_true")
    p_log.add_argument("--actor", default="user-cli")
    p_log.add_argument("--json", action="store_true")
    p_log.set_defaults(func=cmd_log)

    # inbox (full CRUD on Quick Expense List)
    p_inb = sub.add_parser("inbox")
    isub = p_inb.add_subparsers(dest="inbox_cmd", required=True)

    p_il = isub.add_parser("list")
    p_il.add_argument("--json", action="store_true")
    p_il.set_defaults(func=cmd_inbox)

    p_ia = isub.add_parser("add")
    p_ia.add_argument("text", nargs="*")
    p_ia.add_argument("-m", "--msg", "--context", dest="msg", default="", help="Context/message for AI")
    p_ia.add_argument("--file")
    p_ia.add_argument("--no-split", action="store_true")
    p_ia.add_argument("--actor", default="user-cli")
    p_ia.add_argument("--json", action="store_true")
    p_ia.set_defaults(func=cmd_inbox)

    p_im = isub.add_parser("message")
    p_im.add_argument("text", nargs="*")
    p_im.add_argument("--clear", action="store_true")
    p_im.add_argument("--actor", default="user-cli")
    p_im.add_argument("--json", action="store_true")
    p_im.set_defaults(func=cmd_inbox)

    p_ie = isub.add_parser("edit")
    p_ie.add_argument("id")
    p_ie.add_argument("text", nargs="+")
    p_ie.add_argument("-m", "--msg", "--context", dest="msg", default=None, help="Updated AI context/message")
    p_ie.add_argument("--actor", default="user-cli")
    p_ie.add_argument("--json", action="store_true")
    p_ie.set_defaults(func=cmd_inbox)

    p_id = isub.add_parser("delete")
    p_id.add_argument("id")
    p_id.add_argument("--actor", default="user-cli")
    p_id.add_argument("--json", action="store_true")
    p_id.set_defaults(func=cmd_inbox)

    p_ic = isub.add_parser("clear")
    p_ic.add_argument("--actor", default="user-cli")
    p_ic.add_argument("--json", action="store_true")
    p_ic.set_defaults(func=cmd_inbox)

    p_idig = isub.add_parser("digest-complete")
    p_idig.add_argument("--ids", nargs="*", default=[])
    p_idig.add_argument("--expense-ids", nargs="*", default=[])
    p_idig.add_argument("--all", action="store_true")
    p_idig.add_argument("--keep-txt", action="store_true")
    p_idig.add_argument("--actor", default="agy-agent")
    p_idig.add_argument("--json", action="store_true")
    p_idig.set_defaults(func=cmd_inbox)

    # audit
    p_aud = sub.add_parser("audit")
    p_aud.add_argument("--limit", type=int, default=25)
    p_aud.add_argument("--action")
    p_aud.add_argument("--actor")
    p_aud.add_argument("--target")
    p_aud.add_argument("--search")
    p_aud.add_argument("--json", action="store_true")
    p_aud.set_defaults(func=cmd_audit)

    # import-csv & export-csv
    p_imp = sub.add_parser("import-csv")
    p_imp.add_argument("file")
    p_imp.add_argument("--allow-duplicates", action="store_true")
    p_imp.add_argument("--actor", default="user-cli")
    p_imp.add_argument("--json", action="store_true")
    p_imp.set_defaults(func=cmd_import_csv)

    p_exp = sub.add_parser("export-csv")
    p_exp.add_argument("output", nargs="?")
    p_exp.add_argument("-y", "--year", type=int)
    p_exp.add_argument("-m", "--month")
    p_exp.set_defaults(func=cmd_export_csv)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.show_help or not args.command:
        return cmd_help(args)
    try:
        return int(args.func(args))
    except (ValueError, KeyError, FileNotFoundError) as exc:
        print(f"{paint('Error:', Style.BOLD, Style.RED)} {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
