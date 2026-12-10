"""Repo-relative path resolution and local device identity for FAINA."""

from __future__ import annotations

import json
import os
import platform
import socket
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class FainaPaths:
    root: Path
    data_dir: Path
    ledger_path: Path
    audit_path: Path
    inbox_dir: Path
    queue_path: Path
    device_config_path: Path
    web_dir: Path


def get_repo_root(root: str | Path | None = None) -> Path:
    if root is not None:
        return Path(root).resolve()
    env_root = os.environ.get("FAINA_ROOT")
    if env_root:
        return Path(env_root).resolve()
    return Path(__file__).resolve().parent.parent


def get_paths(root: str | Path | None = None) -> FainaPaths:
    repo_root = get_repo_root(root)
    data_dir = repo_root / "data"
    inbox_dir = data_dir / "inbox"
    return FainaPaths(
        root=repo_root,
        data_dir=data_dir,
        ledger_path=data_dir / "ledger.json",
        audit_path=data_dir / "audit_log.jsonl",
        inbox_dir=inbox_dir,
        queue_path=inbox_dir / "queue.json",
        device_config_path=repo_root / ".faina-device.json",
        web_dir=repo_root / "web",
    )


def utc_now_iso() -> str:
    """Return a strictly formatted ISO-8601 UTC timestamp with microseconds."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def local_today_iso() -> str:
    """Return today's local date in YYYY-MM-DD format."""
    return datetime.now().strftime("%Y-%m-%d")


def is_termux() -> bool:
    return bool(
        os.environ.get("TERMUX_VERSION")
        or os.environ.get("PREFIX", "").startswith("/data/data/com.termux")
        or Path("/data/data/com.termux").exists()
    )


def detect_default_device_id() -> str:
    if is_termux():
        return "phone-termux"
    host = socket.gethostname().strip().lower() or platform.system().lower()
    clean = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in host).strip("-")
    return f"pc-{clean}" if clean else "pc"


def get_device_config(root: str | Path | None = None) -> dict[str, Any]:
    paths = get_paths(root)
    if paths.device_config_path.exists():
        try:
            data = json.loads(paths.device_config_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("device_id"):
                data.setdefault("default_port", 8765)
                data.setdefault("platform", "termux" if is_termux() else platform.system().lower())
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {
        "device_id": detect_default_device_id(),
        "platform": "termux" if is_termux() else platform.system().lower(),
        "default_port": 8765,
    }


def save_device_config(
    device_id: str | None = None,
    default_port: int = 8765,
    root: str | Path | None = None,
) -> dict[str, Any]:
    paths = get_paths(root)
    current = get_device_config(root)
    cfg = {
        "device_id": (device_id or current.get("device_id") or detect_default_device_id()).strip(),
        "platform": "termux" if is_termux() else platform.system().lower(),
        "default_port": int(default_port),
        "updated_at": utc_now_iso(),
    }
    tmp = paths.device_config_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, paths.device_config_path)
    return cfg
