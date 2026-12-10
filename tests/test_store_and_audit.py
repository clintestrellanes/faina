"""Unit tests for FAINA LedgerStore, InboxStore, CSV I/O, and Audit Log."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.audit import read_audit_entries, validate_audit_file
from core.inbox import InboxStore
from core.models import compute_day_of_week, validate_ledger_dict, validate_queue_dict
from core.store import LedgerStore


class TestStoreInboxAndAudit(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = LedgerStore(self.root)
        self.inbox = InboxStore(self.root)
        self.store.ensure_initialized()
        self.inbox.ensure_initialized()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_year_and_month_set_full_crud(self) -> None:
        y = self.store.create_year(2026, annual_budget=120000, notes="Grad year")
        self.assertEqual(y["year"], 2026)
        self.assertEqual(y["annual_budget"], 120000.0)

        y_upd = self.store.update_year(2026, annual_budget=150000, notes="Updated")
        self.assertEqual(y_upd["annual_budget"], 150000.0)

        m = self.store.create_month(2026, 12, budget_limit=10000, notes="December")
        self.assertEqual(m["key"], "2026-12")
        self.assertEqual(m["label"], "December 2026")

        m_upd = self.store.update_month("2026-12", budget_limit=12500)
        self.assertEqual(m_upd["budget_limit"], 12500.0)

        # Empty month/year can be soft-deleted and restored
        self.store.delete_month("2026-12")
        self.assertEqual(len(self.store.list_months()), 0)
        self.store.restore_month("2026-12")
        self.assertEqual(len(self.store.list_months()), 1)

        self.store.delete_year(2026)
        self.assertEqual(len(self.store.list_years()), 0)
        self.store.restore_year(2026)
        self.assertEqual(len(self.store.list_years()), 1)

    def test_expense_full_crud_day_of_week_and_undo(self) -> None:
        exp = self.store.create_expense(
            date="2026-12-10",
            item="Jollibee Lunch",
            category="Food & Dining",
            type_mode="Need",
            payment_method="GCash",
            amount="₱145.50",
            notes="With team",
            actor="user-cli",
            device="pc",
        )
        self.assertEqual(exp["day_of_week"], "Thursday")
        self.assertEqual(exp["amount"], 145.5)
        self.assertEqual(exp["month_key"], "2026-12")

        # Parent Year & Month auto-created
        self.assertEqual(len(self.store.list_years()), 1)
        self.assertEqual(len(self.store.list_months(2026)), 1)

        # Prefix ID resolution + edit recomputes day_of_week
        short_id = exp["id"].removeprefix("exp_")[:6]
        updated = self.store.update_expense(
            short_id,
            {"date": "2026-12-11", "amount": 200, "item": "Jollibee Dinner"},
            actor="user-web",
        )
        self.assertEqual(updated["day_of_week"], "Friday")
        self.assertEqual(updated["amount"], 200.0)
        self.assertEqual(updated["item"], "Jollibee Dinner")

        # Soft delete & restore
        self.store.delete_expense(short_id)
        self.assertEqual(len(self.store.list_expenses()), 0)
        self.store.restore_expense(short_id)
        self.assertEqual(len(self.store.list_expenses()), 1)

        # Audit log captured create, update, delete, restore
        actions = [e["action"] for e in read_audit_entries(self.root, newest_first=False)]
        self.assertIn("EXPENSE_CREATE", actions)
        self.assertIn("EXPENSE_UPDATE", actions)
        self.assertIn("EXPENSE_DELETE", actions)
        self.assertIn("EXPENSE_RESTORE", actions)
        self.assertEqual(validate_audit_file(self.root / "data" / "audit_log.jsonl"), [])
        self.assertEqual(validate_ledger_dict(self.store.load()), [])

    def test_inbox_full_crud_and_ai_digest_removal(self) -> None:
        self.inbox.set_ai_message("These are from October 2025", actor="user-web", device="phone")
        self.assertEqual(self.inbox.get_ai_message()["text"], "These are from October 2025")

        created = self.inbox.add_items(
            "145 jollibee lunch gcash\n25 jeep fare cash\n95 iced coffee maya",
            context="Year 2025, Oct 12",
            split_lines=True,
            actor="user-web",
            device="phone",
        )
        self.assertEqual(len(created), 3)
        self.assertEqual(created[0]["context"], "Year 2025, Oct 12")
        self.assertEqual(len(self.inbox.list_active_items()), 3)

        # Manual edit (text + context) & delete on Quick List
        edited = self.inbox.update_item(
            created[0]["id"],
            "150 jollibee lunch gcash",
            context="Year 2025, Oct 13",
            actor="user-web",
        )
        self.assertEqual(edited["text"], "150 jollibee lunch gcash")
        self.assertEqual(edited["context"], "Year 2025, Oct 13")
        self.inbox.delete_item(created[2]["id"], actor="user-web")
        self.assertEqual(len(self.inbox.list_active_items()), 2)

        # Also test loose .txt file discovery & removal on digest
        (self.root / "data" / "inbox" / "outside.txt").write_text("40 water cash\n", encoding="utf-8")
        self.assertEqual(len(self.inbox.list_active_items()), 3)

        # Digest & auto-remove remaining items + pinned AI message
        exp = self.store.create_expense(
            date="2025-10-13",
            item="Jollibee Lunch",
            category="Food & Dining",
            type_mode="Need",
            payment_method="GCash",
            amount=150,
            source="ai-digest",
            actor="agy-agent",
        )
        res = self.inbox.mark_digested(
            all_active=True,
            expense_ids=[exp["id"]],
            actor="agy-agent",
            device="pc",
        )
        self.assertEqual(res["digested_queue_count"], 2)
        self.assertEqual(res["digested_txt_count"], 1)
        self.assertTrue(res["cleared_ai_message"])
        self.assertEqual(self.inbox.get_ai_message()["text"], "")
        self.assertEqual(len(self.inbox.list_active_items()), 0)
        self.assertFalse((self.root / "data" / "inbox" / "outside.txt").exists())

        digest_evts = read_audit_entries(self.root, action="INBOX_DIGEST")
        self.assertEqual(len(digest_evts), 1)
        self.assertEqual(digest_evts[0]["before"]["ai_message"], "These are from October 2025")
        self.assertIn(exp["id"], digest_evts[0]["after"]["expense_ids"])
        self.assertEqual(validate_queue_dict(self.inbox.load()), [])

    def test_csv_roundtrip_and_summary(self) -> None:
        self.store.create_month(2026, 12, budget_limit=1000)
        self.store.create_expense(
            date="2026-12-07",
            item="Groceries",
            category="Groceries",
            type_mode="Need",
            payment_method="Debit Card",
            amount=450.25,
        )
        self.store.create_expense(
            date="2026-12-10",
            item="Coffee",
            category="Food & Dining",
            type_mode="Want",
            payment_method="GCash",
            amount=120,
        )

        csv_text = self.store.export_csv()
        self.assertIn("Date,Item / Description,Category,Type / Mode,Payment Method,Amount,Day of the Week", csv_text)
        self.assertIn(compute_day_of_week("2026-12-07"), csv_text)

        # Import into a fresh store
        with tempfile.TemporaryDirectory() as other_dir:
            s2 = LedgerStore(other_dir)
            s2.ensure_initialized()
            imp = s2.import_csv(csv_text, is_raw_text=True)
            self.assertEqual(imp["imported"], 2)
            self.assertEqual(imp["errors"], [])

            # Re-import skips duplicates
            imp2 = s2.import_csv(csv_text, is_raw_text=True)
            self.assertEqual(imp2["imported"], 0)
            self.assertEqual(imp2["skipped"], 2)

            summ = s2.summarize(month_key="2026-12")
            self.assertEqual(summ["total_amount"], 570.25)
            self.assertEqual(summ["count"], 2)


if __name__ == "__main__":
    unittest.main()
