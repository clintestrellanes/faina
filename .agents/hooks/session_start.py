#!/usr/bin/env python3
"""Antigravity SessionStart hook: runs fast 2-way semantic sync & reports Quick List status."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.config import get_device_config, local_today_iso
from core.inbox import InboxStore
from core.store import LedgerStore
from core.sync_engine import sync_startup


def main() -> int:
    # Consume stdin payload cleanly
    try:
        raw_in = sys.stdin.read()
        if raw_in.strip():
            json.loads(raw_in)
    except Exception:
        pass

    try:
        store = LedgerStore(REPO_ROOT)
        inbox = InboxStore(REPO_ROOT)
        store.ensure_initialized()
        inbox.ensure_initialized()

        sync_res = sync_startup(REPO_ROOT, timeout=8, actor="sync-engine")
        pending = inbox.list_active_items()
        ai_msg = inbox.get_ai_message().get("text", "")
        month_key = local_today_iso()[:7]
        month_sum = store.summarize(month_key=month_key)
        dev = get_device_config(REPO_ROOT).get("device_id", "local")
        sym = month_sum.get("currency_symbol", "₱")

        msg_lines = [
            f"FAINA Session Ready (device={dev}).",
            f"Sync: {sync_res.get('message', 'ok')}",
            f"{month_key} spend: {sym}{month_sum['total_amount']:,.2f} ({month_sum['count']} expenses).",
        ]
        if pending or ai_msg:
            note_hint = f" Pinned AI message: '{ai_msg}'." if ai_msg else ""
            msg_lines.append(
                f"Quick Expense List has {len(pending)} pending item(s) waiting to be digested.{note_hint} "
                f"(Use `digest-expense-list` skill if the user asks to check/digest the list.)"
            )
        else:
            msg_lines.append("Quick Expense List: 0 pending items.")

        out = {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": " ".join(msg_lines),
                    }
                }
            ]
        }
    except Exception:
        out = {}

    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
