"""Testing Agent: validates a generated project and executes its bounded test suite.

The agent does not call an LLM. It derives a repeatable test run from the generated
application metadata, performs the Phase 5 non-executing validation first, then
runs only the reviewed generated pytest entry point in a bounded subprocess.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from app.execution.api_test_runner import run_generated_api_tests
from app.execution.project_validator import ProjectValidator
from app.schemas.testing_report import (
    TableCoverage,
    TestCaseResult,
    TestingReport,
)


_PYTEST_RESULT = re.compile(
    r"^(?P<nodeid>tests/test_api\.py::[^\s]+)\s+(?P<status>PASSED|FAILED|SKIPPED|ERROR)\b",
    re.MULTILINE,
)


def _category_for_check(name: str) -> str:
    if "sqlite" in name or "database" in name or "schema" in name:
        return "database"
    if "manifest" in name or "integrity" in name or "symlink" in name or "path" in name:
        return "security"
    if "syntax" in name or "python" in name:
        return "code_quality"
    if "config" in name or "requirements" in name or "required_files" in name:
        return "configuration"
    return "preflight"


def _parse_pytest_cases(stdout: str, stderr: str) -> list[TestCaseResult]:
    combined = (stdout or "") + "\n" + (stderr or "")
    results: list[TestCaseResult] = []
    for match in _PYTEST_RESULT.finditer(combined):
        raw_status = match.group("status").lower()
        status = "error" if raw_status == "error" else raw_status
        nodeid = match.group("nodeid")
        results.append(TestCaseResult(
            test_id=nodeid,
            name=nodeid.rsplit("::", 1)[-1],
            category="api",
            status=status,
            details=f"pytest reported {raw_status.upper()}.",
        ))
    return results


class TestingAgent:
    """Run preflight checks and generated API tests, then save a structured report."""

    __test__ = False  # Prevent pytest from treating this imported service as a test class.

    def __init__(
        self,
        generated_root: Path,
        report_root: Path,
        timeout_seconds: int = 60,
    ) -> None:
        self.generated_root = Path(generated_root).resolve()
        self.report_root = Path(report_root).resolve()
        self.timeout_seconds = max(5, int(timeout_seconds))
        self.validator = ProjectValidator(self.generated_root)

    @staticmethod
    def _load_config(project: Path) -> dict[str, Any]:
        return json.loads((project / "application_config.json").read_text(encoding="utf-8"))

    @staticmethod
    def _coverage(config: dict[str, Any], executed_ids: list[str], preflight_passed: bool) -> list[TableCoverage]:
        coverage: list[TableCoverage] = []
        for table in config.get("tables", []):
            table_name = table.get("table_name", "unknown")
            matching = [test_id for test_id in executed_ids if f"[{table_name}]" in test_id]
            executed_operations: set[str] = set()
            for test_id in matching:
                lowered = test_id.lower()
                if "test_list_search_and_pagination" in lowered:
                    executed_operations.update({"list", "search", "pagination"})
                if "test_missing_record_returns_404" in lowered:
                    executed_operations.add("read_not_found")
                if "test_unknown_fields_are_rejected" in lowered:
                    executed_operations.add("unknown_field_validation")
                if "test_missing_required_fields_are_rejected" in lowered:
                    executed_operations.add("required_field_validation")
                if "test_crud_lifecycle_for_each_independent_table" in lowered:
                    executed_operations.update({"create", "read", "update", "delete"})

            expected = [
                "list", "search", "pagination", "read", "read_not_found",
                "create", "update", "delete", "unknown_field_validation",
            ]
            if any(field.get("required") for field in table.get("create_fields", [])):
                expected.append("required_field_validation")
            status = "not_run" if not matching else (
                "covered" if preflight_passed and set(expected).issubset(executed_operations) else "partial"
            )
            coverage.append(TableCoverage(
                table_name=table_name,
                expected_operations=expected,
                executed_test_ids=matching,
                coverage_status=status,
            ))
        return coverage

    def run(self, project_dir: Path) -> TestingReport:
        project = Path(project_dir).resolve(strict=True)
        validation = self.validator.validate(project)
        cases: list[TestCaseResult] = []

        for check in validation.checks:
            cases.append(TestCaseResult(
                test_id=f"preflight::{check.name}",
                name=check.name,
                category=_category_for_check(check.name),
                status="passed" if check.passed else "failed",
                details=check.detail,
            ))

        stdout = ""
        stderr = ""
        api_passed = False
        api_result = None
        if validation.passed:
            api_result = run_generated_api_tests(project, timeout_seconds=self.timeout_seconds)
            stdout = api_result.stdout
            stderr = api_result.stderr
            cases.extend(_parse_pytest_cases(stdout, stderr))
            api_passed = api_result.passed
            if not any(case.category == "api" for case in cases):
                cases.append(TestCaseResult(
                    test_id="api::generated_api_suite",
                    name="generated_api_suite",
                    category="api",
                    status="passed" if api_passed else "failed",
                    details=api_result.detail,
                ))
        else:
            cases.append(TestCaseResult(
                test_id="api::generated_api_suite",
                name="generated_api_suite",
                category="api",
                status="blocked",
                details="API tests were not run because project preflight validation failed.",
            ))

        try:
            config = self._load_config(project) if validation.passed else {"tables": []}
        except (OSError, json.JSONDecodeError):
            config = {"tables": []}

        executed_ids = [case.test_id for case in cases if case.category == "api"]
        coverage = self._coverage(config, executed_ids, validation.passed and api_passed)

        passed_count = sum(case.status == "passed" for case in cases)
        failed_count = sum(case.status in {"failed", "error"} for case in cases)
        skipped_count = sum(case.status == "skipped" for case in cases)
        blocked_count = sum(case.status == "blocked" for case in cases)
        overall = "passed" if validation.passed and api_passed and failed_count == 0 else (
            "blocked" if not validation.passed else "failed"
        )

        report = TestingReport(
            project_name=validation.application_name,
            project_path=str(project),
            overall_status=overall,
            total=len(cases),
            passed=passed_count,
            failed=failed_count,
            skipped=skipped_count,
            blocked=blocked_count,
            cases=cases,
            table_coverage=coverage,
            stdout=stdout[-16000:],
            stderr=stderr[-10000:],
            created_at=datetime.now(),
        )

        self.report_root.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", project.name).strip("_") or "generated_app"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = self.report_root / f"{safe_name}_testing_{timestamp}.json"
        report.report_path = str(report_path)
        report_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return report
