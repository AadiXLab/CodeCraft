"""Tests for deterministic SQLite DDL rendering."""

import sqlite3

from app.generator.sql_renderer import render_sqlite_ddl
from tests.architecture_samples import sample_architecture_plan


def test_rendered_ddl_creates_tables_and_indexes():
    plan = sample_architecture_plan()
    sql = render_sqlite_ddl(plan)
    assert 'CREATE TABLE IF NOT EXISTS "books"' in sql
    assert 'REFERENCES "books"("id")' in sql
    assert 'CREATE INDEX IF NOT EXISTS "idx_books_title"' in sql

    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(sql)
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert {"books", "students", "book_issues"}.issubset(tables)
    finally:
        connection.close()


def test_database_foreign_key_is_enforced_by_sqlite():
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(render_sqlite_ddl(sample_architecture_plan()))
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            connection.execute(
                "INSERT INTO book_issues (book_id, student_id, issue_date) VALUES (999, 999, '2026-11-24')"
            )
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("SQLite should reject a record with unknown foreign keys.")
    finally:
        connection.close()


def test_string_primary_key_is_rendered_as_primary_key():
    from app.schemas.architecture_plan import ArchitecturePlan

    plan_data = sample_architecture_plan().model_dump()
    plan_data["database"]["tables"].append(
        {
            "table_name": "publishers",
            "source_entity": "",
            "description": "Example table with a natural string key.",
            "columns": [
                {
                    "name": "publisher_code",
                    "logical_type": "string",
                    "sqlite_type": "TEXT",
                    "primary_key": True,
                    "nullable": False,
                },
                {
                    "name": "publisher_name",
                    "logical_type": "string",
                    "sqlite_type": "TEXT",
                    "nullable": False,
                },
            ],
            "indexes": [],
        }
    )
    plan = ArchitecturePlan.model_validate(plan_data)

    sql = render_sqlite_ddl(plan)
    assert '"publisher_code" TEXT PRIMARY KEY NOT NULL' in sql
    connection = sqlite3.connect(":memory:")
    try:
        connection.executescript(sql)
        info = connection.execute('PRAGMA table_info("publishers")').fetchall()
        publisher_code = next(row for row in info if row[1] == "publisher_code")
        assert publisher_code[5] == 1
    finally:
        connection.close()
