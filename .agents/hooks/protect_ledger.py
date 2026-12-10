#!/usr/bin/env python3
"""Antigravity PreToolUse hook: protects data/ JSON & audit files from raw hand-edits."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROTECTED_SUFFIXES = (
    "data/ledger.json",
    "data/inbox/queue.json",
    "data/audit_log.jsonl",
)


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        print(json.dumps({"decision": "allow"}))
        return 0

    tool_call = payload.get("toolCall") or {}
    args = tool_call.get("args") or {}
    raw_path = str(args.get("Path") or args.get("path") or "").replace("\\", "/")

    if any(raw_path.endswith(suf) for suf in PROTECTED_SUFFIXES):
        out = {
            "decision": "ask",
            "reason": (
                f"Direct edits to '{Path(raw_path).name}' bypass FAINA audit logging and sync-safe tombstones. "
                "Prefer running `python3 faina.py ... --actor agy-agent` instead."
            ),
        }
    else:
        out = {"decision": "allow"}

    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
