from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.agents.debugging_agent import DebuggingAgent
from app.agents.testing_agent import TestingAgent
from app.generator.application_generator import ApplicationGenerator
from tests.architecture_samples import sample_architecture_plan


def _generated(tmp_path: Path, *, rag_policy: bool = False):
    generated_root = tmp_path / "workspaces" / "generated"
    generated_root.mkdir(parents=True)
    context = None
    if rag_policy:
        context = {
            "enabled": True,
            "retrieval_method": "sqlite_test_fixture",
            "embedding_model": "fixture",
            "policy_ids": ["rest_create_status_201"],
            "results": [
                {
                    "source": "fastapi_crud_patterns.md",
                    "title": "FastAPI creation responses",
                    "content": "Use HTTP 201 for successful resource creation.",
                    "score": 0.9,
                }
            ],
        }
    project = ApplicationGenerator(output_root=generated_root).generate(
        sample_architecture_plan(), rag_context=context
    ).project_dir
    return generated_root, project


def _refresh_manifest(project: Path, relative: str) -> None:
    manifest_path = project / ".codecraft-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"][relative] = hashlib.sha256((project / relative).read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def test_debugging_agent_returns_no_action_when_tests_pass(tmp_path: Path):
    generated_root, project = _generated(tmp_path)
    agent = DebuggingAgent(generated_root, tmp_path / "reports")

    report = agent.run(project)

    assert report.overall_status == "no_action"
    assert report.initial_testing_status == "passed"
    assert report.final_testing_status == "passed"
    assert not report.repairs
    assert Path(report.report_path).is_file()


def test_debugging_agent_repairs_known_post_status_mismatch_and_retests(tmp_path: Path):
    generated_root, project = _generated(tmp_path, rag_policy=True)
    main_path = project / "backend" / "main.py"
    source = main_path.read_text(encoding="utf-8")
    correct = 'status_code=int(table.get("create_status_code", 200)),'
    assert source.count(correct) == 1
    main_path.write_text(source.replace(correct, "status_code=200,", 1), encoding="utf-8")
    # Simulate a trusted generated-file defect, not external tampering: keep the
    # manifest current so the Testing Agent can execute the API suite.
    _refresh_manifest(project, "backend/main.py")

    initial = TestingAgent(generated_root, tmp_path / "reports" / "testing").run(project)
    assert initial.overall_status == "failed", initial.model_dump()

    report = DebuggingAgent(
        generated_root,
        tmp_path / "reports" / "debugging",
        backup_root=tmp_path / "backups",
    ).run(project, initial)

    assert report.overall_status == "fixed", report.model_dump()
    assert report.initial_testing_status == "failed"
    assert report.final_testing_status == "passed"
    assert report.attempts == 1
    assert len(report.repairs) == 1
    assert report.repairs[0].status == "applied"
    assert Path(report.repairs[0].backup_path).is_file()
    assert 'status_code=int(table.get("create_status_code", 200)),' in main_path.read_text(encoding="utf-8")


def test_debugging_agent_blocks_manifest_tampering(tmp_path: Path):
    generated_root, project = _generated(tmp_path, rag_policy=True)
    main_path = project / "backend" / "main.py"
    main_path.write_text(main_path.read_text(encoding="utf-8") + "\n# unauthorized modification\n", encoding="utf-8")
    initial = TestingAgent(generated_root, tmp_path / "reports" / "testing").run(project)
    assert initial.overall_status == "blocked"

    report = DebuggingAgent(generated_root, tmp_path / "reports" / "debugging").run(project, initial)

    assert report.overall_status == "blocked"
    assert not report.repairs


def test_debugging_agent_does_not_patch_unknown_failures(tmp_path: Path):
    generated_root, project = _generated(tmp_path)
    initial = TestingAgent(generated_root, tmp_path / "reports" / "testing").run(project)
    payload = initial.model_dump(mode="json")
    payload["overall_status"] = "failed"
    payload["stderr"] = "An unfamiliar integration exception occurred."
    payload["failed"] = 1
    payload["passed"] = max(0, payload["total"] - 1)
    payload["cases"] = [
        {
            "test_id": "tests/test_api.py::test_unfamiliar_failure",
            "name": "test_unfamiliar_failure",
            "category": "api",
            "status": "failed",
            "details": "Unfamiliar integration failure.",
        }
    ]

    report = DebuggingAgent(generated_root, tmp_path / "reports" / "debugging").run(project, payload)

    assert report.overall_status == "diagnosed"
    assert not report.repairs
    assert any(item.code == "unclassified_test_failure" for item in report.diagnostics)


def test_debugging_agent_rejects_report_for_different_project(tmp_path: Path):
    generated_root, project = _generated(tmp_path)
    report = TestingAgent(generated_root, tmp_path / "reports" / "testing").run(project)
    payload = report.model_dump(mode="json")
    payload["project_path"] = str(tmp_path / "somewhere-else")

    try:
        DebuggingAgent(generated_root, tmp_path / "reports" / "debugging").run(project, payload)
    except Exception as exc:
        assert "different generated project" in str(exc)
    else:
        raise AssertionError("Expected report/project mismatch to be rejected.")
