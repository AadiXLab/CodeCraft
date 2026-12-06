from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pytest

from app.execution.execution_service import ProjectExecutionService
from app.execution.process_manager import ApplicationExecutionError, ApplicationProcessManager
from app.execution.project_validator import ProjectValidator, ProjectValidationError
from app.generator.application_generator import ApplicationGenerator
from tests.architecture_samples import sample_architecture_plan


@pytest.fixture()
def generated_project(tmp_path: Path):
    root = tmp_path / "generated"
    result = ApplicationGenerator(output_root=root).generate(sample_architecture_plan())
    return root, result.project_dir


def test_generator_writes_integrity_manifest(generated_project):
    _, project = generated_project
    manifest = json.loads((project / ".codecraft-manifest.json").read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == 1
    assert "backend/main.py" in manifest["files"]
    assert "database_schema.sql" in manifest["files"]


def test_project_validator_passes_generated_project(generated_project):
    root, project = generated_project
    report = ProjectValidator(root).validate(project)
    assert report.passed, report.to_dict()
    assert {item.name for item in report.checks} >= {
        "generation_manifest", "file_integrity", "python_syntax",
        "runtime_config", "sqlite_schema", "requirements_allowlist",
    }


def test_validator_detects_modified_generated_source(generated_project):
    root, project = generated_project
    source = project / "backend" / "main.py"
    source.write_text(source.read_text(encoding="utf-8") + "\n# modified\n", encoding="utf-8")
    report = ProjectValidator(root).validate(project)
    assert not report.passed
    assert any(item.name == "file_integrity" and not item.passed for item in report.checks)


def test_validator_rejects_project_outside_workspace(tmp_path: Path):
    root = tmp_path / "generated"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    with pytest.raises(ProjectValidationError):
        ProjectValidator(root).validate(outside)


def test_execution_service_runs_generated_api_tests(generated_project, tmp_path: Path):
    root, project = generated_project
    service = ProjectExecutionService(root, tmp_path / "reports")
    report = service.validate_and_test(project)
    assert report["passed"], report
    assert report["api_tests"]["passed"], report["api_tests"]
    assert Path(report["report_path"]).is_file()


def test_process_manager_starts_and_stops_validated_application(generated_project, tmp_path: Path):
    root, project = generated_project
    manager = ApplicationProcessManager(root, tmp_path / "logs", startup_timeout=15)
    running = manager.start(project)
    try:
        assert running.is_running
        with urllib.request.urlopen(running.url + "/api/health", timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
        assert response.status == 200
        assert payload["status"] == "ok"
    finally:
        manager.stop(running)
    assert not running.is_running


def test_process_manager_blocks_tampered_project(generated_project, tmp_path: Path):
    root, project = generated_project
    main_file = project / "backend" / "main.py"
    main_file.write_text(main_file.read_text(encoding="utf-8") + "\n# tampered\n", encoding="utf-8")
    manager = ApplicationProcessManager(root, tmp_path / "logs")
    with pytest.raises(ApplicationExecutionError, match="validation failed"):
        manager.start(project)
