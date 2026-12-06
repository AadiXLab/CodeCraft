"""Real LangGraph orchestration for the CodeCraft development pipeline.

LangGraph is imported only when build_codecraft_graph() is called so the rest of
CodeCraft can still start and display a useful dependency message if it has not
been installed in the local environment yet.
"""
from __future__ import annotations

from typing import Any

from app.workflow.state import (
    CodeCraftState,
    run_architecture_node,
    run_code_generation_node,
    run_debugging_node,
    run_finalize_node,
    run_requirement_node,
    run_testing_node,
)


def route_entry(state: CodeCraftState) -> str:
    """Skip stages for artifacts already produced; otherwise start at first missing stage."""
    if state.get("architecture_plan"):
        return "code_generation"
    if state.get("application_spec"):
        return "architecture"
    if state.get("user_requirement"):
        return "requirement_analysis"
    return "finalize"


def route_after_requirement(state: CodeCraftState) -> str:
    return "architecture" if state.get("application_spec") else "finalize"


def route_after_architecture(state: CodeCraftState) -> str:
    return "code_generation" if state.get("architecture_plan") else "finalize"


def route_after_generation(state: CodeCraftState) -> str:
    return "testing" if state.get("project_path") else "finalize"


def route_after_testing(state: CodeCraftState) -> str:
    report = state.get("testing_report") or {}
    if report.get("overall_status") == "passed":
        return "finalize"
    cycles = int(state.get("debugging_cycles", 0))
    max_cycles = max(0, min(int(state.get("max_debugging_cycles", 2)), 2))
    return "debugging" if cycles < max_cycles and state.get("project_path") else "finalize"


def route_after_debugging(state: CodeCraftState) -> str:
    report = state.get("debugging_report") or {}
    # Only a verified safe repair is sent through the graph Testing node again.
    # Diagnosed/blocked/no-action results terminate rather than looping needlessly.
    return "testing" if report.get("overall_status") == "fixed" else "finalize"


def build_codecraft_graph():
    """Build and compile the LangGraph StateGraph for the full CodeCraft pipeline.

    Inputs can begin at any stage:
      - user_requirement: run Requirement + Architecture + Generation + Testing
      - application_spec: skip Requirement and run Architecture onward
      - architecture_plan: skip Requirement and Architecture, run Generation onward

    The usual UI path supplies a saved ArchitecturePlan, avoiding Gemini calls.
    """
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError as exc:  # pragma: no cover - environment-specific message
        raise RuntimeError(
            "LangGraph is not installed. Run: python -m pip install 'langgraph>=1.0,<2.0'"
        ) from exc

    builder = StateGraph(CodeCraftState)
    builder.add_node("requirement_analysis", run_requirement_node)
    builder.add_node("architecture", run_architecture_node)
    builder.add_node("code_generation", run_code_generation_node)
    builder.add_node("testing", run_testing_node)
    builder.add_node("debugging", run_debugging_node)
    builder.add_node("finalize", run_finalize_node)

    builder.add_conditional_edges(START, route_entry)
    builder.add_conditional_edges("requirement_analysis", route_after_requirement)
    builder.add_conditional_edges("architecture", route_after_architecture)
    builder.add_conditional_edges("code_generation", route_after_generation)
    builder.add_conditional_edges("testing", route_after_testing)
    builder.add_conditional_edges("debugging", route_after_debugging)
    builder.add_edge("finalize", END)
    return builder.compile()


def create_initial_state(
    *,
    user_requirement: str = "",
    application_spec: dict[str, Any] | None = None,
    architecture_plan: dict[str, Any] | None = None,
    architecture_mode: str = "offline_rules",
    max_debugging_cycles: int = 2,
) -> CodeCraftState:
    """Create an explicit initial state with reducer-backed lists initialized."""
    return CodeCraftState(
        user_requirement=user_requirement,
        application_spec=application_spec or {},
        architecture_plan=architecture_plan or {},
        architecture_mode="gemini" if architecture_mode == "gemini" else "offline_rules",
        current_stage="requirements_pending",
        completed_stages=[],
        errors=[],
        workflow_events=[],
        retry_count=0,
        debugging_cycles=0,
        max_debugging_cycles=max(0, min(int(max_debugging_cycles), 2)),
    )


def invoke_codecraft_workflow(initial_state: CodeCraftState) -> CodeCraftState:
    """Execute the compiled workflow with a bounded graph recursion limit."""
    graph = build_codecraft_graph()
    result = graph.invoke(initial_state, config={"recursion_limit": 30})
    return CodeCraftState(**result)


def workflow_mermaid() -> str:
    """Return the graph's Mermaid diagram for display/documentation."""
    return build_codecraft_graph().get_graph().draw_mermaid()
