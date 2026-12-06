"""Offline tests for the Phase 3 Architecture and Database Design Agent."""

import pytest

from app.agents.architecture_agent import ArchitectureAgent
from app.schemas.architecture_plan import ArchitecturePlan
from tests.architecture_samples import sample_application_spec, sample_architecture_plan


def test_architecture_agent_returns_valid_plan_and_preserves_source_identity():
    captured = {}

    def fake_llm(prompt, response_model, system_instruction):
        captured["prompt"] = prompt
        captured["response_model"] = response_model
        captured["system_instruction"] = system_instruction
        return sample_architecture_plan()

    source_spec = sample_application_spec()
    result = ArchitectureAgent(llm_call=fake_llm).run(source_spec)

    assert isinstance(result, ArchitecturePlan)
    assert result.application_name == source_spec.application_name
    assert result.application_slug == source_spec.application_slug
    assert "APPLICATION SPECIFICATION" in captured["prompt"]
    assert captured["response_model"] is ArchitecturePlan
    assert "Architecture and Database Design Agent" in captured["system_instruction"]
    assert len(result.database.tables) == 3


def test_agent_rejects_missing_entity_table():
    plan = sample_architecture_plan()
    plan.database.tables = [table for table in plan.database.tables if table.source_entity != "Student"]
    agent = ArchitectureAgent(llm_call=lambda *args: plan)

    with pytest.raises(ValueError, match="missing tables"):
        agent.run(sample_application_spec())


def test_agent_rejects_missing_source_entity_field():
    plan = sample_architecture_plan()
    book_table = next(table for table in plan.database.tables if table.source_entity == "Book")
    book_table.columns = [column for column in book_table.columns if column.name != "isbn"]
    agent = ArchitectureAgent(llm_call=lambda *args: plan)

    with pytest.raises(ValueError, match="missing source fields"):
        agent.run(sample_application_spec())


def test_agent_requires_valid_application_spec_type():
    with pytest.raises(TypeError, match="validated ApplicationSpec"):
        ArchitectureAgent(llm_call=lambda *args: None).run({"application_name": "x"})


def test_agent_rejects_source_field_that_loses_unique_constraint():
    plan = sample_architecture_plan()
    book_table = next(table for table in plan.database.tables if table.source_entity == "Book")
    isbn = next(column for column in book_table.columns if column.name == "isbn")
    isbn.unique = False
    agent = ArchitectureAgent(llm_call=lambda *args: plan)

    with pytest.raises(ValueError, match="unique constraint"):
        agent.run(sample_application_spec())
