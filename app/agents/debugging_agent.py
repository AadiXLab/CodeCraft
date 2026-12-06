"""Controlled, offline Debugging Agent for CodeCraft-generated applications.

The agent diagnoses the generated API test report and applies only narrowly
allow-listed deterministic repairs to reviewed template-generated files. It
never evaluates generated code, invokes a shell, installs packages, or asks an
LLM to rewrite arbitrary project files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from app.agents.testing_agent import TestingAgent
from app.execution.project_validator import ProjectValidator
from app.schemas.debugging_report import (
    DebuggingReport,
    DiagnosticItem,
    RepairAction,
)
from app.schemas.testing_report import TestingReport


_SAFE_IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")
_DYNAMIC_CREATE_STATUS = "status_code=int(table.get(\"create_status_code\", 200)),"
_KNOWN_BROKEN_CREATE_STATUS = "status_code=200,"


class DebuggingAgentError(RuntimeError):
    """Raised when the selected project or report is not safe to process."""


class DebuggingAgent:
    """Diagnose failures and apply up to two reviewed, reversible repairs."""

    def __init__(
        self,
        generated_root: Path,
        report_root: Path,
        backup_root: Path | None = None,
        max_attempts: int = 2,
        timeout_seconds: int = 60,
    ) -> None:
        self.generated_root = Path(generated_root).resolve()
        self.report_root = Path(report_root).resolve()
        self.backup_root = Path(backup_root or (self.report_root.parent / "backups")).resolve()
        self.max_attempts = max(1, min(int(max_attempts), 2))
        self.timeout_seconds = max(5, int(timeout_seconds))
        self.validator = ProjectValidator(self.generated_root)

    def run(
        self,
        project_dir: Path,
        testing_report: TestingReport | dict[str, Any] | None = None,
    ) -> DebuggingReport:
        project = Path(project_dir).resolve(strict=True)
        if not project.is_dir() or project.parent != self.generated_root:
            raise DebuggingAgentError(
                "Debugging is restricted to a generated project directly under workspaces/generated."
            )
        if any(path.is_symlink() for path in project.rglob("*")):
            raise DebuggingAgentError("Symbolic links are not allowed in a generated project.")

        if testing_report is None:
            initial = TestingAgent(
                self.generated_root, self.report_root / "testing", self.timeout_seconds
            ).run(project)
        elif isinstance(testing_report, TestingReport):
            initial = testing_report
        else:
            initial = TestingReport.model_validate(testing_report)

        if Path(initial.project_path).resolve() != project:
            raise DebuggingAgentError("The supplied testing report belongs to a different generated project.")

        diagnostics: list[DiagnosticItem] = []
        repairs: list[RepairAction] = []
        final = initial
        attempts = 0
        backup_dir: Path | None = None
        overall = "no_action"

        if initial.overall_status == "passed":
            diagnostics.append(DiagnosticItem(
                code="no_failing_tests",
                severity="info",
                summary="No debugging action is required.",
                explanation="The latest Testing Agent report shows that all preflight and generated API tests passed.",
                evidence=[f"Testing report: {initial.report_path or 'not persisted'}"],
                suggested_action="Continue to the next CodeCraft workflow stage.",
            ))
        elif initial.overall_status == "blocked":
            overall = "blocked"
            diagnostics.extend(self._diagnose(initial))
            diagnostics.append(DiagnosticItem(
                code="preflight_blocked",
                severity="error",
                summary="Automatic repairs were blocked by project preflight validation.",
                explanation="The integrity, path, manifest or runtime checks did not pass. The Debugging Agent will not modify a project that fails its trust checks.",
                suggested_action="Regenerate the application from its validated ArchitecturePlan, then run the Testing Agent again.",
            ))
        else:
            overall = "diagnosed"
            diagnostics.extend(self._diagnose(initial))
            for attempt in range(1, self.max_attempts + 1):
                attempts = attempt
                validation = self.validator.validate(project)
                if not validation.passed:
                    overall = "blocked"
                    diagnostics.append(DiagnosticItem(
                        code="preflight_failed_before_repair",
                        severity="error",
                        summary="Project trust checks failed before a repair could be applied.",
                        explanation="No source files were changed because the project no longer matches its trusted generation manifest or fails another preflight check.",
                        evidence=[f"{item.name}: {item.detail}" for item in validation.checks if not item.passed],
                        suggested_action="Regenerate the project rather than repairing a modified or untrusted workspace.",
                    ))
                    break

                candidate = self._repair_create_status_contract(project)
                if candidate is None:
                    break

                relative_path, before_bytes, after_bytes, repair_id, description = candidate
                attempt_backup = self._backup_file(project, relative_path, attempt)
                before_hash = hashlib.sha256(before_bytes).hexdigest()
                try:
                    self._write_bytes(project / relative_path, after_bytes)
                    self._refresh_manifest_hash(project, relative_path)
                    post_validation = self.validator.validate(project)
                    if not post_validation.passed:
                        raise DebuggingAgentError(
                            "The repaired project did not pass post-repair preflight validation."
                        )
                    action = RepairAction(
                        repair_id=repair_id,
                        file_path=relative_path,
                        description=description,
                        status="applied",
                        backup_path=str(attempt_backup),
                        before_sha256=before_hash,
                        after_sha256=hashlib.sha256(after_bytes).hexdigest(),
                    )
                    repairs.append(action)
                    backup_dir = attempt_backup.parent
                except Exception:
                    self._restore_file(project / relative_path, attempt_backup)
                    self._refresh_manifest_hash(project, relative_path)
                    repairs.append(RepairAction(
                        repair_id=repair_id,
                        file_path=relative_path,
                        description=description,
                        status="rolled_back",
                        backup_path=str(attempt_backup),
                        before_sha256=before_hash,
                        after_sha256=None,
                    ))
                    diagnostics.append(DiagnosticItem(
                        code="repair_rolled_back",
                        severity="error",
                        summary="A proposed repair failed post-repair validation and was rolled back.",
                        explanation="The original file was restored from its backup; no unvalidated change was retained.",
                        suggested_action="Review the generated project manually or regenerate it from the saved architecture.",
                    ))
                    overall = "failed"
                    break

                # Re-run the complete Testing Agent after each applied repair.
                final = TestingAgent(
                    self.generated_root, self.report_root / "testing", self.timeout_seconds
                ).run(project)
                if final.overall_status == "passed":
                    overall = "fixed"
                    diagnostics.append(DiagnosticItem(
                        code="repair_verified",
                        severity="info",
                        summary="The controlled repair was verified by a fresh test run.",
                        explanation="The modified project passed preflight validation and the generated API test suite after the correction.",
                        evidence=[f"Final testing report: {final.report_path or 'not persisted'}"],
                        suggested_action="Review the repair and keep the generated backup for rollback history.",
                    ))
                    break
                diagnostics.extend(self._diagnose(final))
                # This Phase 8 release intentionally has one narrowly scoped
                # automatic repair. Do not repeat an identical patch attempt.
                overall = "diagnosed"
                break

        if initial.overall_status == "failed" and not repairs and overall == "diagnosed":
            diagnostics.append(DiagnosticItem(
                code="no_allowlisted_repair",
                severity="warning",
                summary="No safe automatic repair matched this failure.",
                explanation="The agent only applies reviewed, deterministic changes. It does not rewrite arbitrary Python code or modify dependencies.",
                suggested_action="Use the diagnostic evidence to fix the source template, then regenerate and re-test the application.",
            ))

        self.report_root.mkdir(parents=True, exist_ok=True)
        report = DebuggingReport(
            project_name=project.name,
            project_path=str(project),
            overall_status=overall,
            initial_testing_status=initial.overall_status,
            final_testing_status=final.overall_status,
            attempts=attempts,
            max_attempts=self.max_attempts,
            diagnostics=diagnostics,
            repairs=repairs,
            initial_testing_report_path=initial.report_path,
            final_testing_report_path=final.report_path,
            backup_directory=str(backup_dir) if backup_dir else None,
        )
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", project.name).strip("_") or "generated_app"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = self.report_root / f"{safe_name}_debugging_{timestamp}_{uuid4().hex[:6]}.json"
        report.report_path = str(report_path)
        report_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return report

    @staticmethod
    def _load_json(path: Path) -> dict[str, Any]:
        return json.loads(path.read_text(encoding="utf-8"))

    def _repair_create_status_contract(self, project: Path):
        """Repair one known mismatch: RAG requires HTTP 201 but route is hard-coded 200.

        The generated runtime config is the source of truth for the expected
        create status. The patch is allowed only when the project manifest is
        valid, the RAG policy is present, and exactly one reviewed code pattern
        matches in backend/main.py.
        """
        try:
            config = self._load_json(project / "application_config.json")
            manifest = self._load_json(project / ".codecraft-manifest.json")
        except (OSError, json.JSONDecodeError):
            return None
        policy_ids = set(config.get("rag_generation", {}).get("policy_ids", []))
        if "rest_create_status_201" not in policy_ids:
            return None

        tables = config.get("tables", [])
        if not tables or any(int(table.get("create_status_code", 200)) != 201 for table in tables):
            return None

        relative_path = "backend/main.py"
        if relative_path not in manifest.get("files", {}):
            return None
        source_path = project / relative_path
        try:
            source = source_path.read_text(encoding="utf-8")
        except OSError:
            return None
        count = source.count(_KNOWN_BROKEN_CREATE_STATUS)
        if count != 1:
            return None
        repaired = source.replace(_KNOWN_BROKEN_CREATE_STATUS, _DYNAMIC_CREATE_STATUS, 1)
        return (
            relative_path,
            source.encode("utf-8"),
            repaired.encode("utf-8"),
            "restore_config_driven_post_status",
            "Restored the generated POST route to use the validated create_status_code from application_config.json.",
        )

    def _backup_file(self, project: Path, relative_path: str, attempt: int) -> Path:
        rel = PurePosixPath(relative_path)
        if rel.is_absolute() or ".." in rel.parts or "\\" in relative_path:
            raise DebuggingAgentError("Unsafe repair path rejected.")
        source = (project / Path(*rel.parts)).resolve(strict=True)
        if project not in source.parents or source.is_symlink() or not source.is_file():
            raise DebuggingAgentError("Repair target is not a safe regular file inside the project.")
        run_dir = self.backup_root / project.name / f"attempt_{attempt}_{uuid4().hex[:8]}"
        target = run_dir / Path(*rel.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        return target

    @staticmethod
    def _write_bytes(path: Path, content: bytes) -> None:
        temporary = path.with_suffix(path.suffix + ".codecraft-tmp")
        temporary.write_bytes(content)
        os.replace(temporary, path)

    @staticmethod
    def _restore_file(target: Path, backup: Path) -> None:
        shutil.copy2(backup, target)

    @staticmethod
    def _refresh_manifest_hash(project: Path, relative_path: str) -> None:
        manifest_path = project / ".codecraft-manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if relative_path not in manifest.get("files", {}):
            raise DebuggingAgentError("Cannot update a file that is not listed in the generation manifest.")
        manifest["files"][relative_path] = hashlib.sha256((project / relative_path).read_bytes()).hexdigest()
        temporary = manifest_path.with_suffix(".json.codecraft-tmp")
        temporary.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(temporary, manifest_path)

    @staticmethod
    def _diagnose(report: TestingReport) -> list[DiagnosticItem]:
        text = "\n".join([report.stdout or "", report.stderr or ""]).lower()
        failed = [case for case in report.cases if case.status in {"failed", "error"}]
        evidence = [case.details for case in failed[:5]] + [case.test_id for case in failed[:5]]

        if "no such table" in text or "no such column" in text:
            return [DiagnosticItem(
                code="sqlite_schema_mismatch",
                severity="error",
                summary="Generated API tests report a missing SQLite table or column.",
                explanation="The runtime query references a schema object that SQLite cannot find. This version does not rewrite database migrations automatically.",
                evidence=evidence,
                suggested_action="Compare application_config.json with database_schema.sql and regenerate the application if the architecture changed.",
            )]
        if "module not found" in text or "modulenotfounderror" in text or "no module named" in text:
            return [DiagnosticItem(
                code="missing_python_dependency",
                severity="error",
                summary="A required Python module could not be imported.",
                explanation="The generated application is missing an importable dependency in the current interpreter.",
                evidence=evidence,
                suggested_action="Check the generated requirements.txt and install only reviewed, allow-listed dependencies in the generated app environment.",
            )]
        if "syntaxerror" in text or any("syntax" in item.name.lower() for item in failed):
            return [DiagnosticItem(
                code="python_syntax_error",
                severity="error",
                summary="A generated Python file has a syntax error.",
                explanation="The current safe repair registry does not rewrite arbitrary Python syntax.",
                evidence=evidence,
                suggested_action="Inspect the reported filename and line number, correct the source template, then regenerate the project.",
            )]
        if "timed out" in text or "timeout" in text:
            return [DiagnosticItem(
                code="test_timeout",
                severity="warning",
                summary="The generated API test suite exceeded its execution timeout.",
                explanation="A timeout may indicate a hanging route, slow startup or an unbounded test.",
                evidence=evidence,
                suggested_action="Inspect the last test output and reduce blocking operations; do not increase the timeout until the cause is understood.",
            )]
        if "assert 200 == 201" in text or "assert 200 == 201" in (report.stdout + report.stderr).lower():
            return [DiagnosticItem(
                code="post_status_contract_mismatch",
                severity="error",
                summary="A generated POST endpoint returned HTTP 200 where the specification expects HTTP 201.",
                explanation="The route may have a hard-coded response status instead of reading the validated application configuration.",
                evidence=evidence,
                suggested_action="When the RAG HTTP 201 policy is present, restore the config-driven route status. Otherwise review the API contract.",
            )]
        if failed:
            return [DiagnosticItem(
                code="unclassified_test_failure",
                severity="error",
                summary="One or more generated application tests failed.",
                explanation="The failure did not match a Phase 8 allow-listed automatic repair pattern.",
                evidence=evidence,
                suggested_action="Inspect the failing test output and make a source-template correction before regenerating.",
            )]
        return [DiagnosticItem(
            code="testing_report_not_passed",
            severity="warning",
            summary="The Testing Agent did not report a successful result.",
            explanation="No recognizable API failure signature was found in the structured report.",
            evidence=evidence,
            suggested_action="Open the testing report and inspect blocked or skipped checks.",
        )]
