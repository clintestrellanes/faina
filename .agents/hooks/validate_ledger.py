#!/usr/bin/env python3
"""Antigravity PostToolUse hook: validates ledger, queue, and audit log integrity."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.audit import validate_audit_file
from core.config import get_paths
from core.models import validate_ledger_dict, validate_queue_dict


def main() -> int:
    try:
        sys.stdin.read()
    except Exception:
        pass

    paths = get_paths(REPO_ROOT)
    issues: list[str] = []

    if paths.ledger_path.exists():
        try:
            data = json.loads(paths.ledger_path.read_text(encoding="utf-8"))
            issues.extend(validate_ledger_dict(data))
        except Exception as exc:
            issues.append(f"ledger.json invalid JSON: {exc}")

    if paths.queue_path.exists():
        try:
            qdata = json.loads(paths.queue_path.read_text(encoding="utf-8"))
            issues.extend(validate_queue_dict(qdata))
        except Exception as exc:
            issues.append(f"queue.json invalid JSON: {exc}")

    if paths.audit_path.exists():
        issues.extend(validate_audit_file(paths.audit_path))

    if issues:
        # Strict PostToolUse schema: only overwriteResult is recognized
        out = {"overwriteResult": "FAINA DATA INTEGRITY WARNING: " + "; ".join(issues[:5])}
    else:
        out = {}

    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
