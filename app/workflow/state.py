"""Typed shared state and adapters for the CodeCraft LangGraph workflow.

Every node returns a partial state update. List-valued fields use reducers so
LangGraph can accumulate stage history without nodes mutating shared state.
"""
from __future__ import annotations

import operator
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict

WorkflowStage = Literal[
    "requirements_pending",
    "requirements_complete",
    "architecture_pending",
    "architecture_complete",
    "code_generation_pending",
    "code_generation_complete",
    "testing_pending",
    "testing_complete",
    "testing_failed",
    "debugging_pending",
    "debugging_complete",
    "complete",
    "failed",
]


class CodeCraftState(TypedDict, total=False):
    """State shared by requirement, architecture, generation, testing and debug nodes."""

    run_id: str
    user_requirement: str
    application_spec: dict[str, Any]
    architecture_plan: dict[str, Any]
    architecture_mode: Literal["gemini", "offline_rules"]
    current_stage: WorkflowStage
    completed_stages: Annotated[list[str], operator.add]
    errors: Annotated[list[str], operator.add]
    workflow_events: Annotated[list[dict[str, Any]], operator.add]
    retry_count: int
    debugging_cycles: int
    max_debugging_cycles: int
    test_results: dict[str, Any]
    testing_report: dict[str, Any]
    debugging_report: dict[str, Any]
    project_path: str
    archive_path: str
    generated_project: dict[str, Any]
    rag_context: dict[str, Any]
    final_status: Literal["passed", "needs_attention", "failed"]
    final_summary: str


def _event(stage: str, status: str, detail: str, **extra: Any) -> dict[str, Any]:
    return {
        "stage": stage,
        "status": status,
        "detail": detail,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **extra,
    }


def run_requirement_node(state: CodeCraftState) -> dict[str, Any]:
    """Run the LLM-backed Requirement Analysis Agent."""
    from app.agents.requirement_agent import RequirementAnalysisAgent

    requirement = state.get("user_requirement", "")
    try:
        spec = RequirementAnalysisAgent().run(requirement)
        # Capture non-secret provider telemetry so a panel can distinguish a live
        # Gemini/Groq response from a local cached response in the graph trace.
        from app.llm.gemini_provider import get_last_ai_info
        ai_info = get_last_ai_info()
        provider = ai_info.get("provider", "unknown")
        model = ai_info.get("model", "")
        elapsed = ai_info.get("elapsed_seconds")
        detail = "Natural-language requirements were converted into a validated ApplicationSpec."
        if provider:
            detail += f" Provider: {str(provider).title()}"
        if model:
            detail += f" · Model: {model}"
        if elapsed is not None:
            detail += f" · {float(elapsed):.2f}s"
        return {
            "application_spec": spec.model_dump(mode="json"),
            "current_stage": "requirements_complete",
            "completed_stages": ["requirement_analysis"],
            "workflow_events": [_event(
                "requirement_analysis", "passed", detail,
                provider=provider, model=model,
                elapsed_seconds=elapsed,
            )],
        }
    except Exception as exc:
        return {
            "current_stage": "failed",
            "errors": [f"Requirement analysis failed: {exc}"],
            "workflow_events": [_event("requirement_analysis", "failed", str(exc))],
        }


def run_architecture_node(state: CodeCraftState) -> dict[str, Any]:
    """Create architecture with Gemini or deterministic offline rules."""
    from app.agents.architecture_agent import ArchitectureAgent
    from app.agents.offline_architecture import OfflineArchitecturePlanner
    from app.schemas.requirement_analysis import ApplicationSpec
    from app.storage.architecture_store import save_architecture_plan

    raw_spec = state.get("application_spec")
    if not raw_spec:
        return {
            "current_stage": "failed",
            "errors": ["Architecture design requires an application_spec in workflow state."],
            "workflow_events": [_event("architecture", "failed", "No ApplicationSpec was supplied.")],
        }

    try:
        spec = ApplicationSpec.model_validate(raw_spec)
        mode = state.get("architecture_mode", "gemini")
        if mode == "offline_rules":
            plan = OfflineArchitecturePlanner().run(spec)
        else:
            plan = ArchitectureAgent().run(spec)
        json_path, sql_path = save_architecture_plan(plan)
        return {
            "architecture_plan": plan.model_dump(mode="json"),
            "architecture_path": str(json_path),
            "architecture_sql_path": str(sql_path),
            "current_stage": "architecture_complete",
            "completed_stages": ["architecture_and_database_design"],
            "workflow_events": [_event("architecture", "passed", f"Architecture created using {mode}; database DDL saved.", mode=mode)],
        }
    except Exception as exc:
        return {
            "current_stage": "failed",
            "errors": [f"Architecture design failed: {exc}"],
            "workflow_events": [_event("architecture", "failed", str(exc))],
        }


def run_code_generation_node(state: CodeCraftState) -> dict[str, Any]:
    """Retrieve local documentation and generate a template-controlled app."""
    from app.generator.application_generator import ApplicationGenerator
    from app.rag.pipeline import RAGService
    from app.schemas.architecture_plan import ArchitecturePlan

    raw_plan = state.get("architecture_plan")
    if not raw_plan:
        return {
            "current_stage": "failed",
            "errors": ["Code generation requires a validated architecture_plan."],
            "workflow_events": [_event("code_generation", "failed", "No ArchitecturePlan was supplied.")],
        }
    try:
        plan = ArchitecturePlan.model_validate(raw_plan)
        rag = RAGService()
        context = rag.retrieve_for_architecture(plan, top_k=8)
        generated = ApplicationGenerator().generate(plan, rag_context=context.to_dict())
        generated_info = {
            "project_dir": str(generated.project_dir),
            "archive_path": str(generated.archive_path),
            "file_count": generated.file_count,
            "application_name": generated.application_name,
            "rag_sources": context.sources,
            "rag_policy_ids": context.policy_ids,
        }
        return {
            "project_path": str(generated.project_dir),
            "archive_path": str(generated.archive_path),
            "generated_project": generated_info,
            "rag_context": context.to_dict(),
            "current_stage": "code_generation_complete",
            "completed_stages": ["code_generation"],
            "workflow_events": [_event(
                "code_generation", "passed",
                f"Generated {generated.file_count} files; retrieved {len(context.results)} documentation chunks.",
                project_path=str(generated.project_dir),
            )],
        }
    except Exception as exc:
        return {
            "current_stage": "failed",
            "errors": [f"Code generation failed: {exc}"],
            "workflow_events": [_event("code_generation", "failed", str(exc))],
        }


def run_testing_node(state: CodeCraftState) -> dict[str, Any]:
    """Run preflight validation and the generated API suite."""
    from app.agents.testing_agent import TestingAgent
    from app.config.settings import PROJECT_ROOT

    project_path = state.get("project_path", "")
    if not project_path:
        return {
            "current_stage": "failed",
            "errors": ["Testing requires a generated project_path in workflow state."],
            "workflow_events": [_event("testing", "failed", "No generated project path was supplied.")],
        }
    generated_root = PROJECT_ROOT / "workspaces" / "generated"
    report_root = PROJECT_ROOT / "data" / "testing" / "reports"
    try:
        report = TestingAgent(generated_root, report_root).run(Path(project_path))
        status = report.overall_status
        return {
            "testing_report": report.model_dump(mode="json"),
            "test_results": report.model_dump(mode="json"),
            "current_stage": "testing_complete" if status == "passed" else "testing_failed",
            "completed_stages": ["testing"],
            "workflow_events": [_event(
                "testing", "passed" if status == "passed" else status,
                f"{report.passed}/{report.total} checks passed; {report.failed} failed; {report.blocked} blocked.",
                report_path=report.report_path,
            )],
        }
    except Exception as exc:
        return {
            "current_stage": "failed",
            "errors": [f"Testing Agent failed: {exc}"],
            "workflow_events": [_event("testing", "failed", str(exc))],
        }


def run_debugging_node(state: CodeCraftState) -> dict[str, Any]:
    """Run the controlled Debugging Agent using the latest TestingReport."""
    from app.agents.debugging_agent import DebuggingAgent
    from app.config.settings import PROJECT_ROOT

    project_path = state.get("project_path", "")
    if not project_path:
        return {
            "current_stage": "failed",
            "errors": ["Debugging requires a generated project_path in workflow state."],
            "workflow_events": [_event("debugging", "failed", "No generated project path was supplied.")],
        }

    generated_root = PROJECT_ROOT / "workspaces" / "generated"
    report_root = PROJECT_ROOT / "data" / "debugging" / "reports"
    backup_root = PROJECT_ROOT / "data" / "debugging" / "backups"
    try:
        result = DebuggingAgent(
            generated_root, report_root, backup_root=backup_root, max_attempts=2
        ).run(Path(project_path), testing_report=state.get("testing_report"))
        cycles = int(state.get("debugging_cycles", 0)) + 1
        successful = result.overall_status in {"fixed", "no_action"}
        return {
            "debugging_report": result.model_dump(mode="json"),
            "debugging_cycles": cycles,
            "retry_count": result.attempts,
            "current_stage": "debugging_complete" if successful else "testing_failed",
            "completed_stages": ["debugging"],
            "workflow_events": [_event(
                "debugging", result.overall_status,
                f"Debugging completed with {result.attempts} repair attempt(s).",
                report_path=result.report_path,
            )],
        }
    except Exception as exc:
        return {
            "current_stage": "failed",
            "errors": [f"Debugging Agent failed: {exc}"],
            "workflow_events": [_event("debugging", "failed", str(exc))],
        }


def run_finalize_node(state: CodeCraftState) -> dict[str, Any]:
    """Summarize workflow outcome without hiding failed or blocked stages."""
    errors = state.get("errors", [])
    testing = state.get("testing_report") or {}
    debugging = state.get("debugging_report") or {}
    if testing.get("overall_status") == "passed":
        final_status = "passed"
        summary = "The generated application passed final preflight and API testing."
    elif debugging.get("overall_status") == "fixed":
        # A fixed report is still followed by an independent graph Testing node.
        final_status = "needs_attention"
        summary = "A repair was applied; the workflow ended before independent final verification."
    elif errors and not state.get("project_path"):
        final_status = "failed"
        summary = "The workflow could not produce a generated application. Inspect the recorded errors."
    else:
        final_status = "needs_attention"
        summary = "The workflow completed with a blocked or unresolved test result. Inspect testing and debugging reports."
    return {
        "current_stage": "complete" if final_status == "passed" else "failed",
        "final_status": final_status,
        "final_summary": summary,
        "completed_stages": ["workflow_finalization"],
        "workflow_events": [_event("finalization", final_status, summary)],
    }
