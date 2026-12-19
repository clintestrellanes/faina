"""Zero-dependency local HTTP + full CRUD REST API server for FAINA."""

from __future__ import annotations

import json
import mimetypes
import shutil
import subprocess
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from core.audit import read_audit_entries
from core.config import get_device_config, get_paths, is_termux, local_today_iso
from core.inbox import InboxStore
from core.models import parse_month_key
from core.store import LedgerStore
from core.sync_engine import get_sync_status, sync_startup, sync_update


def make_handler(root: str | Path | None = None) -> type[BaseHTTPRequestHandler]:
    paths = get_paths(root)

    class FainaRequestHandler(BaseHTTPRequestHandler):
        server_version = "FAINA/1.0"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Keep terminal clean unless debugging
            pass

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_text(self, text: str, content_type: str, filename: str | None = None) -> None:
            body = text.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            if not raw.strip():
                return {}
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("Request body must be a JSON object.")
            return data

        def _serve_static(self, rel_path: str) -> None:
            clean = rel_path.lstrip("/") or "index.html"
            if clean == "":
                clean = "index.html"
            target = (paths.web_dir / clean).resolve()
            if not str(target).startswith(str(paths.web_dir.resolve())) or not target.is_file():
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            mime, _ = mimetypes.guess_type(str(target))
            ctype = mime or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                ctype += "; charset=utf-8"
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _query_param(self, qs: dict[str, list[str]], key: str) -> str | None:
            vals = qs.get(key)
            if not vals:
                return None
            val = vals[0].strip()
            return val if val else None

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            try:
                if not path.startswith("/api/"):
                    self._serve_static("index.html" if path in ("", "/") else path)
                    return

                store = LedgerStore(root)
                inbox = InboxStore(root)
                data = store.ensure_initialized()
                inbox.ensure_initialized()

                if path == "/api/state":
                    year_s = self._query_param(qs, "year")
                    year = int(year_s) if year_s else None
                    month_key = self._query_param(qs, "month")
                    if month_key:
                        year, _, month_key = parse_month_key(month_key)
                    date_filter = self._query_param(qs, "date")
                    filters = dict(
                        category=self._query_param(qs, "category"),
                        type_mode=self._query_param(qs, "type_mode"),
                        payment_method=self._query_param(qs, "payment_method"),
                        day_of_week=self._query_param(qs, "day_of_week"),
                        search=self._query_param(qs, "search"),
                    )
                    summary = store.summarize(year=year, month_key=month_key, **filters)
                    expenses = store.list_expenses(year=year, month_key=month_key, date=date_filter, **filters)
                    all_summary = store.summarize()
                    pending = inbox.list_active_items()
                    ai_message = inbox.get_ai_message()
                    self._send_json(
                        {
                            "currency": data.get("currency", "PHP"),
                            "currency_symbol": data.get("currency_symbol", "₱"),
                            "today": local_today_iso(),
                            "device": get_device_config(root),
                            "git": get_sync_status(root),
                            "metadata": data["metadata"],
                            "years": all_summary["by_year"],
                            "months": all_summary["by_month"],
                            "summary": summary,
                            "expenses": expenses,
                            "inbox": pending,
                            "inbox_ai_message": ai_message,
                        }
                    )
                    return

                if path == "/api/expenses":
                    year_s = self._query_param(qs, "year")
                    expenses = store.list_expenses(
                        year=int(year_s) if year_s else None,
                        month_key=self._query_param(qs, "month"),
                        date=self._query_param(qs, "date"),
                        category=self._query_param(qs, "category"),
                        type_mode=self._query_param(qs, "type_mode"),
                        payment_method=self._query_param(qs, "payment_method"),
                        day_of_week=self._query_param(qs, "day_of_week"),
                        search=self._query_param(qs, "search"),
                    )
                    self._send_json({"expenses": expenses, "count": len(expenses)})
                    return

                if path == "/api/inbox":
                    items = inbox.list_active_items()
                    self._send_json({"items": items, "count": len(items), "ai_message": inbox.get_ai_message()})
                    return

                if path == "/api/audit":
                    limit_s = self._query_param(qs, "limit")
                    entries = read_audit_entries(
                        root,
                        limit=int(limit_s) if limit_s else 80,
                        action=self._query_param(qs, "action"),
                        actor=self._query_param(qs, "actor"),
                        target_id=self._query_param(qs, "target_id"),
                        search=self._query_param(qs, "search"),
                    )
                    self._send_json({"entries": entries, "count": len(entries)})
                    return

                if path == "/api/export/csv":
                    year_s = self._query_param(qs, "year")
                    month_key = self._query_param(qs, "month")
                    csv_text = store.export_csv(
                        year=int(year_s) if year_s else None,
                        month_key=month_key,
                    )
                    suffix = month_key or year_s or "all"
                    self._send_text(csv_text, "text/csv; charset=utf-8", filename=f"faina-expenses-{suffix}.csv")
                    return

                self._send_json({"error": f"Unknown endpoint: {path}"}, HTTPStatus.NOT_FOUND)
            except (ValueError, KeyError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"error": f"Server error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
                store = LedgerStore(root)
                inbox = InboxStore(root)
                store.ensure_initialized()
                inbox.ensure_initialized()

                if path == "/api/expenses":
                    rec = store.create_expense(
                        date=body.get("date") or local_today_iso(),
                        item=body.get("item", ""),
                        category=body.get("category", "Miscellaneous"),
                        type_mode=body.get("type_mode", "Need"),
                        payment_method=body.get("payment_method", "Cash"),
                        amount=body.get("amount"),
                        notes=body.get("notes", ""),
                        source=body.get("source", "manual-web"),
                        actor="user-web",
                    )
                    self._send_json({"expense": rec}, HTTPStatus.CREATED)
                    return

                if path.startswith("/api/expenses/") and path.endswith("/restore"):
                    exp_id = urllib.parse.unquote(path[len("/api/expenses/") : -len("/restore")])
                    rec = store.restore_expense(exp_id, actor="user-web")
                    self._send_json({"expense": rec})
                    return

                if path == "/api/years":
                    rec = store.create_year(
                        int(body["year"]),
                        annual_budget=body.get("annual_budget"),
                        notes=body.get("notes", ""),
                        actor="user-web",
                    )
                    self._send_json({"year": rec}, HTTPStatus.CREATED)
                    return

                if path.startswith("/api/years/") and path.endswith("/restore"):
                    y = urllib.parse.unquote(path[len("/api/years/") : -len("/restore")])
                    rec = store.restore_year(y, actor="user-web")
                    self._send_json({"year": rec})
                    return

                if path == "/api/months":
                    if body.get("month_key"):
                        y, m, _ = parse_month_key(body["month_key"])
                    else:
                        y, m = int(body["year"]), int(body["month"])
                    rec = store.create_month(
                        y,
                        m,
                        budget_limit=body.get("budget_limit"),
                        notes=body.get("notes", ""),
                        actor="user-web",
                    )
                    self._send_json({"month": rec}, HTTPStatus.CREATED)
                    return

                if path.startswith("/api/months/") and path.endswith("/restore"):
                    mk = urllib.parse.unquote(path[len("/api/months/") : -len("/restore")])
                    rec = store.restore_month(mk, actor="user-web")
                    self._send_json({"month": rec})
                    return

                if path == "/api/metadata":
                    opts = store.add_metadata_option(body.get("field", ""), body.get("value", ""), actor="user-web")
                    self._send_json({"options": opts}, HTTPStatus.CREATED)
                    return

                if path == "/api/inbox":
                    raw_text = str(body.get("text", "")).strip()
                    ctx = str(body.get("context", "")).strip()
                    if not raw_text and ctx:
                        msg_obj = inbox.set_ai_message(ctx, actor="user-web")
                        self._send_json({"items": [], "count": 0, "ai_message": msg_obj}, HTTPStatus.OK)
                        return
                    created = inbox.add_items(
                        raw_text,
                        context=ctx,
                        split_lines=bool(body.get("split_lines", True)),
                        actor="user-web",
                    )
                    self._send_json(
                        {"items": created, "count": len(created), "ai_message": inbox.get_ai_message()},
                        HTTPStatus.CREATED,
                    )
                    return

                if path.startswith("/api/inbox/") and path.endswith("/convert"):
                    item_id = urllib.parse.unquote(path[len("/api/inbox/") : -len("/convert")])
                    rec = store.create_expense(
                        date=body.get("date") or local_today_iso(),
                        item=body.get("item", ""),
                        category=body.get("category", "Miscellaneous"),
                        type_mode=body.get("type_mode", "Need"),
                        payment_method=body.get("payment_method", "Cash"),
                        amount=body.get("amount"),
                        notes=body.get("notes", ""),
                        source="manual-web",
                        actor="user-web",
                    )
                    inbox.mark_digested(
                        item_ids=[item_id],
                        expense_ids=[rec["id"]],
                        clear_txt_files=False,
                        actor="user-web",
                    )
                    self._send_json({"expense": rec, "converted_item_id": item_id}, HTTPStatus.CREATED)
                    return

                if path == "/api/import/csv":
                    res = store.import_csv(
                        body.get("csv_text", ""),
                        is_raw_text=True,
                        skip_duplicates=bool(body.get("skip_duplicates", True)),
                        actor="user-web",
                    )
                    self._send_json({k: v for k, v in res.items() if k != "records"})
                    return

                if path == "/api/sync/startup":
                    res = sync_startup(root, actor="sync-engine")
                    self._send_json(res, HTTPStatus.OK if res.get("ok") else HTTPStatus.CONFLICT)
                    return

                if path == "/api/sync/update":
                    res = sync_update(commit_message=body.get("message") or None, root=root, actor="user-web")
                    self._send_json(res, HTTPStatus.OK if res.get("ok") else HTTPStatus.CONFLICT)
                    return

                self._send_json({"error": f"Unknown endpoint: {path}"}, HTTPStatus.NOT_FOUND)
            except KeyError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"error": f"Server error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_PUT(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
                store = LedgerStore(root)
                inbox = InboxStore(root)

                if path.startswith("/api/expenses/"):
                    exp_id = urllib.parse.unquote(path[len("/api/expenses/") :])
                    rec = store.update_expense(exp_id, body, actor="user-web")
                    self._send_json({"expense": rec})
                    return

                if path.startswith("/api/years/"):
                    y = urllib.parse.unquote(path[len("/api/years/") :])
                    rec = store.update_year(
                        y,
                        annual_budget=body["annual_budget"] if "annual_budget" in body else "__UNSET__",
                        notes=body.get("notes"),
                        actor="user-web",
                    )
                    self._send_json({"year": rec})
                    return

                if path.startswith("/api/months/"):
                    mk = urllib.parse.unquote(path[len("/api/months/") :])
                    rec = store.update_month(
                        mk,
                        budget_limit=body["budget_limit"] if "budget_limit" in body else "__UNSET__",
                        notes=body.get("notes"),
                        actor="user-web",
                    )
                    self._send_json({"month": rec})
                    return

                if path == "/api/inbox/message":
                    msg_obj = inbox.set_ai_message(body.get("text", ""), actor="user-web")
                    self._send_json({"ai_message": msg_obj})
                    return

                if path.startswith("/api/inbox/"):
                    iid = urllib.parse.unquote(path[len("/api/inbox/") :])
                    ctx = body.get("context") if "context" in body else None
                    rec = inbox.update_item(iid, body.get("text", ""), context=ctx, actor="user-web")
                    self._send_json({"item": rec})
                    return

                self._send_json({"error": f"Unknown endpoint: {path}"}, HTTPStatus.NOT_FOUND)
            except KeyError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"error": f"Server error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                store = LedgerStore(root)
                inbox = InboxStore(root)

                if path.startswith("/api/expenses/"):
                    exp_id = urllib.parse.unquote(path[len("/api/expenses/") :])
                    rec = store.delete_expense(exp_id, actor="user-web")
                    self._send_json({"expense": rec})
                    return

                if path.startswith("/api/years/"):
                    y = urllib.parse.unquote(path[len("/api/years/") :])
                    rec = store.delete_year(y, actor="user-web")
                    self._send_json({"year": rec})
                    return

                if path.startswith("/api/months/"):
                    mk = urllib.parse.unquote(path[len("/api/months/") :])
                    rec = store.delete_month(mk, actor="user-web")
                    self._send_json({"month": rec})
                    return

                if path == "/api/metadata":
                    body = self._read_json_body()
                    opts = store.remove_metadata_option(body.get("field", ""), body.get("value", ""), actor="user-web")
                    self._send_json({"options": opts})
                    return

                if path == "/api/inbox/message":
                    msg_obj = inbox.set_ai_message("", actor="user-web")
                    self._send_json({"ai_message": msg_obj})
                    return

                if path == "/api/inbox":
                    res = inbox.clear_all(actor="user-web")
                    self._send_json(res)
                    return

                if path.startswith("/api/inbox/"):
                    iid = urllib.parse.unquote(path[len("/api/inbox/") :])
                    rec = inbox.delete_item(iid, actor="user-web")
                    self._send_json({"item": rec})
                    return

                self._send_json({"error": f"Unknown endpoint: {path}"}, HTTPStatus.NOT_FOUND)
            except KeyError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"error": f"Server error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    return FainaRequestHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    root: str | Path | None = None,
) -> ThreadingHTTPServer:
    handler_cls = make_handler(root)
    return ThreadingHTTPServer((host, int(port)), handler_cls)


def run_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    open_browser: bool = False,
    root: str | Path | None = None,
) -> None:
    httpd = create_server(host, port, root=root)
    actual_port = httpd.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"\n  FAINA — fAInancial Tracker Dashboard running at:\n  -> {url}\n  Press Ctrl+C to stop.\n")
    if open_browser:
        try:
            if is_termux() and shutil.which("termux-open-url"):
                subprocess.Popen(["termux-open-url", url])
            else:
                webbrowser.open(url)
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  FAINA server stopped.")
    finally:
        httpd.server_close()
