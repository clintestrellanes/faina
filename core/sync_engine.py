"""2-way semantic Git sync for FAINA's nested private `data/` repo + app upgrade."""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from core.audit import append_audit, merge_audit_entries, parse_audit_text, validate_audit_file, write_audit_entries
from core.config import get_device_config, get_paths, utc_now_iso
from core.models import default_ledger, default_queue, validate_ledger_dict, validate_queue_dict

DATA_GITIGNORE_CONTENT = """# Temporary & local files inside FAINA data vault
*.tmp
*.bak
.DS_Store
Thumbs.db
"""


# ----------------------------------------------------------------------
# Semantic 3-Way Record Mergers (2-Way Conflict-Free Sync)
# ----------------------------------------------------------------------
def _lww_tuple(rec: dict[str, Any]) -> tuple[str, str]:
    return (str(rec.get("updated_at", "")), str(rec.get("device", "")))


def merge_record_map(
    local_map: dict[str, dict[str, Any]],
    remote_map: dict[str, dict[str, Any]],
    base_map: dict[str, dict[str, Any]] | None,
    *,
    target_type: str,
) -> tuple[dict[str, dict[str, Any]], dict[str, int], list[dict[str, Any]]]:
    """Merge two UUID/key-indexed record maps with 3-way awareness + LWW tombstones."""
    base = base_map or {}
    merged: dict[str, dict[str, Any]] = {}
    stats = {"added_local": 0, "added_remote": 0, "updated_from_remote": 0, "kept_local": 0, "conflicts": 0}
    conflicts: list[dict[str, Any]] = []

    all_keys = sorted(set(local_map.keys()) | set(remote_map.keys()))
    for key in all_keys:
        in_local = key in local_map
        in_remote = key in remote_map

        if in_local and not in_remote:
            merged[key] = copy.deepcopy(local_map[key])
            stats["added_local"] += 1
            continue
        if in_remote and not in_local:
            merged[key] = copy.deepcopy(remote_map[key])
            stats["added_remote"] += 1
            continue

        lrec = local_map[key]
        rrec = remote_map[key]
        if lrec == rrec:
            merged[key] = copy.deepcopy(lrec)
            continue

        brec = base.get(key)
        if brec is not None:
            if lrec == brec and rrec != brec:
                merged[key] = copy.deepcopy(rrec)
                stats["updated_from_remote"] += 1
                continue
            if rrec == brec and lrec != brec:
                merged[key] = copy.deepcopy(lrec)
                stats["kept_local"] += 1
                continue

        if _lww_tuple(rrec) > _lww_tuple(lrec):
            winner, loser, winner_side = rrec, lrec, "remote"
            stats["updated_from_remote"] += 1
        else:
            winner, loser, winner_side = lrec, rrec, "local"
            stats["kept_local"] += 1

        merged[key] = copy.deepcopy(winner)
        stats["conflicts"] += 1
        conflicts.append(
            {
                "target_type": target_type,
                "target_id": key,
                "winner_side": winner_side,
                "winner": copy.deepcopy(winner),
                "loser": copy.deepcopy(loser),
            }
        )

    return merged, stats, conflicts


def _merge_option_list(
    local_list: list[str],
    remote_list: list[str],
    base_list: list[str] | None,
) -> list[str]:
    base_lower = {x.lower() for x in (base_list or [])}
    local_lower = {x.lower() for x in local_list}
    remote_lower = {x.lower() for x in remote_list}
    dropped = (base_lower - local_lower) | (base_lower - remote_lower)

    result: list[str] = []
    seen: set[str] = set()
    for item in list(local_list) + list(remote_list):
        low = item.strip().lower()
        if not low or low in seen:
            continue
        if low in dropped and low in base_lower:
            continue
        seen.add(low)
        result.append(item.strip())
    return result


def merge_ledgers(
    local: dict[str, Any],
    remote: dict[str, Any],
    base: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    base_obj = base or {}
    years, y_stats, y_conf = merge_record_map(
        local.get("years", {}), remote.get("years", {}), base_obj.get("years"), target_type="year"
    )
    months, m_stats, m_conf = merge_record_map(
        local.get("months", {}), remote.get("months", {}), base_obj.get("months"), target_type="month"
    )
    expenses, e_stats, e_conf = merge_record_map(
        local.get("expenses", {}), remote.get("expenses", {}), base_obj.get("expenses"), target_type="expense"
    )

    l_meta = local.get("metadata", {})
    r_meta = remote.get("metadata", {})
    b_meta = base_obj.get("metadata", {})
    meta_ts = max(str(l_meta.get("updated_at", "")), str(r_meta.get("updated_at", ""))) or utc_now_iso()

    merged_meta = {
        "updated_at": meta_ts,
        "categories": _merge_option_list(
            l_meta.get("categories", []), r_meta.get("categories", []), b_meta.get("categories")
        ),
        "types_modes": _merge_option_list(
            l_meta.get("types_modes", []), r_meta.get("types_modes", []), b_meta.get("types_modes")
        ),
        "payment_methods": _merge_option_list(
            l_meta.get("payment_methods", []), r_meta.get("payment_methods", []), b_meta.get("payment_methods")
        ),
    }

    newer_root = remote if str(r_meta.get("updated_at", "")) > str(l_meta.get("updated_at", "")) else local
    merged_ledger = {
        "schema_version": max(int(local.get("schema_version", 1)), int(remote.get("schema_version", 1))),
        "currency": newer_root.get("currency", "PHP"),
        "currency_symbol": newer_root.get("currency_symbol", "₱"),
        "metadata": merged_meta,
        "years": years,
        "months": months,
        "expenses": expenses,
    }

    summary = {
        "years": y_stats,
        "months": m_stats,
        "expenses": e_stats,
        "pulled_total": (
            y_stats["added_remote"]
            + y_stats["updated_from_remote"]
            + m_stats["added_remote"]
            + m_stats["updated_from_remote"]
            + e_stats["added_remote"]
            + e_stats["updated_from_remote"]
        ),
        "kept_total": (
            y_stats["added_local"]
            + y_stats["kept_local"]
            + m_stats["added_local"]
            + m_stats["kept_local"]
            + e_stats["added_local"]
            + e_stats["kept_local"]
        ),
        "conflicts_total": y_stats["conflicts"] + m_stats["conflicts"] + e_stats["conflicts"],
    }
    return merged_ledger, summary, y_conf + m_conf + e_conf


def merge_queues(
    local: dict[str, Any],
    remote: dict[str, Any],
    base: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, int], list[dict[str, Any]]]:
    base_items = (base or {}).get("items")
    items, stats, conflicts = merge_record_map(
        local.get("items", {}), remote.get("items", {}), base_items, target_type="inbox"
    )
    l_msg = local.get("ai_message") or {"text": "", "updated_at": "", "device": ""}
    r_msg = remote.get("ai_message") or {"text": "", "updated_at": "", "device": ""}
    merged_msg = copy.deepcopy(r_msg if _lww_tuple(r_msg) > _lww_tuple(l_msg) else l_msg)
    merged = {
        "schema_version": max(int(local.get("schema_version", 1)), int(remote.get("schema_version", 1))),
        "ai_message": merged_msg,
        "items": items,
    }
    return merged, stats, conflicts


# ----------------------------------------------------------------------
# Git Helpers
# ----------------------------------------------------------------------
def _run_git(cwd: Path, args: list[str], timeout: int = 15) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", "Git command timed out."
    except FileNotFoundError:
        return 127, "", "git binary not found in PATH."


def _git_show_json(repo: Path, ref_and_path: str, fallback: dict[str, Any]) -> dict[str, Any]:
    rc, out, _ = _run_git(repo, ["show", ref_and_path])
    if rc != 0 or not out:
        return copy.deepcopy(fallback)
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return copy.deepcopy(fallback)


def _git_show_text(repo: Path, ref_and_path: str) -> str:
    rc, out, _ = _run_git(repo, ["show", ref_and_path])
    return out if rc == 0 else ""


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _is_standalone_git_repo(directory: Path) -> bool:
    """Return True ONLY if `directory` itself is the root of a Git repo (contains .git)."""
    return (directory / ".git").exists()


def _current_branch(repo: Path) -> str:
    rc, out, _ = _run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"])
    if rc == 0 and out and out != "HEAD":
        return out
    return "main"


def _origin_url(repo: Path) -> str:
    rc, out, _ = _run_git(repo, ["remote", "get-url", "origin"])
    return out if rc == 0 else ""


def _has_commits(repo: Path) -> bool:
    rc, _, _ = _run_git(repo, ["rev-parse", "--verify", "HEAD"])
    return rc == 0


def _is_dirty(repo: Path) -> bool:
    rc, out, _ = _run_git(repo, ["status", "--porcelain"])
    return rc == 0 and bool(out.strip())


def _validate_data_files(root: str | Path | None = None) -> list[str]:
    paths = get_paths(root)
    issues: list[str] = []
    if paths.ledger_path.exists():
        try:
            issues.extend(validate_ledger_dict(json.loads(paths.ledger_path.read_text(encoding="utf-8"))))
        except Exception as exc:
            issues.append(f"ledger.json invalid JSON: {exc}")
    if paths.queue_path.exists():
        try:
            issues.extend(validate_queue_dict(json.loads(paths.queue_path.read_text(encoding="utf-8"))))
        except Exception as exc:
            issues.append(f"inbox/queue.json invalid JSON: {exc}")
    if paths.audit_path.exists():
        issues.extend(validate_audit_file(paths.audit_path))
    return issues


def ensure_data_repo_initialized(root: str | Path | None = None) -> Path:
    """Ensure `faina/data/` exists as its own nested Git repo with baseline vault files."""
    paths = get_paths(root)
    data_repo = paths.data_dir
    data_repo.mkdir(parents=True, exist_ok=True)
    paths.inbox_dir.mkdir(parents=True, exist_ok=True)

    gi = data_repo / ".gitignore"
    if not gi.exists():
        gi.write_text(DATA_GITIGNORE_CONTENT, encoding="utf-8")
    if not paths.ledger_path.exists():
        _write_json_atomic(paths.ledger_path, default_ledger())
    if not paths.queue_path.exists():
        _write_json_atomic(paths.queue_path, default_queue())
    if not paths.audit_path.exists():
        paths.audit_path.write_text("", encoding="utf-8")

    if not _is_standalone_git_repo(data_repo):
        _run_git(data_repo, ["init", "-b", "main"])
    return data_repo


def _changed_files(repo: Path) -> list[str]:
    rc, out, _ = _run_git(repo, ["status", "--porcelain"])
    if rc != 0 or not out:
        return []
    files: list[str] = []
    for raw_line in out.splitlines():
        parts = raw_line.strip().split(None, 1)
        if len(parts) == 2:
            path_part = parts[1].strip()
            if " -> " in path_part:
                path_part = path_part.split(" -> ", 1)[1].strip()
            files.append(path_part.strip('"'))
    return files


def get_sync_status(root: str | Path | None = None) -> dict[str, Any]:
    """Fast local Git sync inspection for the nested private `data/` repo."""
    paths = get_paths(root)
    data_repo = paths.data_dir
    if not _is_standalone_git_repo(data_repo):
        return {
            "is_git_repo": False,
            "has_origin": False,
            "remote_url": "",
            "branch": None,
            "dirty": False,
            "changed_files": [],
            "ahead": 0,
            "behind": 0,
            "needs_update": False,
            "needs_pull": False,
        }

    branch = _current_branch(data_repo)
    orig = _origin_url(data_repo)
    changed = _changed_files(data_repo)
    dirty = bool(changed)
    ahead = 0
    behind = 0
    if orig and _has_commits(data_repo):
        rc_r, _, _ = _run_git(data_repo, ["rev-parse", "--verify", f"origin/{branch}"])
        if rc_r == 0:
            rc_c, out_c, _ = _run_git(data_repo, ["rev-list", "--left-right", "--count", f"HEAD...origin/{branch}"])
            if rc_c == 0 and out_c:
                parts = out_c.split()
                if len(parts) == 2:
                    ahead, behind = int(parts[0]), int(parts[1])
    return {
        "is_git_repo": True,
        "has_origin": bool(orig),
        "remote_url": orig,
        "branch": branch,
        "dirty": dirty,
        "changed_files": changed,
        "ahead": ahead,
        "behind": behind,
        "needs_update": bool(dirty or ahead > 0),
        "needs_pull": bool(behind > 0),
    }


def connect_data_repo(
    remote_url: str,
    root: str | Path | None = None,
    *,
    timeout: int = 20,
) -> dict[str, Any]:
    """Connect or clone a private GitHub repository into `faina/data/`."""
    url = remote_url.strip()
    if not url:
        raise ValueError("Remote repository URL cannot be empty.")

    paths = get_paths(root)
    data_repo = paths.data_dir

    # Check if local data has any existing user expenses or queue items
    has_user_data = False
    if paths.ledger_path.exists():
        try:
            ld = json.loads(paths.ledger_path.read_text(encoding="utf-8"))
            if ld.get("expenses") or ld.get("years") or ld.get("months"):
                has_user_data = True
        except Exception:
            has_user_data = True
    if paths.queue_path.exists():
        try:
            qd = json.loads(paths.queue_path.read_text(encoding="utf-8"))
            if qd.get("items") or (qd.get("ai_message") or {}).get("text"):
                has_user_data = True
        except Exception:
            has_user_data = True

    # Fresh device with no local user data -> clone private data repo cleanly if non-empty
    if not _is_standalone_git_repo(data_repo) and not has_user_data:
        with tempfile.TemporaryDirectory() as tmp_dir:
            clone_target = Path(tmp_dir) / "data_clone"
            rc_cl, _, err_cl = _run_git(Path(tmp_dir), ["clone", url, str(clone_target)], timeout=timeout)
            if rc_cl == 0:
                if data_repo.exists():
                    shutil.rmtree(data_repo)
                shutil.move(str(clone_target), str(data_repo))
                ensure_data_repo_initialized(root)
                return {
                    "ok": True,
                    "status": "cloned",
                    "remote_url": url,
                    "message": f"Cloned private data vault from {url} into data/.",
                }
            # Fall back to init + add remote if clone failed (e.g., offline)
            ensure_data_repo_initialized(root)
            _run_git(data_repo, ["remote", "add", "origin", url])
            return {
                "ok": False,
                "status": "clone_failed",
                "remote_url": url,
                "message": f"Configured origin={url}, but initial clone failed: {err_cl}",
            }

    # Existing local data or existing data/.git -> attach/update origin and run 2-way startup sync
    ensure_data_repo_initialized(root)
    if _origin_url(data_repo):
        _run_git(data_repo, ["remote", "set-url", "origin", url])
    else:
        _run_git(data_repo, ["remote", "add", "origin", url])

    if not _has_commits(data_repo):
        _run_git(data_repo, ["add", "-A"])
        _run_git(data_repo, ["commit", "-m", "init: local FAINA data vault"])

    sync_res = sync_startup(root, timeout=timeout)
    return {
        "ok": sync_res.get("ok", True),
        "status": f"connected:{sync_res.get('status')}",
        "remote_url": url,
        "sync": sync_res,
        "message": f"Connected data/ to {url}. {sync_res.get('message', '')}",
    }


# ----------------------------------------------------------------------
# Public Sync Operations (Strictly Scoped to Nested Private `data/` Repo)
# ----------------------------------------------------------------------
def sync_startup(
    root: str | Path | None = None,
    *,
    timeout: int = 12,
    actor: str = "sync-engine",
) -> dict[str, Any]:
    """Perform 2-way semantic pull & merge inside `data/`."""
    paths = get_paths(root)
    data_repo = ensure_data_repo_initialized(root)
    device = get_device_config(root).get("device_id", "unknown")

    if not _origin_url(data_repo):
        return {
            "ok": True,
            "status": "no_remote",
            "offline": False,
            "message": "Local-only vault (connect a private repo anytime via `faina connect-data <url>`).",
        }

    branch = _current_branch(data_repo)
    rc_f, _, err_f = _run_git(data_repo, ["fetch", "origin", "--prune"], timeout=timeout)
    if rc_f != 0:
        return {
            "ok": True,
            "status": "offline",
            "offline": True,
            "message": f"Offline mode — using local data/ ({err_f or 'cannot reach origin'}).",
        }

    rc_rem, remote_sha, _ = _run_git(data_repo, ["rev-parse", "--verify", f"origin/{branch}"])
    if rc_rem != 0:
        return {
            "ok": True,
            "status": "remote_empty",
            "offline": False,
            "message": f"Private data repo 'origin/{branch}' is empty. Run 'faina update' to push.",
        }

    if not _has_commits(data_repo):
        # Local files exist without initial commit yet -> commit baseline before merging remote
        _run_git(data_repo, ["add", "-A"])
        _run_git(data_repo, ["commit", "-m", f"faina: initial local vault [{device}]"])

    _, local_sha, _ = _run_git(data_repo, ["rev-parse", "HEAD"])
    if local_sha == remote_sha:
        return {"ok": True, "status": "up_to_date", "offline": False, "message": "Data vault is up to date with origin."}

    rc_mb, base_sha, _ = _run_git(data_repo, ["merge-base", "HEAD", f"origin/{branch}"])
    has_base = rc_mb == 0 and bool(base_sha)

    if has_base and base_sha == remote_sha:
        return {
            "ok": True,
            "status": "ahead",
            "offline": False,
            "message": "Local data vault is ahead of origin. Run 'faina update' to push.",
        }

    if has_base and base_sha == local_sha and not _is_dirty(data_repo):
        rc_ff, _, err_ff = _run_git(data_repo, ["merge", "--ff-only", f"origin/{branch}"])
        if rc_ff == 0:
            return {"ok": True, "status": "pulled", "offline": False, "message": f"Pulled latest data from origin/{branch}."}
        return {"ok": False, "status": "error", "offline": False, "message": f"Fast-forward failed: {err_ff}"}

    # Diverged (or dirty local data + remote ahead): semantic 3-way record merge inside data/
    if _is_dirty(data_repo):
        _run_git(data_repo, ["add", "-A"])
        _run_git(data_repo, ["commit", "-m", f"faina: local checkpoint before sync [{device}]"])

    local_ledger = (
        json.loads(paths.ledger_path.read_text(encoding="utf-8"))
        if paths.ledger_path.exists()
        else default_ledger()
    )
    remote_ledger = _git_show_json(data_repo, f"origin/{branch}:ledger.json", default_ledger())
    base_ledger = _git_show_json(data_repo, f"{base_sha}:ledger.json", default_ledger()) if has_base else None

    local_queue = (
        json.loads(paths.queue_path.read_text(encoding="utf-8"))
        if paths.queue_path.exists()
        else default_queue()
    )
    remote_queue = _git_show_json(data_repo, f"origin/{branch}:inbox/queue.json", default_queue())
    base_queue = (
        _git_show_json(data_repo, f"{base_sha}:inbox/queue.json", default_queue()) if has_base else None
    )

    local_audit_entries = (
        parse_audit_text(paths.audit_path.read_text(encoding="utf-8")) if paths.audit_path.exists() else []
    )
    remote_audit_entries = parse_audit_text(_git_show_text(data_repo, f"origin/{branch}:audit_log.jsonl"))

    merge_cmd = ["merge", "--no-commit", "--no-ff", f"origin/{branch}"]
    if not has_base:
        merge_cmd.append("--allow-unrelated-histories")
    rc_m, _, _ = _run_git(data_repo, merge_cmd)

    merged_ledger, ledger_stats, ledger_conflicts = merge_ledgers(local_ledger, remote_ledger, base_ledger)
    merged_queue, queue_stats, queue_conflicts = merge_queues(local_queue, remote_queue, base_queue)
    merged_audit = merge_audit_entries(local_audit_entries, remote_audit_entries)

    _write_json_atomic(paths.ledger_path, merged_ledger)
    _write_json_atomic(paths.queue_path, merged_queue)
    write_audit_entries(merged_audit, root=paths.root)

    all_conflicts = ledger_conflicts + queue_conflicts
    for conf in all_conflicts:
        append_audit(
            "CONFLICT_RESOLVED",
            conf["target_type"],
            conf["target_id"],
            f"Resolved concurrent edit on {conf['target_type']} '{conf['target_id']}' ({conf['winner_side']} won by updated_at)",
            actor=actor,
            device=device,
            before=conf["loser"],
            after=conf["winner"],
            root=paths.root,
        )

    pulled_total = ledger_stats["pulled_total"] + queue_stats["added_remote"] + queue_stats["updated_from_remote"]
    kept_total = ledger_stats["kept_total"] + queue_stats["added_local"] + queue_stats["kept_local"]
    conflict_total = len(all_conflicts)

    append_audit(
        "SYNC_MERGE",
        "ledger",
        f"origin/{branch}",
        f"2-way semantic merge: pulled {pulled_total}, kept {kept_total}, resolved {conflict_total} conflict(s)",
        actor=actor,
        device=device,
        after={"ledger": ledger_stats, "queue": queue_stats, "conflicts": conflict_total},
        root=paths.root,
    )

    _run_git(data_repo, ["add", "-A"])
    commit_msg = f"sync: 2-way semantic merge (pulled {pulled_total}, kept {kept_total}, conflicts {conflict_total}) [{device}]"
    rc_c, _, err_c = _run_git(data_repo, ["commit", "-m", commit_msg])
    if rc_c != 0 and "nothing to commit" not in err_c.lower() and rc_m != 0:
        _run_git(data_repo, ["merge", "--abort"])
        return {"ok": False, "status": "error", "offline": False, "message": f"Merge commit failed: {err_c}"}

    return {
        "ok": True,
        "status": "merged",
        "offline": False,
        "pulled": pulled_total,
        "kept": kept_total,
        "conflicts": conflict_total,
        "message": f"2-way semantic merge complete (pulled {pulled_total}, kept {kept_total}, conflicts resolved {conflict_total}).",
    }


def sync_update(
    commit_message: str | None = None,
    root: str | Path | None = None,
    *,
    timeout: int = 15,
    actor: str = "user-cli",
) -> dict[str, Any]:
    """Validate, commit, semantically merge, and push ONLY the private `data/` repo."""
    paths = get_paths(root)
    data_repo = ensure_data_repo_initialized(root)
    device = get_device_config(root).get("device_id", "unknown")

    issues = _validate_data_files(root)
    if issues:
        return {"ok": False, "status": "invalid_data", "message": "Data validation failed: " + "; ".join(issues[:3])}

    branch = _current_branch(data_repo)
    has_orig = bool(_origin_url(data_repo))

    committed = False
    if _is_dirty(data_repo) or not _has_commits(data_repo):
        _run_git(data_repo, ["add", "-A"])
        rc_diff, _, _ = _run_git(data_repo, ["diff", "--cached", "--quiet"])
        if rc_diff != 0 or not _has_commits(data_repo):
            msg = (commit_message or "").strip() or f"faina: update financial data [{device}]"
            rc_cm, _, err_cm = _run_git(data_repo, ["commit", "-m", msg])
            if rc_cm != 0 and "nothing to commit" not in err_cm.lower():
                return {"ok": False, "status": "error", "message": f"Git commit failed in data/: {err_cm}"}
            committed = rc_cm == 0

    if not has_orig:
        return {
            "ok": True,
            "status": "committed_local" if committed else "clean_local",
            "committed": committed,
            "pushed": False,
            "message": (
                "Committed locally in data/ (connect a private repo via `faina connect-data <url>` to sync)."
                if committed
                else "Nothing new to commit in data/ (local-only vault)."
            ),
        }

    startup_res = sync_startup(paths.root, timeout=timeout, actor="sync-engine")
    if startup_res.get("offline"):
        return {
            "ok": True,
            "status": "committed_offline" if committed else "offline",
            "offline": True,
            "committed": committed,
            "pushed": False,
            "message": (
                "Committed locally in data/ (offline — run 'faina update' once online to push)."
                if committed
                else startup_res["message"]
            ),
        }
    if not startup_res.get("ok"):
        return startup_res

    status_info = get_sync_status(paths.root)
    need_push = committed or status_info["ahead"] > 0 or startup_res.get("status") in ("remote_empty", "merged")
    if not need_push:
        return {
            "ok": True,
            "status": "up_to_date",
            "committed": False,
            "pushed": False,
            "message": "Private data vault is already committed and synced with origin.",
        }

    rc_p, _, err_p = _run_git(data_repo, ["push", "-u", "origin", branch], timeout=timeout)
    if rc_p != 0:
        retry_sync = sync_startup(paths.root, timeout=timeout, actor="sync-engine")
        if retry_sync.get("ok") and not retry_sync.get("offline"):
            rc_p, _, err_p = _run_git(data_repo, ["push", "-u", "origin", branch], timeout=timeout)

    if rc_p != 0:
        return {
            "ok": False,
            "status": "push_failed",
            "committed": committed,
            "pushed": False,
            "message": f"Committed locally in data/, but push failed: {err_p}",
        }

    return {
        "ok": True,
        "status": "pushed",
        "committed": committed,
        "pushed": True,
        "merge_status": startup_res.get("status"),
        "message": f"Private data vault synced and pushed to origin/{branch}.",
    }


# ----------------------------------------------------------------------
# Public App Code Upgrade (Outer `faina/` Repo — Never Touches `data/`)
# ----------------------------------------------------------------------
def get_app_status(root: str | Path | None = None) -> dict[str, Any]:
    app_repo = get_paths(root).root
    if not _is_standalone_git_repo(app_repo):
        return {"is_git_repo": False, "branch": None, "commit": None, "dirty": False, "remote_url": ""}
    _, sha, _ = _run_git(app_repo, ["rev-parse", "--short", "HEAD"])
    return {
        "is_git_repo": True,
        "branch": _current_branch(app_repo),
        "commit": sha or None,
        "dirty": _is_dirty(app_repo),
        "remote_url": _origin_url(app_repo),
    }


def upgrade_app(root: str | Path | None = None, *, timeout: int = 15) -> dict[str, Any]:
    """Pull latest open-source FAINA app updates in the outer repo without touching `data/`."""
    app_repo = get_paths(root).root
    if not _is_standalone_git_repo(app_repo):
        return {"ok": False, "status": "no_git", "message": "App directory is not a Git repository."}
    if not _origin_url(app_repo):
        return {"ok": False, "status": "no_remote", "message": "App repository has no 'origin' remote configured."}
    if _is_dirty(app_repo):
        return {
            "ok": False,
            "status": "dirty_app",
            "message": "App code has uncommitted local changes. Commit or stash them before running `faina upgrade`.",
        }

    branch = _current_branch(app_repo)
    _, before_sha, _ = _run_git(app_repo, ["rev-parse", "--short", "HEAD"])

    rc_f, _, err_f = _run_git(app_repo, ["fetch", "origin", "--prune"], timeout=timeout)
    if rc_f != 0:
        return {"ok": False, "status": "offline", "message": f"Could not reach app origin: {err_f}"}

    rc_p, out_p, err_p = _run_git(app_repo, ["pull", "--ff-only", "origin", branch], timeout=timeout)
    if rc_p != 0:
        return {
            "ok": False,
            "status": "pull_failed",
            "message": f"Fast-forward app upgrade failed ({err_p}). Pull manually in {app_repo}.",
        }

    _, after_sha, _ = _run_git(app_repo, ["rev-parse", "--short", "HEAD"])
    if before_sha == after_sha:
        return {
            "ok": True,
            "status": "up_to_date",
            "commit": after_sha,
            "message": f"FAINA app is already up to date ({after_sha}). Your private data/ was untouched.",
        }
    return {
        "ok": True,
        "status": "upgraded",
        "before": before_sha,
        "after": after_sha,
        "message": f"Upgraded FAINA app {before_sha} -> {after_sha}. Your private data/ was untouched.",
        "detail": out_p,
    }
