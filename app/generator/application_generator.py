"""Generate a controlled, template-driven FastAPI/SQLite web application.

The generator writes only fixed, reviewed templates plus JSON/SQL derived from a
validated ArchitecturePlan. It never executes generated code on the CodeCraft host.
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from app.config.settings import PROJECT_ROOT
from app.generator.sql_renderer import render_sqlite_ddl
from app.schemas.architecture_plan import ArchitecturePlan


class ApplicationGenerationError(RuntimeError):
    """Raised when a safe application project cannot be generated."""


@dataclass(frozen=True)
class GeneratedProject:
    project_dir: Path
    archive_path: Path
    file_count: int
    application_name: str


_BACKEND_DATABASE = r'''"""SQLite access for the generated application."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_DIR / "data" / "application.sqlite3"
DB_PATH = Path(os.getenv("CODECRAFT_DB_PATH", str(DEFAULT_DB_PATH))).resolve()
SCHEMA_PATH = PROJECT_DIR / "database_schema.sql"


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a configured connection and always close it after the operation."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_database() -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_connection() as connection:
        connection.executescript(schema)
'''


_BACKEND_MAIN = r'''"""Generated FastAPI application with metadata-driven CRUD endpoints.

The CRUD routes are generated from a validated CodeCraft application_config.json.
Only table/column identifiers from that validated configuration are interpolated;
all user-provided values are passed as SQLite parameters.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.database import get_connection, init_database

PROJECT_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = PROJECT_DIR / "frontend"
CONFIG_PATH = PROJECT_DIR / "application_config.json"
CONFIG: dict[str, Any] = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def quote_identifier(value: str) -> str:
    """Quote a validated snake_case identifier."""
    if not value.replace("_", "").isalnum() or not value[0].isalpha():
        raise ValueError(f"Unsafe SQL identifier: {value!r}")
    return '"' + value + '"'


def _cast_value(value: Any, field: dict[str, Any]) -> Any:
    if value is None:
        if not field["nullable"]:
            raise HTTPException(status_code=422, detail=f"{field['name']} is required.")
        return None
    if value == "" and field["nullable"]:
        return None

    logical_type = field["logical_type"]
    try:
        if logical_type == "integer":
            if isinstance(value, bool):
                raise ValueError
            return int(value)
        if logical_type == "number":
            if isinstance(value, bool):
                raise ValueError
            return float(value)
        if logical_type == "boolean":
            if isinstance(value, bool):
                return 1 if value else 0
            normalized = str(value).strip().lower()
            if normalized in {"1", "true", "yes", "on"}:
                return 1
            if normalized in {"0", "false", "no", "off"}:
                return 0
            raise ValueError
        return str(value)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=422,
            detail=f"Field '{field['name']}' must be a valid {logical_type} value.",
        ) from None


def _record_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _register_table_routes(app: FastAPI, table: dict[str, Any]) -> None:
    table_name = table["table_name"]
    table_sql = quote_identifier(table_name)
    columns = table["columns"]
    column_by_name = {column["name"]: column for column in columns}
    record_key = table["record_key"]
    uses_rowid = table["uses_rowid"]
    key_column = None if uses_rowid else column_by_name[record_key]

    create_fields = {
        column["name"]: column
        for column in columns
        if not (column["primary_key"] and column["autoincrement"])
    }
    update_fields = {
        column["name"]: column
        for column in columns
        if not column["primary_key"]
    }

    def clean_payload(payload: dict[str, Any], allowed: dict[str, Any], *, creating: bool) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="Request body must be a JSON object.")
        unknown = set(payload) - set(allowed)
        if unknown:
            raise HTTPException(status_code=422, detail=f"Unknown fields: {', '.join(sorted(unknown))}")
        cleaned: dict[str, Any] = {}
        for name, field in allowed.items():
            if name in payload:
                cleaned[name] = _cast_value(payload[name], field)
            elif creating and not field["nullable"] and not (
                field["primary_key"] and field["autoincrement"]
            ):
                raise HTTPException(status_code=422, detail=f"{name} is required.")
        if not creating and not cleaned:
            raise HTTPException(status_code=422, detail="Provide at least one editable field.")
        return cleaned

    def lookup_record(connection: sqlite3.Connection, record_id: str):
        if uses_rowid:
            try:
                lookup_value: Any = int(record_id)
            except ValueError:
                raise HTTPException(status_code=422, detail="Record ID must be an integer.") from None
            cursor = connection.execute(
                f"SELECT rowid AS _codecraft_id, * FROM {table_sql} WHERE rowid = ?",
                (lookup_value,),
            )
        else:
            lookup_value = record_id
            if key_column["sqlite_type"] == "INTEGER":
                try:
                    lookup_value = int(record_id)
                except ValueError:
                    raise HTTPException(status_code=422, detail="Record ID must be an integer.") from None
            cursor = connection.execute(
                f"SELECT * FROM {table_sql} WHERE {quote_identifier(record_key)} = ?",
                (lookup_value,),
            )
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"{table_name} record not found.")
        return row

    def list_records(
        q: str = Query(default="", description="Search across text fields"),
        limit: int = Query(default=100, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ):
        select_prefix = "rowid AS _codecraft_id, " if uses_rowid else ""
        sql = f"SELECT {select_prefix}* FROM {table_sql}"
        params: list[Any] = []
        searchable = table["search_fields"]
        if q.strip() and searchable:
            conditions = [f"CAST({quote_identifier(name)} AS TEXT) LIKE ?" for name in searchable]
            sql += " WHERE " + " OR ".join(conditions)
            params.extend([f"%{q.strip()}%"] * len(conditions))
        sql += f" LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        with get_connection() as connection:
            rows = connection.execute(sql, params).fetchall()
        return {"items": [_record_dict(row) for row in rows], "limit": limit, "offset": offset}

    def create_record(payload: dict[str, Any] = Body(...)):
        cleaned = clean_payload(payload, create_fields, creating=True)
        names = list(cleaned)
        try:
            with get_connection() as connection:
                if names:
                    placeholders = ", ".join("?" for _ in names)
                    columns_sql = ", ".join(quote_identifier(name) for name in names)
                    cursor = connection.execute(
                        f"INSERT INTO {table_sql} ({columns_sql}) VALUES ({placeholders})",
                        [cleaned[name] for name in names],
                    )
                else:
                    cursor = connection.execute(f"INSERT INTO {table_sql} DEFAULT VALUES")
                generated_id = cursor.lastrowid
                connection.commit()
                if uses_rowid:
                    row = connection.execute(
                        f"SELECT rowid AS _codecraft_id, * FROM {table_sql} WHERE rowid = ?",
                        (generated_id,),
                    ).fetchone()
                elif key_column["autoincrement"]:
                    row = connection.execute(
                        f"SELECT * FROM {table_sql} WHERE {quote_identifier(record_key)} = ?",
                        (generated_id,),
                    ).fetchone()
                else:
                    row = lookup_record(connection, str(cleaned[record_key]))
                return _record_dict(row)
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=409,
                detail="Database constraint failed. Check unique values and related records.",
            ) from None

    def get_record(record_id: str):
        with get_connection() as connection:
            return _record_dict(lookup_record(connection, record_id))

    def update_record(record_id: str, payload: dict[str, Any] = Body(...)):
        cleaned = clean_payload(payload, update_fields, creating=False)
        assignments = ", ".join(f"{quote_identifier(name)} = ?" for name in cleaned)
        values = list(cleaned.values())
        try:
            with get_connection() as connection:
                lookup_record(connection, record_id)
                if uses_rowid:
                    where_sql = "rowid = ?"
                    key_value: Any = int(record_id)
                else:
                    where_sql = f"{quote_identifier(record_key)} = ?"
                    key_value = record_id
                    if key_column["sqlite_type"] == "INTEGER":
                        key_value = int(record_id)
                connection.execute(
                    f"UPDATE {table_sql} SET {assignments} WHERE {where_sql}",
                    values + [key_value],
                )
                connection.commit()
                return _record_dict(lookup_record(connection, record_id))
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=409,
                detail="Database constraint failed. Check unique values and related records.",
            ) from None

    def delete_record(record_id: str):
        with get_connection() as connection:
            lookup_record(connection, record_id)
            if uses_rowid:
                connection.execute(f"DELETE FROM {table_sql} WHERE rowid = ?", (int(record_id),))
            else:
                key_value: Any = record_id
                if key_column["sqlite_type"] == "INTEGER":
                    key_value = int(record_id)
                connection.execute(
                    f"DELETE FROM {table_sql} WHERE {quote_identifier(record_key)} = ?",
                    (key_value,),
                )
            connection.commit()
        return {"deleted": True, "record_id": record_id}

    resource_path = f"/api/{table_name}"
    app.add_api_route(resource_path, list_records, methods=["GET"], name=f"list_{table_name}")
    app.add_api_route(
        resource_path,
        create_record,
        methods=["POST"],
        name=f"create_{table_name}",
        status_code=int(table.get("create_status_code", 200)),
    )
    app.add_api_route(f"{resource_path}/{{record_id}}", get_record, methods=["GET"], name=f"get_{table_name}")
    app.add_api_route(f"{resource_path}/{{record_id}}", update_record, methods=["PUT"], name=f"update_{table_name}")
    app.add_api_route(f"{resource_path}/{{record_id}}", delete_record, methods=["DELETE"], name=f"delete_{table_name}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_database()
    yield


app = FastAPI(title=CONFIG["application_name"], version="1.0.0", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=FRONTEND_DIR), name="assets")


@app.get("/api/health")
def health():
    return {"status": "ok", "application": CONFIG["application_name"]}


@app.get("/api/meta")
def metadata():
    return CONFIG


@app.get("/api/dashboard")
def dashboard():
    counts = {}
    with get_connection() as connection:
        for table in CONFIG["tables"]:
            table_name = table["table_name"]
            counts[table_name] = connection.execute(
                f"SELECT COUNT(*) AS total FROM {quote_identifier(table_name)}"
            ).fetchone()["total"]
    return {"counts": counts, "total_records": sum(counts.values())}


for _table in CONFIG["tables"]:
    _register_table_routes(app, _table)


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONTEND_DIR / "index.html")
'''

_FRONTEND_HTML = r'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="description" content="Generated by CodeCraft">
  <title>__APP_TITLE__</title>
  <link rel="stylesheet" href="/assets/style.css">
</head>
<body>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="brand"><span class="brand-mark">C</span><div><strong>__APP_TITLE__</strong><small>Generated with CodeCraft</small></div></div>
      <nav id="navigation" aria-label="Main navigation"><button class="nav-item active" data-view="dashboard">Overview</button></nav>
      <div class="sidebar-footer"><span class="status-dot"></span> Local application</div>
    </aside>
    <main class="main-content">
      <header class="topbar"><div><p class="eyebrow">WORKSPACE</p><h1 id="page-title">Overview</h1></div><span class="api-status" id="api-status">Checking API…</span></header>
      <section id="dashboard-view" class="view"></section>
      <section id="table-view" class="view hidden"></section>
      <div id="toast" class="toast" role="status" aria-live="polite"></div>
    </main>
  </div>
  <dialog id="record-dialog" class="record-dialog"></dialog>
  <script src="/assets/app.js" defer></script>
</body>
</html>
'''

_FRONTEND_CSS = r'''* { box-sizing: border-box; }
:root { font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #182230; background: #f4f6fa; font-synthesis: none; }
body { margin: 0; min-height: 100vh; }
button, input, select { font: inherit; }
button { cursor: pointer; }
.app-shell { min-height: 100vh; display: grid; grid-template-columns: 250px minmax(0, 1fr); }
.sidebar { background: #15263d; color: #f7f9fc; padding: 25px 16px; display: flex; flex-direction: column; min-height: 100vh; }
.brand { display: flex; align-items: center; gap: 11px; padding: 0 8px 30px; overflow-wrap: anywhere; }
.brand-mark { width: 38px; height: 38px; border-radius: 11px; background: #3977db; display: grid; place-items: center; font-weight: 800; font-size: 20px; flex: 0 0 auto; }
.brand strong { display: block; font-size: 14px; line-height: 1.4; }
.brand small { display: block; color: #aebdd0; font-size: 11px; margin-top: 3px; }
#navigation { display: grid; gap: 6px; }
.nav-item { border: 0; border-radius: 8px; background: transparent; text-align: left; color: #c5d1df; padding: 11px 12px; font-size: 13px; }
.nav-item:hover, .nav-item.active { background: #263d5b; color: white; }
.sidebar-footer { margin-top: auto; padding: 14px 8px 0; color: #afbdd0; font-size: 11px; display: flex; align-items: center; gap: 8px; }
.status-dot { width: 7px; height: 7px; border-radius: 50%; background: #4ac18a; }
.main-content { padding: 32px clamp(18px, 4vw, 54px); min-width: 0; }
.topbar { display: flex; align-items: center; justify-content: space-between; gap: 14px; margin-bottom: 28px; }
.eyebrow { margin: 0 0 5px; color: #77859a; font-size: 10px; font-weight: 800; letter-spacing: .12em; }
h1 { margin: 0; font-size: clamp(24px, 3vw, 32px); letter-spacing: -.04em; }
h2 { margin: 0 0 14px; font-size: 18px; }
h3 { margin: 0; font-size: 14px; }
.api-status { background: #e7f6ef; color: #16764b; padding: 7px 11px; border-radius: 20px; font-size: 11px; white-space: nowrap; }
.view { max-width: 1280px; }
.hidden { display: none !important; }
.summary-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 14px; margin-bottom: 24px; }
.summary-card, .panel, .table-card { background: #fff; border: 1px solid #e5eaf1; border-radius: 13px; box-shadow: 0 3px 12px rgba(22, 38, 61, .035); }
.summary-card { padding: 19px; }
.summary-card span { color: #718096; font-size: 12px; }
.summary-card strong { display: block; margin-top: 8px; font-size: 27px; letter-spacing: -.04em; }
.panel { padding: 22px; }
.panel p { margin: 8px 0 0; color: #69788d; line-height: 1.6; font-size: 13px; }
.table-toolbar { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; margin-bottom: 16px; }
.toolbar-actions { display: flex; flex-wrap: wrap; gap: 9px; }
.search-input, .field-control { border: 1px solid #dce3ed; background: white; border-radius: 8px; padding: 10px 12px; color: #182230; min-width: 190px; outline: none; }
.search-input:focus, .field-control:focus { border-color: #3977db; box-shadow: 0 0 0 3px rgba(57, 119, 219, .12); }
.btn { border: 0; border-radius: 8px; padding: 10px 14px; font-size: 12px; font-weight: 700; }
.btn-primary { color: white; background: #2868cf; }
.btn-primary:hover { background: #1d56b2; }
.btn-light { color: #35445a; background: #eef2f7; }
.btn-danger { color: #a42b35; background: #fff0f0; }
.table-card { overflow: hidden; }
.table-scroll { width: 100%; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; min-width: 560px; }
th, td { padding: 13px 15px; text-align: left; border-bottom: 1px solid #edf0f4; font-size: 12px; vertical-align: middle; }
th { background: #f8fafc; color: #64748b; font-size: 10px; text-transform: uppercase; letter-spacing: .07em; }
td { color: #344256; }
tr:last-child td { border-bottom: 0; }
.row-actions { display: flex; gap: 6px; }
.row-actions button { border: 0; border-radius: 6px; padding: 6px 8px; font-size: 10px; }
.empty-state { padding: 34px 18px; text-align: center; color: #718096; font-size: 13px; }
.record-dialog { width: min(620px, calc(100% - 28px)); max-height: 88vh; border: 0; border-radius: 15px; padding: 0; box-shadow: 0 22px 70px rgba(10, 20, 36, .25); }
.record-dialog::backdrop { background: rgba(14, 25, 42, .52); }
.dialog-inner { padding: 24px; }
.dialog-header { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 18px; }
.dialog-close { border: 0; background: #eef2f7; border-radius: 7px; padding: 7px 10px; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.form-field { display: grid; gap: 6px; }
.form-field label { color: #526176; font-size: 11px; font-weight: 700; }
.form-field .field-control { width: 100%; min-width: 0; }
.dialog-actions { display: flex; justify-content: flex-end; gap: 9px; margin-top: 22px; }
.toast { position: fixed; right: 22px; bottom: 22px; max-width: min(420px, calc(100% - 44px)); padding: 12px 16px; border-radius: 9px; color: white; background: #263d5b; font-size: 12px; opacity: 0; transform: translateY(8px); pointer-events: none; transition: .2s ease; }
.toast.show { opacity: 1; transform: translateY(0); }
.toast.error { background: #9e3039; }
@media (max-width: 760px) { .app-shell { grid-template-columns: 1fr; } .sidebar { min-height: auto; padding: 14px; } .brand { padding: 0 4px 12px; } #navigation { display: flex; overflow-x: auto; } .nav-item { white-space: nowrap; } .sidebar-footer { display: none; } .main-content { padding: 23px 15px; } .form-grid { grid-template-columns: 1fr; } }
'''

_FRONTEND_JS = r'''let APP_META = null;
let CURRENT_TABLE = null;
const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
const api = async (url, options = {}) => {
  const response = await fetch(url, {headers: {"Content-Type": "application/json", ...(options.headers || {})}, ...options});
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || `Request failed (${response.status})`);
  return body;
};
function notify(message, isError = false) {
  const toast = $("#toast"); toast.textContent = message; toast.className = `toast show${isError ? " error" : ""}`;
  window.setTimeout(() => toast.className = "toast", 2800);
}
function displayName(value) { return String(value || "").replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase()); }
function getTable(name) { return APP_META.tables.find(table => table.table_name === name); }
function getRecordId(table, record) { return table.uses_rowid ? record._codecraft_id : record[table.record_key]; }
function setActiveNav(view) {
  document.querySelectorAll(".nav-item").forEach(button => button.classList.toggle("active", button.dataset.view === view));
}
async function showDashboard() {
  CURRENT_TABLE = null; setActiveNav("dashboard"); $("#page-title").textContent = "Overview";
  $("#table-view").classList.add("hidden"); $("#dashboard-view").classList.remove("hidden");
  const data = await api("/api/dashboard");
  const cards = APP_META.tables.map(table => `<article class="summary-card"><span>${escapeHtml(table.display_name)}</span><strong>${data.counts[table.table_name] ?? 0}</strong></article>`).join("");
  $("#dashboard-view").innerHTML = `<div class="summary-grid"><article class="summary-card"><span>Total records</span><strong>${data.total_records}</strong></article>${cards}</div><section class="panel"><h2>Welcome to ${escapeHtml(APP_META.application_name)}</h2><p>${escapeHtml(APP_META.description || "Manage your application data from this dashboard.")}</p><p>Choose a section from the navigation to create, search, update or delete records.</p></section>`;
}
async function showTable(tableName, query = "") {
  const table = getTable(tableName); if (!table) return;
  CURRENT_TABLE = tableName; setActiveNav(tableName); $("#page-title").textContent = table.display_name;
  $("#dashboard-view").classList.add("hidden"); $("#table-view").classList.remove("hidden");
  $("#table-view").innerHTML = `<div class="table-toolbar"><div><h2>${escapeHtml(table.display_name)}</h2><p class="eyebrow">${escapeHtml(table.description || "Manage records")}</p></div><div class="toolbar-actions"><input id="table-search" class="search-input" type="search" placeholder="Search records…" value="${escapeHtml(query)}"><button id="add-record" class="btn btn-primary">+ Add record</button></div></div><div id="records-container" class="table-card"><div class="empty-state">Loading records…</div></div>`;
  $("#add-record").addEventListener("click", () => openRecordForm(tableName));
  const search = $("#table-search"); let debounce;
  search.addEventListener("input", () => { window.clearTimeout(debounce); debounce = window.setTimeout(() => loadTableRows(tableName, search.value), 250); });
  await loadTableRows(tableName, query);
}
async function loadTableRows(tableName, query = "") {
  const table = getTable(tableName);
  try {
    const data = await api(`/api/${encodeURIComponent(tableName)}?q=${encodeURIComponent(query)}&limit=250`);
    const columns = table.columns.filter(column => !column.autoincrement || !column.primary_key).slice(0, 7);
    const header = columns.map(column => `<th>${escapeHtml(displayName(column.name))}</th>`).join("");
    const rows = data.items.map(record => {
      const id = getRecordId(table, record);
      const cells = columns.map(column => `<td>${escapeHtml(record[column.name])}</td>`).join("");
      return `<tr>${cells}<td><div class="row-actions"><button class="btn-light" data-action="edit" data-id="${escapeHtml(id)}">Edit</button><button class="btn-danger" data-action="delete" data-id="${escapeHtml(id)}">Delete</button></div></td></tr>`;
    }).join("");
    $("#records-container").innerHTML = data.items.length ? `<div class="table-scroll"><table><thead><tr>${header}<th>Actions</th></tr></thead><tbody>${rows}</tbody></table></div>` : `<div class="empty-state">No records found. Use “Add record” to create the first one.</div>`;
    $("#records-container").querySelectorAll("[data-action]").forEach(button => button.addEventListener("click", async () => {
      if (button.dataset.action === "edit") {
        const record = await api(`/api/${encodeURIComponent(tableName)}/${encodeURIComponent(button.dataset.id)}`);
        await openRecordForm(tableName, record);
      } else if (window.confirm("Delete this record? This action cannot be undone.")) {
        try { await api(`/api/${encodeURIComponent(tableName)}/${encodeURIComponent(button.dataset.id)}`, {method: "DELETE"}); notify("Record deleted."); await loadTableRows(tableName, query); }
        catch (error) { notify(error.message, true); }
      }
    }));
  } catch (error) { $("#records-container").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`; }
}
async function openRecordForm(tableName, existing = null) {
  const table = getTable(tableName); const dialog = $("#record-dialog"); const fields = existing ? table.update_fields : table.create_fields;
  const inputHtml = fields.map(field => `<div class="form-field"><label for="field-${escapeHtml(field.name)}">${escapeHtml(displayName(field.name))}${field.required ? " *" : ""}</label><div id="control-${escapeHtml(field.name)}">${field.foreign_key_table ? `<select class="field-control" id="field-${escapeHtml(field.name)}" name="${escapeHtml(field.name)}" ${field.required ? "required" : ""}><option value="">Loading options…</option></select>` : field.logical_type === "boolean" ? `<select class="field-control" id="field-${escapeHtml(field.name)}" name="${escapeHtml(field.name)}"><option value="false">No</option><option value="true">Yes</option></select>` : `<input class="field-control" id="field-${escapeHtml(field.name)}" name="${escapeHtml(field.name)}" type="${field.logical_type === "integer" || field.logical_type === "number" ? "number" : field.logical_type === "date" ? "date" : field.logical_type === "datetime" ? "datetime-local" : "text"}" ${field.logical_type === "number" ? "step=any" : ""} ${field.required ? "required" : ""}>`}</div></div>`).join("");
  dialog.innerHTML = `<form id="record-form" class="dialog-inner"><div class="dialog-header"><h2>${existing ? "Edit" : "Add"} ${escapeHtml(table.display_name)}</h2><button type="button" class="dialog-close" id="close-dialog">✕</button></div><div class="form-grid">${inputHtml || "<p>No editable fields are defined for this table.</p>"}</div><div class="dialog-actions"><button type="button" class="btn btn-light" id="cancel-dialog">Cancel</button><button type="submit" class="btn btn-primary">${existing ? "Save changes" : "Create record"}</button></div></form>`;
  dialog.querySelectorAll("#close-dialog, #cancel-dialog").forEach(button => button.addEventListener("click", () => dialog.close()));
  for (const field of fields) {
    const control = dialog.querySelector(`[name="${field.name}"]`);
    if (!control) continue;
    if (field.foreign_key_table) {
      try {
        const parent = getTable(field.foreign_key_table);
        const data = await api(`/api/${encodeURIComponent(field.foreign_key_table)}?limit=500`);
        control.innerHTML = `<option value="">Select ${escapeHtml(parent.display_name)}</option>` + data.items.map(row => {
          const key = parent.uses_rowid ? row._codecraft_id : row[parent.record_key];
          const label = row[parent.display_field] ?? key;
          return `<option value="${escapeHtml(key)}">${escapeHtml(label)}</option>`;
        }).join("");
      } catch (error) { control.innerHTML = `<option value="">Unable to load options</option>`; }
    }
    if (existing && existing[field.name] !== undefined && existing[field.name] !== null) {
      control.value = field.logical_type === "boolean" ? String(Boolean(existing[field.name])) : String(existing[field.name]);
    }
  }
  dialog.querySelector("#record-form").addEventListener("submit", async event => {
    event.preventDefault(); const payload = {};
    for (const field of fields) {
      const control = dialog.querySelector(`[name="${field.name}"]`); if (!control) continue;
      const raw = control.value;
      if (raw === "" && !field.required) { payload[field.name] = null; continue; }
      if (field.logical_type === "integer") payload[field.name] = raw === "" ? null : Number.parseInt(raw, 10);
      else if (field.logical_type === "number") payload[field.name] = raw === "" ? null : Number(raw);
      else if (field.logical_type === "boolean") payload[field.name] = raw === "true";
      else payload[field.name] = raw;
    }
    try {
      const url = existing ? `/api/${encodeURIComponent(tableName)}/${encodeURIComponent(getRecordId(table, existing))}` : `/api/${encodeURIComponent(tableName)}`;
      await api(url, {method: existing ? "PUT" : "POST", body: JSON.stringify(payload)});
      dialog.close(); notify(existing ? "Record updated." : "Record created."); await loadTableRows(tableName, $("#table-search")?.value || "");
    } catch (error) { notify(error.message, true); }
  });
  dialog.showModal();
}
async function initialize() {
  try {
    APP_META = await api("/api/meta");
    $("#api-status").textContent = "API connected";
    const navigation = $("#navigation");
    APP_META.tables.forEach(table => {
      const button = document.createElement("button"); button.className = "nav-item"; button.dataset.view = table.table_name; button.textContent = table.display_name;
      button.addEventListener("click", () => showTable(table.table_name)); navigation.appendChild(button);
    });
    navigation.querySelector('[data-view="dashboard"]').addEventListener("click", showDashboard);
    await showDashboard();
  } catch (error) { $("#api-status").textContent = "API unavailable"; $("#api-status").style.background = "#fff0f0"; $("#api-status").style.color = "#a42b35"; notify(error.message, true); }
}
document.addEventListener("DOMContentLoaded", initialize);
'''

_GENERATED_TESTS = r'''"""Basic API tests generated with the application."""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import pytest

# Make imports independent of the directory from which pytest was launched.
# The generated project's root contains the backend/ package.
PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

os.environ.setdefault("CODECRAFT_DB_PATH", str(Path(__file__).parent / "test.sqlite3"))

from fastapi.testclient import TestClient
from backend.main import CONFIG, app


def _sample_value(field: dict):
    kind = field["logical_type"]
    if kind == "integer":
        return 7
    if kind == "number":
        return 12.5
    if kind == "boolean":
        return True
    if kind == "date":
        return "2026-01-15"
    if kind == "datetime":
        return "2026-01-15T10:30:00"
    value = f"test-{field['name']}-{uuid.uuid4().hex[:8]}"
    return value


def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_metadata_endpoint():
    with TestClient(app) as client:
        response = client.get("/api/meta")
    assert response.status_code == 200
    assert response.json()["application_name"] == CONFIG["application_name"]


def test_crud_for_a_table_without_required_foreign_keys():
    candidates = []
    for table in CONFIG["tables"]:
        required_foreign_keys = [
            field for field in table["create_fields"]
            if field["required"] and field["foreign_key_table"]
        ]
        if not required_foreign_keys and table["create_fields"]:
            candidates.append(table)
    if not candidates:
        return
    table = candidates[0]
    payload = {
        field["name"]: _sample_value(field)
        for field in table["create_fields"]
        if field["required"] or field["logical_type"] == "string"
    }
    resource = f"/api/{table['table_name']}"
    with TestClient(app) as client:
        created = client.post(resource, json=payload)
        assert created.status_code == table.get("create_status_code", 200), created.text
        record = created.json()
        record_id = record[table["record_key"]] if not table["uses_rowid"] else record["_codecraft_id"]
        listed = client.get(resource)
        assert listed.status_code == 200
        assert any(
            (item.get(table["record_key"]) if not table["uses_rowid"] else item.get("_codecraft_id")) == record_id
            for item in listed.json()["items"]
        )
        editable = next((field for field in table["update_fields"] if field["logical_type"] == "string"), None)
        if editable:
            updated = client.put(f"{resource}/{record_id}", json={editable["name"]: "updated-test-value"})
            assert updated.status_code == 200, updated.text
            assert updated.json()[editable["name"]] == "updated-test-value"
        deleted = client.delete(f"{resource}/{record_id}")
        assert deleted.status_code == 200, deleted.text
        missing = client.get(f"{resource}/{record_id}")
        assert missing.status_code == 404


TABLE_NAMES = [table["table_name"] for table in CONFIG["tables"]]
CRUD_TABLE_NAMES = [
    table["table_name"]
    for table in CONFIG["tables"]
    if table["create_fields"]
    and not any(
        field["required"] and field["foreign_key_table"]
        for field in table["create_fields"]
    )
]
TABLES_WITH_REQUIRED_FIELDS = [
    table["table_name"]
    for table in CONFIG["tables"]
    if any(field["required"] for field in table["create_fields"])
]


def _table_config(table_name: str) -> dict:
    return next(table for table in CONFIG["tables"] if table["table_name"] == table_name)


def _missing_record_id(table: dict) -> str:
    if table["uses_rowid"]:
        return "900000000000000000"
    key = next(column for column in table["columns"] if column["name"] == table["record_key"])
    if key["sqlite_type"] == "INTEGER":
        return "900000000000000000"
    return "codecraft-missing-" + uuid.uuid4().hex


def test_dashboard_reports_every_table_and_count():
    with TestClient(app) as client:
        response = client.get("/api/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload.get("counts"), dict)
    for table_name in TABLE_NAMES:
        assert table_name in payload["counts"]
        assert isinstance(payload["counts"][table_name], int)


@pytest.mark.parametrize("table_name", TABLE_NAMES, ids=TABLE_NAMES)
def test_list_search_and_pagination_for_each_table(table_name):
    resource = f"/api/{table_name}"
    with TestClient(app) as client:
        listed = client.get(resource, params={"limit": 5, "offset": 0})
        searched = client.get(resource, params={"q": "codecraft-no-match", "limit": 5, "offset": 0})
    assert listed.status_code == 200, listed.text
    assert isinstance(listed.json().get("items"), list)
    assert searched.status_code == 200, searched.text
    assert isinstance(searched.json().get("items"), list)


@pytest.mark.parametrize("table_name", TABLE_NAMES, ids=TABLE_NAMES)
def test_missing_record_returns_404_for_each_table(table_name):
    table = _table_config(table_name)
    record_id = _missing_record_id(table)
    with TestClient(app) as client:
        response = client.get(f"/api/{table_name}/{record_id}")
    assert response.status_code == 404, response.text


@pytest.mark.parametrize("table_name", TABLE_NAMES, ids=TABLE_NAMES)
def test_unknown_fields_are_rejected_for_each_table(table_name):
    with TestClient(app) as client:
        response = client.post(
            f"/api/{table_name}",
            json={"__codecraft_unknown_field__": "must be rejected"},
        )
    assert response.status_code == 422, response.text


@pytest.mark.parametrize(
    "table_name",
    TABLES_WITH_REQUIRED_FIELDS,
    ids=TABLES_WITH_REQUIRED_FIELDS,
)
def test_missing_required_fields_are_rejected(table_name):
    with TestClient(app) as client:
        response = client.post(f"/api/{table_name}", json={})
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("table_name", CRUD_TABLE_NAMES, ids=CRUD_TABLE_NAMES)
def test_crud_lifecycle_for_each_independent_table(table_name):
    table = _table_config(table_name)
    payload = {}
    for field in table["create_fields"]:
        if field["foreign_key_table"]:
            continue
        if field["required"] or field["logical_type"] == "string":
            payload[field["name"]] = _sample_value(field)

    resource = f"/api/{table_name}"
    with TestClient(app) as client:
        created = client.post(resource, json=payload)
        assert created.status_code == table.get("create_status_code", 200), created.text
        record = created.json()
        record_id = record[table["record_key"]] if not table["uses_rowid"] else record["_codecraft_id"]

        fetched = client.get(f"{resource}/{record_id}")
        assert fetched.status_code == 200, fetched.text

        editable = next(
            (
                field for field in table["update_fields"]
                if not field["foreign_key_table"] and field["logical_type"] == "string"
            ),
            None,
        )
        if editable:
            updated_value = "updated-" + uuid.uuid4().hex[:10]
            updated = client.put(
                f"{resource}/{record_id}",
                json={editable["name"]: updated_value},
            )
            assert updated.status_code == 200, updated.text
            assert updated.json()[editable["name"]] == updated_value

        deleted = client.delete(f"{resource}/{record_id}")
        assert deleted.status_code == 200, deleted.text
        after_delete = client.get(f"{resource}/{record_id}")
        assert after_delete.status_code == 404
'''

_GENERATED_README = r'''# __APP_TITLE__

Generated by CodeCraft from a validated application architecture.

## Technology

- Python 3.11 or newer
- FastAPI
- SQLite (Python standard library)
- HTML, CSS and JavaScript

## Features in this generated MVP

- Generic create, read, update and delete operations for the defined database tables
- Search across text fields
- Dashboard record counts
- SQLite foreign-key and uniqueness constraints
- Responsive browser interface
- FastAPI interactive API documentation at `/docs`

This is a generated CRUD baseline. Features such as production authentication, role-based authorization, specialized approval/issue-return workflows, audit logging, deployment hardening and advanced charts require additional implementation and review. Do not use this starter with sensitive or production data without a security review.

## Run on Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload
```

Open http://127.0.0.1:8000 in your browser. API documentation is available at http://127.0.0.1:8000/docs.

If Windows Application Control blocks `uvicorn.exe`, use `python -m uvicorn` as shown above.

## Run tests

Run generated-application tests from this project folder:

```powershell
python -m pytest -q
```

The generated project includes its own `pytest.ini` so pytest only collects this project's tests. The main CodeCraft repository also has a root `pytest.ini` that excludes nested generated workspaces from CodeCraft's own test suite.

## Generated files

- `application_config.json`: validated application/database metadata used by the generic CRUD API
- `database_schema.sql`: SQLite schema derived from the CodeCraft architecture plan
- `backend/main.py`: FastAPI application and generated table routes
- `backend/database.py`: SQLite connection and initialization
- `frontend/`: browser interface
- `tests/test_api.py`: API smoke tests

## Database

The database is created automatically at `data/application.sqlite3` the first time the application starts. To use a different location, set `CODECRAFT_DB_PATH` before launching the server.
'''


def _display_name(value: str) -> str:
    return value.replace("_", " ").replace("-", " ").title()


def _make_runtime_config(plan: ArchitecturePlan) -> dict:
    tables = []
    for table in plan.database.tables:
        columns = [column.model_dump(mode="json") for column in table.columns]
        primary_keys = [column for column in table.columns if column.primary_key]
        if len(primary_keys) == 1:
            record_key = primary_keys[0].name
            uses_rowid = False
        else:
            record_key = "_codecraft_id"
            uses_rowid = True
        if any(column.name == "_codecraft_id" for column in table.columns):
            raise ApplicationGenerationError(
                f"Table '{table.table_name}' uses reserved column name '_codecraft_id'. Rename it before generation."
            )
        create_fields = []
        update_fields = []
        for column in table.columns:
            item = {
                "name": column.name,
                "logical_type": column.logical_type,
                "sqlite_type": column.sqlite_type,
                "required": not column.nullable and not (column.primary_key and column.autoincrement),
                "nullable": column.nullable,
                "unique": column.unique,
                "primary_key": column.primary_key,
                "autoincrement": column.autoincrement,
                "foreign_key_table": column.foreign_key_table,
                "foreign_key_column": column.foreign_key_column,
            }
            if not (column.primary_key and column.autoincrement):
                create_fields.append(item)
            if not column.primary_key:
                update_fields.append(item)
        searchable = [
            column.name for column in table.columns
            if column.logical_type in {"string", "text", "date", "datetime"}
        ]
        display_field = next(
            (column.name for column in table.columns if column.logical_type in {"string", "text"} and not column.primary_key),
            primary_keys[0].name,
        )
        tables.append({
            "table_name": table.table_name,
            "display_name": _display_name(table.source_entity or table.table_name),
            "description": table.description,
            "columns": columns,
            "record_key": record_key,
            "uses_rowid": uses_rowid,
            "search_fields": searchable,
            "existing_indexes": [list(index.columns) for index in table.indexes],
            "display_field": display_field,
            "create_fields": create_fields,
            "update_fields": update_fields,
        })
    if not tables:
        raise ApplicationGenerationError("The architecture contains no database tables to generate.")
    return {
        "application_name": plan.application_name,
        "application_slug": plan.application_slug,
        "description": plan.architecture_summary,
        "generation_mode": plan.generation_mode,
        "frontend_pages": [page.model_dump(mode="json") for page in plan.frontend.pages],
        "tables": tables,
    }


def _write_text(root: Path, relative_path: str, content: str) -> None:
    destination = (root / relative_path).resolve()
    if root.resolve() not in destination.parents:
        raise ApplicationGenerationError(f"Refusing to write outside generated project: {relative_path}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8", newline="\n")


def _build_readme(app_title: str) -> str:
    return _GENERATED_README.replace("__APP_TITLE__", app_title)


def _create_archive(project_dir: Path, archive_path: Path) -> None:
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(project_dir.rglob("*")):
            if path.is_file() and ".venv" not in path.parts and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(project_dir.parent))


def _normalize_rag_context(rag_context: dict | None) -> dict:
    """Validate and compact retrieval output before it enters a generated project."""
    if rag_context is None:
        return {
            "enabled": False,
            "retrieval_method": "not_used",
            "embedding_model": "not_used",
            "query": "",
            "sources": [],
            "policy_ids": [],
            "results": [],
        }
    if not isinstance(rag_context, dict):
        raise ApplicationGenerationError("RAG context must be a dictionary returned by RAGService.")
    results = rag_context.get("results", [])
    if not isinstance(results, list):
        raise ApplicationGenerationError("RAG context results must be a list.")
    safe_results = []
    for item in results[:12]:
        if not isinstance(item, dict):
            continue
        source = str(item.get("source", ""))[:240]
        title = str(item.get("title", ""))[:240]
        content = str(item.get("content", ""))[:3000]
        try:
            score = float(item.get("score", 0.0))
        except (TypeError, ValueError):
            score = 0.0
        safe_results.append({"source": source, "title": title, "content": content, "score": score})
    policy_ids = sorted({str(value) for value in rag_context.get("policy_ids", []) if isinstance(value, str)})
    sources = list(dict.fromkeys(item["source"] for item in safe_results if item["source"]))
    return {
        "enabled": bool(safe_results),
        "retrieval_method": str(rag_context.get("retrieval_method", "sqlite_cosine_similarity")),
        "embedding_model": str(rag_context.get("embedding_model", "unknown")),
        "query": str(rag_context.get("query", ""))[:4000],
        "sources": sources,
        "policy_ids": policy_ids,
        "results": safe_results,
    }


def _apply_rag_database_indexes(schema_sql: str, runtime_config: dict, policy_ids: set[str]) -> str:
    """Apply the retrieved SQLite search-index policy to generated SQL DDL."""
    if "sqlite_index_search_fields" not in policy_ids:
        return schema_sql
    statements: list[str] = []
    for table in runtime_config["tables"]:
        table_name = table["table_name"]
        existing_indexes = {tuple(columns) for columns in table.get("existing_indexes", [])}
        for field_name in table.get("search_fields", []):
            if (field_name,) in existing_indexes:
                continue
            # Names originate from validated architecture identifiers.
            index_name = f"idx_cc_{table_name}_{field_name}_search"
            statements.append(
                f'CREATE INDEX IF NOT EXISTS "{index_name}" '
                f'ON "{table_name}" ("{field_name}");'
            )
    if not statements:
        return schema_sql
    return schema_sql.rstrip() + "\n\n-- Indexes recommended by retrieved CodeCraft SQLite guidance.\n" + "\n".join(statements) + "\n"


def _build_rag_context_markdown(context: dict) -> str:
    """Create an auditable record of the documentation supplied to generation."""
    if not context.get("enabled"):
        return "# RAG Context\n\nRAG retrieval was not used for this generation.\n"
    lines = [
        "# Retrieved Technical Guidance",
        "",
        "This file records the local knowledge-base chunks retrieved before application generation.",
        "The vector method is feature-hashed lexical cosine similarity, not a transformer semantic model.",
        "",
        f"- Retrieval method: `{context['retrieval_method']}`",
        f"- Embedding: `{context['embedding_model']}`",
        f"- Query: {context['query']}",
        f"- Applied policy IDs: {', '.join(context['policy_ids']) or 'None'}",
        "",
    ]
    for index, item in enumerate(context["results"], start=1):
        lines.extend([
            f"## {index}. {item['title']}",
            "",
            f"- Source: `{item['source']}`",
            f"- Similarity score: `{item['score']:.4f}`",
            "",
            item["content"],
            "",
        ])
    return "\n".join(lines)


class ApplicationGenerator:
    """Generate a self-contained CRUD web application from ArchitecturePlan."""

    def __init__(self, output_root: Path | None = None):
        self.output_root = (output_root or (PROJECT_ROOT / "workspaces" / "generated")).resolve()

    def generate(self, architecture: ArchitecturePlan, rag_context: dict | None = None) -> GeneratedProject:
        if not isinstance(architecture, ArchitecturePlan):
            raise TypeError("ApplicationGenerator.generate expects a validated ArchitecturePlan.")
        # Revalidate at the generator boundary even if a caller constructed the object earlier.
        architecture = ArchitecturePlan.model_validate(architecture.model_dump(mode="json"))
        retrieval = _normalize_rag_context(rag_context)
        policy_ids = set(retrieval["policy_ids"])
        config = _make_runtime_config(architecture)
        # Retrieved FastAPI guidance changes the generated POST response contract.
        create_status = 201 if "rest_create_status_201" in policy_ids else 200
        for table in config["tables"]:
            table["create_status_code"] = create_status
        config["rag_generation"] = {
            "enabled": retrieval["enabled"],
            "retrieval_method": retrieval["retrieval_method"],
            "embedding_model": retrieval["embedding_model"],
            "sources": retrieval["sources"],
            "policy_ids": retrieval["policy_ids"],
        }

        safe_slug = re.sub(r"[^a-z0-9-]+", "-", architecture.application_slug.lower()).strip("-")
        if not safe_slug:
            raise ApplicationGenerationError("Application slug is empty after normalization.")
        run_id = uuid4().hex[:8]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.output_root.mkdir(parents=True, exist_ok=True)
        project_dir = (self.output_root / f"{safe_slug}_{timestamp}_{run_id}").resolve()
        if self.output_root not in project_dir.parents:
            raise ApplicationGenerationError("Generated project path escaped the configured output directory.")
        project_dir.mkdir(parents=True, exist_ok=False)

        app_title = architecture.application_name
        config_json = json.dumps(config, indent=2, ensure_ascii=False)
        schema_sql = render_sqlite_ddl(architecture)
        schema_sql = _apply_rag_database_indexes(schema_sql, config, policy_ids)
        html = _FRONTEND_HTML.replace("__APP_TITLE__", app_title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

        files = {
            "backend/__init__.py": "",
            "backend/main.py": _BACKEND_MAIN,
            "backend/database.py": _BACKEND_DATABASE,
            "frontend/index.html": html,
            "frontend/style.css": _FRONTEND_CSS,
            "frontend/app.js": _FRONTEND_JS,
            "tests/test_api.py": _GENERATED_TESTS,
            "pytest.ini": (
                "[pytest]\n"
                "testpaths = tests\n"
                "python_files = test_*.py\n"
                "pythonpath = .\n"
                "addopts = -ra\n"
            ),
            "application_config.json": config_json + "\n",
            "database_schema.sql": schema_sql,
            "RAG_CONTEXT.md": _build_rag_context_markdown(retrieval),
            "rag_context.json": json.dumps(retrieval, indent=2, ensure_ascii=False) + "\n",
            "requirements.txt": (
                "fastapi>=0.115,<1.0\n"
                "uvicorn>=0.30,<1.0\n"
                "pydantic>=2.8,<3.0\n"
                "pytest>=8.0,<10.0\n"
                "httpx>=0.27,<1.0\n"
            ),
            "README.md": _build_readme(app_title),
            ".gitignore": "__pycache__/\n.pytest_cache/\n.venv/\nvenv/\n*.pyc\ndata/*.sqlite3\ntest.sqlite3\n",
            "data/.gitkeep": "",
        }
        for relative, content in files.items():
            _write_text(project_dir, relative, content)

        # Phase 5 integrity manifest: records SHA-256 hashes for the fixed,
        # template-generated files. Runtime artifacts such as SQLite databases,
        # logs and Python bytecode are intentionally not part of this manifest.
        manifest = {
            "manifest_version": 1,
            "generator": "CodeCraft controlled template generator",
            "application_name": app_title,
            "application_slug": architecture.application_slug,
            "files": {
                relative: hashlib.sha256((project_dir / relative).read_bytes()).hexdigest()
                for relative in sorted(files)
            },
        }
        _write_text(
            project_dir,
            ".codecraft-manifest.json",
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        )

        archive_path = project_dir.parent / f"{project_dir.name}.zip"
        _create_archive(project_dir, archive_path)
        return GeneratedProject(
            project_dir=project_dir,
            archive_path=archive_path,
            file_count=len(files) + 1,
            application_name=app_title,
        )


def generate_application(
    architecture: ArchitecturePlan,
    output_root: Path | None = None,
) -> GeneratedProject:
    """Convenience function used by the Streamlit interface and tests."""
    return ApplicationGenerator(output_root=output_root).generate(architecture)
