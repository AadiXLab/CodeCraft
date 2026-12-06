"""Offline validation tests for architecture and database Pydantic models."""

import pytest
from pydantic import ValidationError

from app.schemas.architecture_plan import ArchitecturePlan, DatabaseDesign
from tests.architecture_samples import sample_architecture_plan


def test_architecture_plan_serializes_and_validates():
    original = sample_architecture_plan()
    restored = ArchitecturePlan.model_validate_json(original.model_dump_json())
    assert restored.application_slug == "library-management-system"
    assert restored.database.tables[2].columns[1].foreign_key_table == "books"


def test_database_rejects_unknown_foreign_key_table():
    data = sample_architecture_plan().database.model_dump()
    data["tables"][2]["columns"][1]["foreign_key_table"] = "missing_table"
    with pytest.raises(ValidationError, match="unknown table"):
        DatabaseDesign.model_validate(data)


def test_api_endpoint_must_reference_existing_table():
    data = sample_architecture_plan().model_dump()
    data["backend"]["endpoints"][0]["related_table"] = "missing_table"
    with pytest.raises(ValidationError, match="unknown table"):
        ArchitecturePlan.model_validate(data)


def test_project_file_paths_cannot_traverse_directories():
    data = sample_architecture_plan().model_dump()
    data["project_files"][0]["path"] = "../../outside.py"
    with pytest.raises(ValidationError, match="relative paths"):
        ArchitecturePlan.model_validate(data)
