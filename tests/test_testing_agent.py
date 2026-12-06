from __future__ import annotations

import json
from pathlib import Path

from app.agents.testing_agent import TestingAgent, _parse_pytest_cases
from app.generator.application_generator import ApplicationGenerator
from tests.architecture_samples import sample_architecture_plan


def _generated(tmp_path: Path):
    generated_root = tmp_path / "generated"
    project = ApplicationGenerator(output_root=generated_root).generate(
        sample_architecture_plan()
    ).project_dir
    return generated_root, project


def test_testing_agent_runs_preflight_and_generated_api_suite(tmp_path: Path):
    generated_root, project = _generated(tmp_path)
    report_root = tmp_path / "reports"

    report = TestingAgent(generated_root, report_root).run(project)

    assert report.overall_status == "passed", report.model_dump()
    assert report.total > 10
    assert report.passed == report.total
    assert report.failed == 0
    assert any(case.test_id.startswith("preflight::") for case in report.cases)
    assert any(case.test_id.startswith("tests/test_api.py::") for case in report.cases)
    assert Path(report.report_path).is_file()
    saved = json.loads(Path(report.report_path).read_text(encoding="utf-8"))
    assert saved["overall_status"] == "passed"
    assert saved["total"] == report.total


def test_testing_agent_reports_table_level_coverage(tmp_path: Path):
    generated_root, project = _generated(tmp_path)
    report = TestingAgent(generated_root, tmp_path / "reports").run(project)

    coverage = {item.table_name: item for item in report.table_coverage}
    assert {"books", "students", "book_issues"}.issubset(coverage)
    assert coverage["books"].coverage_status == "covered"
    assert coverage["students"].coverage_status == "covered"
    # The current generated test baseline exercises read/list/validation for the
    # dependent table; required-FK CRUD lifecycle coverage is reported as partial.
    assert coverage["book_issues"].coverage_status == "partial"


def test_testing_agent_blocks_tampered_project_before_api_execution(tmp_path: Path):
    generated_root, project = _generated(tmp_path)
    source = project / "backend" / "main.py"
    source.write_text(source.read_text(encoding="utf-8") + "\n# tampered\n", encoding="utf-8")

    report = TestingAgent(generated_root, tmp_path / "reports").run(project)

    assert report.overall_status == "blocked"
    assert report.failed >= 1
    assert report.blocked == 1
    assert any(case.test_id == "preflight::file_integrity" and case.status == "failed" for case in report.cases)
    assert not report.stdout


def test_pytest_output_parser_extracts_individual_results():
    output = (
        "tests/test_api.py::test_health_endpoint PASSED [ 25%]\n"
        "tests/test_api.py::test_create_record FAILED [ 50%]\n"
        "tests/test_api.py::test_search SKIPPED [100%]\n"
    )
    cases = _parse_pytest_cases(output, "")
    assert [case.status for case in cases] == ["passed", "failed", "skipped"]
    assert cases[1].name == "test_create_record"


def test_langgraph_compatible_testing_node_returns_structured_report(tmp_path: Path, monkeypatch):
    from app.config import settings as settings_module
    from app.workflow.state import run_testing_node

    generated_root = tmp_path / "workspaces" / "generated"
    generated_root.mkdir(parents=True)
    project = ApplicationGenerator(output_root=generated_root).generate(
        sample_architecture_plan()
    ).project_dir
    monkeypatch.setattr(settings_module, "PROJECT_ROOT", tmp_path)

    result = run_testing_node({"project_path": str(project)})

    assert result["current_stage"] == "testing_complete"
    assert result["testing_report"]["overall_status"] == "passed"
    assert "testing" in result["completed_stages"]


def test_langgraph_testing_node_reports_missing_project_path():
    from app.workflow.state import run_testing_node

    result = run_testing_node({})
    assert result["current_stage"] == "failed"
    assert "project_path" in result["errors"][0]
