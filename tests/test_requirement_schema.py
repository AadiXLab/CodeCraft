"""Offline tests for the expanded Phase 2 application specification."""

import pytest
from pydantic import ValidationError

from app.schemas.requirement_analysis import (
    ApplicationSpec,
    DataEntity,
    EntityField,
    RequirementAnalysis,
)


def sample_spec() -> ApplicationSpec:
    return ApplicationSpec(
        application_name="Expense Tracker",
        purpose="Track personal expenses and summarize monthly spending.",
        application_category="Expense tracker",
        user_roles=["Student"],
        target_users=["College students"],
        core_features=["Add expense", "View monthly summary"],
        data_entities=[
            DataEntity(
                name="Expense",
                fields=[
                    EntityField(name="title", data_type="string"),
                    EntityField(name="amount", data_type="number"),
                ],
            )
        ],
        suggested_pages=["Dashboard", "Expenses"],
    )


def test_application_spec_serializes_and_parses() -> None:
    original = sample_spec()
    restored = ApplicationSpec.model_validate_json(original.model_dump_json())
    assert restored.application_name == "Expense Tracker"
    assert restored.data_entities[0].fields[0].name == "title"
    assert restored.application_slug == "expense-tracker"
    assert [page.name for page in restored.pages] == ["Dashboard", "Expenses"]


def test_phase1_requirement_analysis_alias_remains_available() -> None:
    assert RequirementAnalysis is ApplicationSpec


def test_phase1_string_fields_are_converted_to_typed_fields() -> None:
    entity = DataEntity(name="Book", fields=["title", "author"])
    assert entity.fields[0].name == "title"
    assert entity.fields[0].data_type == "string"


def test_duplicate_fields_are_rejected() -> None:
    with pytest.raises(ValidationError, match="duplicate field"):
        DataEntity(name="Book", fields=["title", "title"])


def test_relationship_must_reference_existing_entities() -> None:
    data = sample_spec().model_dump()
    data["relationships"] = [
        {
            "from_entity": "Expense",
            "to_entity": "Student",
            "relationship_type": "one-to-many",
            "description": "A student can create many expenses.",
        }
    ]
    with pytest.raises(ValidationError, match="unknown entity"):
        ApplicationSpec.model_validate(data)


def test_page_cannot_reference_unknown_entity() -> None:
    data = sample_spec().model_dump()
    data["pages"][0]["related_entities"] = ["UnknownRecord"]
    with pytest.raises(ValidationError, match="unknown entity"):
        ApplicationSpec.model_validate(data)
