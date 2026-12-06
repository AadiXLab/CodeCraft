"""Tests for LangGraph-compatible Phase 2 and Phase 3 node adapters."""

from app.schemas.requirement_analysis import ApplicationSpec
from app.workflow.state import CodeCraftState, run_architecture_node, run_requirement_node
from tests.architecture_samples import sample_application_spec, sample_architecture_plan


def test_state_contract_accepts_partial_state():
    state: CodeCraftState = {
        "user_requirement": "Create a simple library management application."
    }
    assert state["user_requirement"].startswith("Create")


def test_requirement_node_returns_langgraph_compatible_update(monkeypatch):
    from app.agents.requirement_agent import RequirementAnalysisAgent

    def fake_run(self, requirement):
        return ApplicationSpec(
            source_requirement=requirement,
            application_name="Library",
            purpose="Manage books.",
            application_category="Management system",
            core_features=["Add books"],
        )

    monkeypatch.setattr(RequirementAnalysisAgent, "run", fake_run)
    update = run_requirement_node(
        {"user_requirement": "Create a simple library management application."}
    )
    assert update["current_stage"] == "requirements_complete"
    assert update["completed_stages"] == ["requirement_analysis"]
    assert update["application_spec"]["application_name"] == "Library"


def test_requirement_node_records_live_provider_telemetry(monkeypatch):
    from app.agents.requirement_agent import RequirementAnalysisAgent
    from app.llm import gemini_provider

    def fake_run(self, requirement):
        return ApplicationSpec(
            source_requirement=requirement,
            application_name="Campus Events",
            purpose="Manage campus events.",
            application_category="Management system",
            core_features=["Add events"],
        )

    monkeypatch.setattr(RequirementAnalysisAgent, "run", fake_run)
    monkeypatch.setattr(
        gemini_provider,
        "get_last_ai_info",
        lambda: {
            "provider": "groq",
            "model": "openai/gpt-oss-20b",
            "elapsed_seconds": 2.4,
        },
    )
    update = run_requirement_node({"user_requirement": "Create a campus event manager."})
    event = update["workflow_events"][0]
    assert event["provider"] == "groq"
    assert event["model"] == "openai/gpt-oss-20b"
    assert event["elapsed_seconds"] == 2.4
    assert "Groq" in event["detail"]
    assert "2.40s" in event["detail"]


def test_architecture_node_returns_langgraph_compatible_update(monkeypatch):
    from app.agents.architecture_agent import ArchitectureAgent

    monkeypatch.setattr(ArchitectureAgent, "run", lambda self, spec: sample_architecture_plan())
    update = run_architecture_node({"application_spec": sample_application_spec().model_dump(mode="json")})

    assert update["current_stage"] == "architecture_complete"
    assert update["completed_stages"] == ["architecture_and_database_design"]
    assert update["architecture_plan"]["database"]["tables"][0]["table_name"] == "books"


def test_architecture_node_fails_gracefully_without_application_spec():
    update = run_architecture_node({})
    assert update["current_stage"] == "failed"
    assert "requires an application_spec" in update["errors"][0]
