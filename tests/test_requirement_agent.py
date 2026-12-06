"""Offline tests for the Requirement Analysis Agent (no Gemini API calls)."""

import pytest

from app.agents.requirement_agent import RequirementAnalysisAgent
from app.schemas.requirement_analysis import ApplicationSpec, DataEntity


def fake_llm_call(prompt, response_model, system_instruction):
    assert "USER APPLICATION REQUIREMENT" in prompt
    assert "You are CodeCraft's Requirement Analysis Agent" in system_instruction
    assert response_model is ApplicationSpec
    return ApplicationSpec(
        source_requirement="This value should be replaced by the agent.",
        application_name="Library Management System",
        purpose="Manage books and student borrowing records.",
        application_category="Management system",
        target_users=["Librarian", "Students"],
        user_roles=["Admin", "Student"],
        core_features=["Add books", "Search books", "Issue and return books"],
        data_entities=[
            DataEntity(name="Book", fields=["title", "author", "isbn"]),
            DataEntity(name="Student", fields=["name", "student_id"]),
        ],
        suggested_pages=["Dashboard", "Books", "Students"],
        assumptions=["Only one administrator is required for the first version."],
    )


def test_agent_returns_application_spec_and_preserves_original_requirement() -> None:
    requirement = "Build a library app to manage books and student issue records."
    agent = RequirementAnalysisAgent(llm_call=fake_llm_call)

    result = agent.run(requirement)

    assert isinstance(result, ApplicationSpec)
    assert result.source_requirement == requirement
    assert result.application_slug == "library-management-system"
    assert result.data_entities[0].fields[0].name == "title"
    assert result.functional_requirements[0].requirement_id == "FR-01"
    assert result.pages[0].name == "Dashboard"


def test_agent_rejects_short_input_before_llm_call() -> None:
    def should_not_run(*args, **kwargs):
        raise AssertionError("LLM should not be called for invalid input")

    agent = RequirementAnalysisAgent(llm_call=should_not_run)
    with pytest.raises(ValueError, match="at least 20 characters"):
        agent.run("Make an app")


def test_agent_rejects_overlong_input_before_llm_call() -> None:
    def should_not_run(*args, **kwargs):
        raise AssertionError("LLM should not be called for invalid input")

    agent = RequirementAnalysisAgent(llm_call=should_not_run)
    with pytest.raises(ValueError, match="4,000 characters"):
        agent.run("x" * 4001)


def test_agent_rejects_invalid_entity_relationships() -> None:
    def invalid_llm_call(prompt, response_model, system_instruction):
        return ApplicationSpec(
            application_name="Library",
            purpose="Manage books.",
            application_category="Management system",
            core_features=["Add books"],
            data_entities=[DataEntity(name="Book", fields=["title"])],
            relationships=[
                {
                    "from_entity": "Book",
                    "to_entity": "Member",
                    "relationship_type": "one-to-many",
                }
            ],
        )

    agent = RequirementAnalysisAgent(llm_call=invalid_llm_call)
    with pytest.raises(ValueError, match="unknown entity"):
        agent.run("Create a book management application.")
