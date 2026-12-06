"""Orchestrate generated-project validation and API tests, then save a report."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from app.execution.api_test_runner import run_generated_api_tests
from app.execution.project_validator import ProjectValidator


class ProjectExecutionService:
    def __init__(self, generated_root: Path, report_root: Path):
        self.generated_root = Path(generated_root).resolve()
        self.report_root = Path(report_root).resolve()
        self.validator = ProjectValidator(self.generated_root)

    def validate_and_test(self, project_dir: Path) -> dict[str, Any]:
        report = self.validator.validate(project_dir)
        result = report.to_dict()
        result["api_tests"] = None
        if report.passed:
            api_test_result = run_generated_api_tests(Path(report.project_path))
            result["api_tests"] = api_test_result.to_dict()
            result["checks"].append({
                "name": "generated_api_tests",
                "passed": api_test_result.passed,
                "detail": api_test_result.detail,
            })
        result["passed"] = all(item["passed"] for item in result["checks"])
        result["created_at"] = datetime.now().isoformat(timespec="seconds")

        self.report_root.mkdir(parents=True, exist_ok=True)
        safe_name = Path(report.project_path).name.replace(" ", "_")
        report_path = self.report_root / f"{safe_name}_validation_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        report_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        result["report_path"] = str(report_path)
        return result
