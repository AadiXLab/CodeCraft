"""Persistence tests for Phase 3 architecture artifacts."""

from pathlib import Path

from app.storage.architecture_store import load_architecture_plan, save_architecture_plan
from tests.architecture_samples import sample_architecture_plan


def test_save_and_reload_architecture_json_and_sql(tmp_path: Path):
    plan = sample_architecture_plan()
    json_path, sql_path = save_architecture_plan(plan, output_dir=tmp_path)

    assert json_path.exists()
    assert sql_path.exists()
    loaded = load_architecture_plan(json_path)
    assert loaded.application_name == plan.application_name
    assert "CREATE TABLE" in sql_path.read_text(encoding="utf-8")
