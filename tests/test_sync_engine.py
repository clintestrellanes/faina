"""End-to-end 2-device tests for FAINA's nested private `data/` repo sync & app upgrade."""

from __future__ import annotations

import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from core.audit import read_audit_entries
from core.config import save_device_config
from core.inbox import InboxStore
from core.store import LedgerStore
from core.sync_engine import (
    connect_data_repo,
    ensure_data_repo_initialized,
    sync_startup,
    sync_update,
    upgrade_app,
)


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True)
    return proc.stdout


class TestNestedDataRepoSync(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.data_origin = base / "faina-data.git"
        self.pc_app = base / "sim_pc_faina"
        self.phone_app = base / "sim_phone_faina"

        self.data_origin.mkdir()
        _git(self.data_origin, "init", "--bare", "-b", "main")

        # Initialize PC app folder + nested private data/ repo
        self.pc_app.mkdir()
        save_device_config("pc-test", root=self.pc_app)
        ensure_data_repo_initialized(root=self.pc_app)
        _git(self.pc_app / "data", "config", "user.email", "pc@faina.test")
        _git(self.pc_app / "data", "config", "user.name", "PC Test")
        res_pc_conn = connect_data_repo(str(self.data_origin), root=self.pc_app)
        self.assertTrue(res_pc_conn["ok"])
        self.assertTrue(sync_update("seed private vault", root=self.pc_app)["ok"])

        # Initialize Phone app folder & connect same private data repo (auto-clones into phone/data/)
        self.phone_app.mkdir()
        save_device_config("phone-test", root=self.phone_app)
        res_ph_conn = connect_data_repo(str(self.data_origin), root=self.phone_app)
        self.assertTrue(res_ph_conn["ok"])
        self.assertEqual(res_ph_conn["status"], "cloned")
        _git(self.phone_app / "data", "config", "user.email", "phone@faina.test")
        _git(self.phone_app / "data", "config", "user.name", "Phone Test")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_concurrent_offline_additions_merge_without_conflicts(self) -> None:
        LedgerStore(self.pc_app).create_expense(
            date="2026-12-10", item="PC Fiber Bill", category="Bills & Utilities",
            type_mode="Fixed", payment_method="Bank Transfer", amount=1699, device="pc-test",
        )
        LedgerStore(self.phone_app).create_expense(
            date="2026-12-10", item="Jeep Fare", category="Transportation",
            type_mode="Need", payment_method="Cash", amount=25, device="phone-test",
        )

        self.assertTrue(sync_update("pc bill", root=self.pc_app)["ok"])
        r_ph = sync_update("phone fare", root=self.phone_app)
        self.assertTrue(r_ph["ok"])
        self.assertTrue(r_ph["pushed"])
        self.assertTrue(sync_startup(root=self.pc_app)["ok"])

        pc_items = {e["item"] for e in LedgerStore(self.pc_app).list_expenses()}
        ph_items = {e["item"] for e in LedgerStore(self.phone_app).list_expenses()}
        self.assertEqual(pc_items, {"PC Fiber Bill", "Jeep Fare"})
        self.assertEqual(ph_items, {"PC Fiber Bill", "Jeep Fare"})

    def test_concurrent_edit_lww_and_conflict_audit(self) -> None:
        exp = LedgerStore(self.pc_app).create_expense(
            date="2026-12-10", item="Coffee", category="Food & Dining",
            type_mode="Want", payment_method="Cash", amount=100, device="pc-test",
        )
        self.assertTrue(sync_update("seed coffee", root=self.pc_app)["ok"])
        self.assertTrue(sync_startup(root=self.phone_app)["ok"])

        LedgerStore(self.pc_app).update_expense(exp["id"], {"amount": 110, "item": "Coffee PC"}, device="pc-test")
        time.sleep(0.02)
        LedgerStore(self.phone_app).update_expense(exp["id"], {"amount": 135, "item": "Coffee Phone"}, device="phone-test")

        self.assertTrue(sync_update("pc edit", root=self.pc_app)["ok"])
        self.assertTrue(sync_update("phone edit", root=self.phone_app)["ok"])
        self.assertTrue(sync_startup(root=self.pc_app)["ok"])

        self.assertEqual(LedgerStore(self.pc_app).get_expense(exp["id"])["amount"], 135.0)
        self.assertEqual(LedgerStore(self.phone_app).get_expense(exp["id"])["amount"], 135.0)

        conflicts = read_audit_entries(self.pc_app, action="CONFLICT_RESOLVED")
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["before"]["amount"], 110.0)
        self.assertEqual(conflicts[0]["after"]["amount"], 135.0)

    def test_phone_quick_list_with_ai_message_to_pc_digest_and_offline_addition(self) -> None:
        InboxStore(self.phone_app).set_ai_message("Year 2025, Oct expenses", actor="user-web", device="phone-test")
        ph_items = InboxStore(self.phone_app).add_items(
            "145 jollibee lunch gcash\n25 jeep cash",
            context="Oct 12, 2025",
            actor="user-web",
            device="phone-test",
        )
        self.assertTrue(sync_update("phone saved list", root=self.phone_app)["ok"])

        self.assertTrue(sync_startup(root=self.pc_app)["ok"])
        self.assertEqual(InboxStore(self.pc_app).get_ai_message()["text"], "Year 2025, Oct expenses")
        self.assertEqual(len(InboxStore(self.pc_app).list_active_items()), 2)

        e1 = LedgerStore(self.pc_app).create_expense(
            date="2025-10-12", item="Jollibee Lunch", category="Food & Dining",
            type_mode="Need", payment_method="GCash", amount=145, source="ai-digest", actor="agy-agent",
        )
        e2 = LedgerStore(self.pc_app).create_expense(
            date="2025-10-12", item="Jeep Fare", category="Transportation",
            type_mode="Need", payment_method="Cash", amount=25, source="ai-digest", actor="agy-agent",
        )
        InboxStore(self.pc_app).mark_digested(
            item_ids=[ph_items[0]["id"], ph_items[1]["id"]],
            expense_ids=[e1["id"], e2["id"]],
            actor="agy-agent",
            device="pc-test",
        )
        self.assertEqual(InboxStore(self.pc_app).get_ai_message()["text"], "")
        self.assertTrue(sync_update("digest: 2 items", root=self.pc_app)["ok"])

        # Phone offline adds a brand new 3rd item
        new_offline = InboxStore(self.phone_app).add_items("80 milktea cash", actor="user-web", device="phone-test")

        # Sync both ways -> old 2 items + old AI message cleared on phone; new offline item preserved
        self.assertTrue(sync_update("phone sync", root=self.phone_app)["ok"])
        self.assertTrue(sync_startup(root=self.pc_app)["ok"])

        self.assertEqual([i["id"] for i in InboxStore(self.phone_app).list_active_items()], [new_offline[0]["id"]])
        self.assertEqual(InboxStore(self.phone_app).get_ai_message()["text"], "")
        self.assertEqual(len(LedgerStore(self.phone_app).list_expenses()), 2)
        self.assertEqual([i["id"] for i in InboxStore(self.pc_app).list_active_items()], [new_offline[0]["id"]])

    def test_soft_delete_tombstone_propagates_without_resurrection(self) -> None:
        exp = LedgerStore(self.pc_app).create_expense(
            date="2026-12-10", item="Mistake Entry", category="Miscellaneous",
            type_mode="Want", payment_method="Cash", amount=999, device="pc-test",
        )
        self.assertTrue(sync_update("add mistake", root=self.pc_app)["ok"])
        self.assertTrue(sync_startup(root=self.phone_app)["ok"])

        LedgerStore(self.phone_app).delete_expense(exp["id"], device="phone-test")
        LedgerStore(self.pc_app).create_expense(
            date="2026-12-10", item="Real Lunch", category="Food & Dining",
            type_mode="Need", payment_method="Cash", amount=120, device="pc-test",
        )

        self.assertTrue(sync_update("pc add", root=self.pc_app)["ok"])
        self.assertTrue(sync_update("phone delete", root=self.phone_app)["ok"])
        self.assertTrue(sync_startup(root=self.pc_app)["ok"])

        self.assertEqual([e["item"] for e in LedgerStore(self.pc_app).list_expenses()], ["Real Lunch"])
        self.assertEqual([e["item"] for e in LedgerStore(self.phone_app).list_expenses()], ["Real Lunch"])

    def test_app_upgrade_does_not_touch_nested_private_data(self) -> None:
        base = Path(self.tmp.name)
        app_origin = base / "public-faina.git"
        app_origin.mkdir()
        _git(app_origin, "init", "--bare", "-b", "main")

        dev_app = base / "dev_app"
        dev_app.mkdir()
        _git(dev_app, "init", "-b", "main")
        _git(dev_app, "config", "user.email", "dev@faina.test")
        _git(dev_app, "config", "user.name", "Dev")
        _git(dev_app, "remote", "add", "origin", str(app_origin))
        (dev_app / ".gitignore").write_text("data/\n.faina-device.json\n", encoding="utf-8")
        (dev_app / "VERSION").write_text("1.0.0\n", encoding="utf-8")
        _git(dev_app, "add", ".")
        _git(dev_app, "commit", "-m", "v1.0.0")
        _git(dev_app, "push", "-u", "origin", "main")

        # User clones public app & adds private expenses inside ignored data/
        user_app = base / "user_app"
        _git(base, "clone", str(app_origin), str(user_app))
        ensure_data_repo_initialized(root=user_app)
        LedgerStore(user_app).create_expense(
            date="2026-12-10", item="Private Rent", category="Bills & Utilities",
            type_mode="Fixed", payment_method="Bank Transfer", amount=8000,
        )

        # Upstream releases v1.1.0
        (dev_app / "VERSION").write_text("1.1.0\n", encoding="utf-8")
        _git(dev_app, "add", "VERSION")
        _git(dev_app, "commit", "-m", "v1.1.0")
        _git(dev_app, "push", "origin", "main")

        # User runs upgrade_app -> gets v1.1.0 cleanly, private data/ untouched!
        upg = upgrade_app(root=user_app)
        self.assertTrue(upg["ok"])
        self.assertEqual(upg["status"], "upgraded")
        self.assertEqual((user_app / "VERSION").read_text(encoding="utf-8").strip(), "1.1.0")
        self.assertEqual([e["item"] for e in LedgerStore(user_app).list_expenses()], ["Private Rent"])


if __name__ == "__main__":
    unittest.main()
