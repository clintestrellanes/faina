"""Unit tests for FAINA's interactive GitHub CLI (`gh`) private data vault wizard."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.gh_wizard import run_gh_data_wizard


class TestGhWizard(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_blocks_public_repo_as_data_vault(self) -> None:
        def fake_capture(cmd, cwd=None, timeout=20):
            if cmd[:3] == ["gh", "auth", "status"]:
                return 0, "Logged in", ""
            if cmd[:3] == ["gh", "auth", "setup-git"]:
                return 0, "", ""
            if cmd[:3] == ["gh", "api", "user"]:
                return 0, json.dumps({"login": "alice", "id": 12345}), ""
            if cmd[:3] == ["git", "config", "--global"]:
                return 0, "alice", ""
            if cmd[:3] == ["gh", "repo", "view"]:
                return 0, json.dumps({"nameWithOwner": "alice/faina", "isPrivate": False}), ""
            return 1, "", "unexpected"

        res = run_gh_data_wizard(
            self.root,
            repo_name="faina",
            prompt_fn=lambda _p: "y",
            printer=lambda _m: None,
            run_capture=fake_capture,
            which_fn=lambda _b: "/usr/bin/gh",
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "repo_is_public")

    def test_links_existing_private_repo_on_second_device(self) -> None:
        def fake_capture(cmd, cwd=None, timeout=20):
            if cmd[:3] == ["gh", "auth", "status"]:
                return 0, "Logged in", ""
            if cmd[:3] == ["gh", "auth", "setup-git"]:
                return 0, "", ""
            if cmd[:3] == ["gh", "api", "user"]:
                return 0, json.dumps({"login": "alice", "id": 12345}), ""
            if cmd[:3] == ["git", "config", "--global"]:
                return 0, "alice", ""
            if cmd[:3] == ["gh", "repo", "view"]:
                return 0, json.dumps({"nameWithOwner": "alice/faina-data", "isPrivate": True}), ""
            return 1, "", ""

        with patch("core.gh_wizard.connect_data_repo", return_value={"ok": True, "status": "cloned", "message": "Cloned!"}) as m_conn:
            res = run_gh_data_wizard(
                self.root,
                prompt_fn=lambda p: "" if "repo name" in p else "y",
                printer=lambda _m: None,
                run_capture=fake_capture,
                which_fn=lambda _b: "/usr/bin/gh",
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["status"], "linked_existing")
            self.assertEqual(res["repo"], "alice/faina-data")
            m_conn.assert_called_once_with("https://github.com/alice/faina-data.git", root=self.root.resolve())

    def test_creates_new_private_repo_and_sets_noreply_git_identity(self) -> None:
        calls: list[list[str]] = []

        def fake_capture(cmd, cwd=None, timeout=20):
            calls.append(cmd)
            if cmd[:3] == ["gh", "auth", "status"]:
                return 1, "", "not logged in"
            if cmd[:3] == ["gh", "auth", "setup-git"]:
                return 0, "", ""
            if cmd[:3] == ["gh", "api", "user"]:
                return 0, json.dumps({"login": "clint", "id": 9999}), ""
            if cmd[:4] == ["git", "config", "--global", "user.name"] and len(cmd) == 4:
                return 1, "", ""
            if cmd[:4] == ["git", "config", "--global", "user.email"] and len(cmd) == 4:
                return 1, "", ""
            if cmd[:3] == ["git", "config", "--global"]:
                return 0, "", ""
            if cmd[:3] == ["gh", "repo", "view"]:
                return 1, "", "Not Found"
            if cmd[:3] == ["gh", "repo", "create"]:
                return 0, "https://github.com/clint/faina-data", ""
            return 0, "", ""

        interactive_calls: list[list[str]] = []

        def fake_interactive(cmd, cwd=None):
            interactive_calls.append(cmd)
            return 0

        with (
            patch("core.gh_wizard.ensure_data_repo_initialized"),
            patch("core.gh_wizard.connect_data_repo", return_value={"ok": True, "message": "Connected."}),
            patch("core.gh_wizard.sync_update", return_value={"ok": True, "message": "Pushed."}),
        ):
            res = run_gh_data_wizard(
                self.root,
                prompt_fn=lambda p: "" if "repo name" in p else "y",
                printer=lambda _m: None,
                run_capture=fake_capture,
                run_interactive=fake_interactive,
                which_fn=lambda _b: "/usr/bin/gh",
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["status"], "created_and_synced")
            self.assertIn(["gh", "auth", "login", "--web", "--git-protocol", "https"], interactive_calls)
            self.assertTrue(any(c[:4] == ["gh", "repo", "create", "clint/faina-data"] and "--private" in c for c in calls))
            self.assertIn(["git", "config", "--global", "user.email", "9999+clint@users.noreply.github.com"], calls)


if __name__ == "__main__":
    unittest.main()
