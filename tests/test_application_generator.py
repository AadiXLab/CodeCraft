from __future__ import annotations

import ast
import importlib.util
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from app.generator.application_generator import (
    ApplicationGenerationError,
    ApplicationGenerator,
)
from app.schemas.architecture_plan import ArchitecturePlan
from tests.architecture_samples import sample_architecture_plan

GENERATED_API_TEST_DEPS_AVAILABLE = all(
    importlib.util.find_spec(name) is not None for name in ("fastapi", "httpx")
)


def test_generator_writes_expected_files_and_zip(tmp_path: Path):
    result = ApplicationGenerator(output_root=tmp_path / "generated").generate(
        sample_architecture_plan()
    )
    assert result.project_dir.is_dir()
    assert result.archive_path.is_file()
    assert result.file_count >= 10
    for relative in [
        "backend/main.py",
        "backend/database.py",
        "frontend/index.html",
        "frontend/style.css",
        "frontend/app.js",
        "database_schema.sql",
        "application_config.json",
        "requirements.txt",
        "README.md",
        "tests/test_api.py",
        "pytest.ini",
    ]:
        assert (result.project_dir / relative).is_file()


def test_generated_python_files_compile(tmp_path: Path):
    result = ApplicationGenerator(output_root=tmp_path / "generated").generate(
        sample_architecture_plan()
    )
    for path in result.project_dir.rglob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_generated_config_preserves_database_design(tmp_path: Path):
    plan = sample_architecture_plan()
    result = ApplicationGenerator(output_root=tmp_path / "generated").generate(plan)
    config = json.loads((result.project_dir / "application_config.json").read_text(encoding="utf-8"))
    assert config["application_name"] == plan.application_name
    assert {item["table_name"] for item in config["tables"]} == {
        item.table_name for item in plan.database.tables
    }
    books = next(item for item in config["tables"] if item["table_name"] == "books")
    assert "title" in {item["name"] for item in books["columns"]}


def test_generated_sql_initializes_real_sqlite_database(tmp_path: Path):
    result = ApplicationGenerator(output_root=tmp_path / "generated").generate(
        sample_architecture_plan()
    )
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript((result.project_dir / "database_schema.sql").read_text(encoding="utf-8"))
    tables = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    assert {"books", "students", "book_issues"}.issubset(tables)
    with sqlite3.Connection(":memory:") as check:
        check.execute("PRAGMA foreign_keys = ON")
        check.executescript((result.project_dir / "database_schema.sql").read_text(encoding="utf-8"))
        try:
            check.execute(
                "INSERT INTO book_issues (book_id, student_id, issue_date) VALUES (999, 999, '2026-01-01')"
            )
            check.commit()
            raise AssertionError("Foreign-key constraint should reject missing parents")
        except sqlite3.IntegrityError:
            pass
    connection.close()


@pytest.mark.skipif(
    not GENERATED_API_TEST_DEPS_AVAILABLE,
    reason="Generated API smoke tests require FastAPI and HTTPX; install the generated app requirements to run them.",
)
def test_generated_app_api_smoke_tests_pass(tmp_path: Path):
    result = ApplicationGenerator(output_root=tmp_path / "generated").generate(
        sample_architecture_plan()
    )
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_api.py"],
        cwd=result.project_dir,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stdout + "\n" + completed.stderr
    assert "passed in" in completed.stdout


def test_reserved_generated_row_id_column_is_rejected(tmp_path: Path):
    plan = sample_architecture_plan()
    data = plan.model_dump(mode="json")
    data["database"]["tables"][0]["columns"].append(
        {
            "name": "_codecraft_id",
            "logical_type": "string",
            "sqlite_type": "TEXT",
        }
    )
    # The schema's identifier validator intentionally rejects leading underscores,
    # so this case is guarded by Pydantic before any file is written.
    try:
        unsafe_plan = ArchitecturePlan.model_validate(data)
    except Exception:
        return
    try:
        ApplicationGenerator(output_root=tmp_path / "generated").generate(unsafe_plan)
    except ApplicationGenerationError as exc:
        assert "reserved column" in str(exc)
    else:
        raise AssertionError("Expected the reserved row ID to be rejected")


@pytest.mark.skipif(
    not GENERATED_API_TEST_DEPS_AVAILABLE,
    reason="Generated API smoke tests require FastAPI and HTTPX; install the generated app requirements to run them.",
)
def test_offline_architecture_plan_generates_testable_project(tmp_path: Path):
    from app.agents.offline_architecture import OfflineArchitecturePlanner
    from tests.architecture_samples import sample_application_spec

    offline_plan = OfflineArchitecturePlanner().run(sample_application_spec())
    assert offline_plan.generation_mode == "offline_rules"
    result = ApplicationGenerator(output_root=tmp_path / "generated").generate(offline_plan)
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_api.py"],
        cwd=result.project_dir,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stdout + "\n" + completed.stderr
    assert "passed in" in completed.stdout


def test_generated_project_has_isolated_pytest_config_and_robust_backend_import(tmp_path: Path):
    result = ApplicationGenerator(output_root=tmp_path / "generated").generate(
        sample_architecture_plan()
    )
    pytest_config = (result.project_dir / "pytest.ini").read_text(encoding="utf-8")
    generated_test = (result.project_dir / "tests" / "test_api.py").read_text(encoding="utf-8")

    assert "testpaths = tests" in pytest_config
    assert "pythonpath = ." in pytest_config
    assert "PROJECT_DIR = Path(__file__).resolve().parents[1]" in generated_test
    assert "sys.path.insert(0, str(PROJECT_DIR))" in generated_test
