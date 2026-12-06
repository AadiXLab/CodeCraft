"""Offline tests for saving application specifications."""

import json

from app.schemas.requirement_analysis import ApplicationSpec, DataEntity
from app.storage.analysis_store import save_analysis


def test_save_analysis_writes_valid_json(tmp_path) -> None:
    analysis = ApplicationSpec(
        application_name="Expense Tracker",
        purpose="Track expenses and summarize monthly spending.",
        application_category="Expense tracker",
        user_roles=["Student"],
        core_features=["Add expense", "Monthly summary"],
        data_entities=[DataEntity(name="Expense", fields=["title", "amount"])],
        suggested_pages=["Dashboard", "Expenses"],
    )

    output_path = save_analysis(analysis, output_dir=tmp_path)

    assert output_path.exists()
    saved_data = json.loads(output_path.read_text(encoding="utf-8"))
    assert saved_data["application_name"] == "Expense Tracker"
    assert saved_data["data_entities"][0]["fields"][0]["name"] == "title"
