"""Integration tests for FAINA's local HTTP + full CRUD REST API server."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from core.inbox import InboxStore
from core.server import create_server
from core.store import LedgerStore


class TestServerAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        LedgerStore(self.root).ensure_initialized()
        InboxStore(self.root).ensure_initialized()

        # Copy static web assets symlink or point to real web? Check index serving against repo root too
        real_web = Path(__file__).resolve().parent.parent / "web"
        (self.root / "web").symlink_to(real_web)

        self.httpd = create_server("127.0.0.1", 0, root=self.root)
        self.port = self.httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=3)
        self.tmp.cleanup()

    def _req(self, method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read().decode("utf-8")
            ct = resp.headers.get("Content-Type", "")
            return resp.status, (json.loads(raw) if "application/json" in ct else raw)

    def test_static_dashboard_and_full_crud_endpoints(self) -> None:
        # 1. Static HTML serves FAINA title
        status, html = self._req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("FAINA — fAInancial Tracker", html)

        # 2. Year & Month Set CRUD
        status, y_res = self._req("POST", "/api/years", {"year": 2026, "annual_budget": 100000})
        self.assertEqual(status, 201)
        self.assertEqual(y_res["year"]["year"], 2026)

        status, m_res = self._req("POST", "/api/months", {"year": 2026, "month": 12, "budget_limit": 10000})
        self.assertEqual(status, 201)
        self.assertEqual(m_res["month"]["key"], "2026-12")

        # 3. Expense CRUD + Restore
        status, e_res = self._req(
            "POST",
            "/api/expenses",
            {
                "date": "2026-12-10",
                "item": "Ramen",
                "category": "Food & Dining",
                "type_mode": "Want",
                "payment_method": "GCash",
                "amount": 320,
            },
        )
        self.assertEqual(status, 201)
        exp_id = e_res["expense"]["id"]
        self.assertEqual(e_res["expense"]["day_of_week"], "Thursday")

        status, upd = self._req("PUT", f"/api/expenses/{exp_id}", {"amount": 350, "item": "Spicy Ramen"})
        self.assertEqual(status, 200)
        self.assertEqual(upd["expense"]["amount"], 350.0)

        status, _ = self._req("DELETE", f"/api/expenses/{exp_id}")
        self.assertEqual(status, 200)
        _, state_after_del = self._req("GET", "/api/state")
        self.assertEqual(len(state_after_del["expenses"]), 0)

        status, _ = self._req("POST", f"/api/expenses/{exp_id}/restore", {})
        self.assertEqual(status, 200)

        # 4. Quick Expense List (Inbox) CRUD + AI Context/Message + Manual Convert
        status, msg_res = self._req("POST", "/api/inbox", {"text": "", "context": "Year 2025 — Cebu trip"})
        self.assertEqual(status, 200)
        self.assertEqual(msg_res["ai_message"]["text"], "Year 2025 — Cebu trip")

        status, inb_res = self._req(
            "POST",
            "/api/inbox",
            {"text": "120 burger cash\n30 trike", "context": "Oct 2025", "split_lines": True},
        )
        self.assertEqual(status, 201)
        self.assertEqual(inb_res["count"], 2)
        self.assertEqual(inb_res["items"][0]["context"], "Oct 2025")
        first_id = inb_res["items"][0]["id"]
        second_id = inb_res["items"][1]["id"]

        status, ed_inb = self._req(
            "PUT",
            f"/api/inbox/{first_id}",
            {"text": "130 burger gcash", "context": "Oct 12, 2025"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(ed_inb["item"]["text"], "130 burger gcash")
        self.assertEqual(ed_inb["item"]["context"], "Oct 12, 2025")

        status, clr_msg = self._req("DELETE", "/api/inbox/message")
        self.assertEqual(status, 200)
        self.assertEqual(clr_msg["ai_message"]["text"], "")

        # Convert first item manually -> creates expense and removes item from queue
        status, conv = self._req(
            "POST",
            f"/api/inbox/{first_id}/convert",
            {
                "date": "2026-12-10",
                "item": "Burger",
                "category": "Food & Dining",
                "type_mode": "Want",
                "payment_method": "GCash",
                "amount": 130,
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(conv["converted_item_id"], first_id)

        # Delete second item -> inbox empty
        status, _ = self._req("DELETE", f"/api/inbox/{second_id}")
        self.assertEqual(status, 200)
        _, inb_list = self._req("GET", "/api/inbox")
        self.assertEqual(inb_list["count"], 0)

        # 5. CSV Export + Audit Log
        status, csv_text = self._req("GET", "/api/export/csv")
        self.assertEqual(status, 200)
        self.assertIn("Spicy Ramen", csv_text)
        self.assertIn("Burger", csv_text)

        status, audit_res = self._req("GET", "/api/audit")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(audit_res["count"], 6)

    def test_date_filter_preserves_monthly_timeline_graph_and_filters_ledger(self) -> None:
        _, html = self._req("GET", "/")
        self.assertIn('id="expenses-timeline-panel"', html)
        self.assertIn('id="chart-expenses-trend"', html)

        self._req(
            "POST",
            "/api/expenses",
            {
                "date": "2026-12-10",
                "item": "Morning Coffee",
                "category": "Food & Dining",
                "type_mode": "Want",
                "payment_method": "GCash",
                "amount": 120,
            },
        )
        self._req(
            "POST",
            "/api/expenses",
            {
                "date": "2026-12-10",
                "item": "Lunch",
                "category": "Food & Dining",
                "type_mode": "Need",
                "payment_method": "Cash",
                "amount": 180,
            },
        )
        self._req(
            "POST",
            "/api/expenses",
            {
                "date": "2026-12-12",
                "item": "Jeep Fare",
                "category": "Transportation",
                "type_mode": "Need",
                "payment_method": "Cash",
                "amount": 25,
            },
        )

        # Filtering /api/state by date filters ledger expenses while preserving full monthly by_date timeline
        status, st = self._req("GET", "/api/state?month=2026-12&date=2026-12-10")
        self.assertEqual(status, 200)
        self.assertEqual(len(st["expenses"]), 2)
        self.assertTrue(all(e["date"] == "2026-12-10" for e in st["expenses"]))
        self.assertEqual([r["date"] for r in st["summary"]["by_date"]], ["2026-12-10", "2026-12-12"])

        # Direct /api/expenses?date=... filtering
        status, exp_res = self._req("GET", "/api/expenses?date=2026-12-12")
        self.assertEqual(status, 200)
        self.assertEqual(exp_res["count"], 1)
        self.assertEqual(exp_res["expenses"][0]["item"], "Jeep Fare")


if __name__ == "__main__":
    unittest.main()
