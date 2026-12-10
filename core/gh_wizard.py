"""Interactive GitHub CLI (`gh`) onboarding wizard for FAINA's private `data/` vault."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from core.config import get_paths, is_termux
from core.sync_engine import connect_data_repo, ensure_data_repo_initialized, sync_update


def _run_capture(cmd: list[str], cwd: Path | None = None, timeout: int = 20) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", "Command timed out."
    except FileNotFoundError:
        return 127, "", f"Binary not found: {cmd[0]}"


def _run_interactive(cmd: list[str], cwd: Path | None = None) -> int:
    try:
        proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None)
        return proc.returncode
    except FileNotFoundError:
        return 127


def _is_valid_repo_name(name: str) -> bool:
    return bool(re.match(r"^[A-Za-z0-9._-]{1,100}$", name)) and name not in (".", "..")


def _install_gh_hint() -> str:
    if is_termux():
        return "pkg install gh"
    if shutil.which("pacman"):
        return "sudo pacman -S github-cli"
    if shutil.which("apt"):
        return "sudo apt install gh"
    if shutil.which("brew"):
        return "brew install gh"
    if shutil.which("dnf"):
        return "sudo dnf install gh"
    return "https://cli.github.com/"


def _ensure_git_identity(
    username: str,
    gh_user_id: int | str | None,
    *,
    run_capture: Callable[..., tuple[int, str, str]] = _run_capture,
    printer: Callable[[str], None] = print,
) -> None:
    """Configure git user.name and privacy-safe GitHub noreply email if unset."""
    rc_n, name_out, _ = run_capture(["git", "config", "--global", "user.name"])
    rc_e, email_out, _ = run_capture(["git", "config", "--global", "user.email"])

    if rc_n != 0 or not name_out:
        run_capture(["git", "config", "--global", "user.name", username])
        printer(f"  ✓ Set git user.name -> {username}")
    if rc_e != 0 or not email_out:
        noreply = (
            f"{gh_user_id}+{username}@users.noreply.github.com"
            if gh_user_id
            else f"{username}@users.noreply.github.com"
        )
        run_capture(["git", "config", "--global", "user.email", noreply])
        printer(f"  ✓ Set git user.email -> {noreply}")


def run_gh_data_wizard(
    root: str | Path | None = None,
    *,
    repo_name: str | None = None,
    prompt_fn: Callable[[str], str] = input,
    printer: Callable[[str], None] = print,
    run_capture: Callable[..., tuple[int, str, str]] = _run_capture,
    run_interactive: Callable[..., int] = _run_interactive,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> dict[str, Any]:
    """Walk user through GitHub login via `gh`, creating/linking a PRIVATE data repo, and syncing."""
    paths = get_paths(root)

    printer("")
    printer("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    printer("  FAINA — Private GitHub Data Vault Wizard (gh)")
    printer("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # 1. Verify GitHub CLI (`gh`) is installed
    if not which_fn("gh"):
        hint = _install_gh_hint()
        if is_termux():
            ans = prompt_fn("  GitHub CLI (gh) is not installed. Install now via 'pkg install -y gh'? [Y/n]: ").strip().lower()
            if ans in ("", "y", "yes"):
                rc_inst = run_interactive(["pkg", "install", "-y", "gh"])
                if rc_inst != 0 or not which_fn("gh"):
                    return {
                        "ok": False,
                        "status": "gh_missing",
                        "message": "Could not install gh automatically. Run `pkg install gh` and retry.",
                    }
            else:
                return {
                    "ok": False,
                    "status": "gh_missing",
                    "message": f"Install GitHub CLI first (`{hint}`) then run `faina connect-data --gh`.",
                }
        else:
            return {
                "ok": False,
                "status": "gh_missing",
                "message": f"GitHub CLI (gh) not found. Install it (`{hint}`) then run `faina connect-data --gh`.",
            }

    # 2. Check GitHub login status; walk through web login if needed
    rc_auth, _, _ = run_capture(["gh", "auth", "status"])
    if rc_auth != 0:
        printer("  You are not logged in to GitHub CLI yet.")
        printer("  Launching `gh auth login --web --git-protocol https` (sign in with the 8-digit code)...")
        rc_login = run_interactive(["gh", "auth", "login", "--web", "--git-protocol", "https"])
        if rc_login != 0:
            return {
                "ok": False,
                "status": "auth_failed",
                "message": "GitHub login did not complete. Run `faina connect-data --gh` whenever ready.",
            }

    # Ensure Git HTTPS credential helper uses gh (passwordless sync on PC & Termux)
    run_capture(["gh", "auth", "setup-git"])

    # 3. Resolve GitHub username & auto-configure git identity if missing
    rc_u, user_json, err_u = run_capture(["gh", "api", "user"])
    if rc_u != 0 or not user_json:
        return {
            "ok": False,
            "status": "user_lookup_failed",
            "message": f"Could not fetch GitHub profile via gh: {err_u or 'check network/login'}",
        }
    try:
        user_obj = json.loads(user_json)
        username = str(user_obj["login"]).strip()
        gh_id = user_obj.get("id")
    except Exception as exc:
        return {"ok": False, "status": "user_parse_failed", "message": f"Unexpected GitHub user payload: {exc}"}

    printer(f"  ✓ Logged in to GitHub as: {username}")
    _ensure_git_identity(username, gh_id, run_capture=run_capture, printer=printer)

    # 4. Ask for Private Data Vault repository name
    chosen_name = (repo_name or "").strip()
    if not chosen_name:
        entered = prompt_fn("  Private data repo name [faina-data]: ").strip()
        chosen_name = entered or "faina-data"

    if not _is_valid_repo_name(chosen_name):
        return {
            "ok": False,
            "status": "invalid_repo_name",
            "message": f"Invalid repository name '{chosen_name}'. Use letters, digits, '-', '_', or '.'.",
        }

    slug = f"{username}/{chosen_name}"
    https_url = f"https://github.com/{slug}.git"

    # 5. Check whether repo already exists (2nd device linking vs 1st device creation)
    rc_view, view_out, _ = run_capture(["gh", "repo", "view", slug, "--json", "nameWithOwner,isPrivate,url"])
    if rc_view == 0 and view_out:
        try:
            meta = json.loads(view_out)
        except json.JSONDecodeError:
            meta = {}

        if not meta.get("isPrivate", False):
            return {
                "ok": False,
                "status": "repo_is_public",
                "repo": slug,
                "message": (
                    f"Blocked: '{slug}' is a PUBLIC repository! "
                    "Never store personal financial data in a public repo. "
                    "Re-run `faina connect-data --gh` with a new private repo name (e.g. faina-data)."
                ),
            }

        ans = prompt_fn(f"  Private vault '{slug}' already exists! Link & sync it to this device? [Y/n]: ").strip().lower()
        if ans not in ("", "y", "yes"):
            return {"ok": False, "status": "cancelled", "message": "Cancelled by user."}

        conn_res = connect_data_repo(https_url, root=paths.root)
        return {
            "ok": conn_res.get("ok", False),
            "status": "linked_existing",
            "repo": slug,
            "url": https_url,
            "connect": conn_res,
            "message": f"Linked existing private vault '{slug}' -> data/. {conn_res.get('message', '')}",
        }

    # Repo does not exist yet -> confirm & create strictly PRIVATE repo
    ans = prompt_fn(f"  Create new PRIVATE GitHub repo '{slug}' for your FAINA data vault? [Y/n]: ").strip().lower()
    if ans not in ("", "y", "yes"):
        return {"ok": False, "status": "cancelled", "message": "Cancelled by user."}

    rc_cr, _, err_cr = run_capture(
        [
            "gh",
            "repo",
            "create",
            slug,
            "--private",
            "--description",
            "Private FAINA financial tracker data vault",
        ],
        timeout=30,
    )
    if rc_cr != 0:
        return {
            "ok": False,
            "status": "create_failed",
            "repo": slug,
            "message": f"Failed to create private repo '{slug}': {err_cr}",
        }

    printer(f"  ✓ Created PRIVATE GitHub repository: https://github.com/{slug}")
    ensure_data_repo_initialized(root=paths.root)
    conn_res = connect_data_repo(https_url, root=paths.root)
    push_res = sync_update("init: private FAINA data vault", root=paths.root)

    return {
        "ok": bool(conn_res.get("ok") and push_res.get("ok")),
        "status": "created_and_synced",
        "repo": slug,
        "url": https_url,
        "connect": conn_res,
        "push": push_res,
        "message": (
            f"Created & connected private vault '{slug}' ({https_url}). "
            f"{push_res.get('message', '')}"
        ),
    }
