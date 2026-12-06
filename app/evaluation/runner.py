"""Offline end-to-end benchmark runner for CodeCraft's generated application pipeline."""
from __future__ import annotations

import statistics
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from app.agents.debugging_agent import DebuggingAgent
from app.agents.offline_architecture import OfflineArchitecturePlanner
from app.agents.testing_agent import TestingAgent
from app.config.settings import PROJECT_ROOT
from app.evaluation.cases import BenchmarkCase, get_benchmark_cases
from app.evaluation.models import AggregateMetrics, BenchmarkCaseResult, EvaluationReport
from app.evaluation.reporting import write_evaluation_report
from app.generator.application_generator import ApplicationGenerator
from app.rag.pipeline import RAGService
from app.schemas.testing_report import TestingReport


class BenchmarkRunner:
    """Run curated benchmark cases end-to-end without making Gemini API calls."""

    def __init__(
        self,
        *,
        project_root: Path | None = None,
        knowledge_base_dir: Path | None = None,
        rag_database_path: Path | None = None,
        timeout_seconds: int = 75,
    ) -> None:
        self.project_root = Path(project_root or PROJECT_ROOT).resolve()
        self.generated_root = self.project_root / "workspaces" / "benchmark_generated"
        self.testing_reports = self.project_root / "data" / "evaluation" / "testing_reports"
        self.debug_reports = self.project_root / "data" / "evaluation" / "debugging_reports"
        self.debug_backups = self.project_root / "data" / "evaluation" / "debugging_backups"
        self.output_dir = self.project_root / "data" / "evaluation" / "reports"
        self.timeout_seconds = max(10, min(int(timeout_seconds), 180))
        self.rag = RAGService(
            knowledge_base_dir=knowledge_base_dir or (self.project_root / "knowledge_base"),
            database_path=rag_database_path or (self.project_root / "data" / "rag" / "codecraft_vectors.sqlite3"),
        )

    @staticmethod
    def _case_result_template(case: BenchmarkCase) -> dict:
        return {
            "case_id": case.case_id,
            "application_name": case.specification.application_name,
            "status": "error",
            "reference_spec_valid": not case.validate_reference(),
            "generation_succeeded": False,
            "preflight_passed": False,
            "testing_status": "not_run",
            "retrieved_sources": [],
            "expected_sources": list(case.expected_rag_sources),
            "debugging_status": "not_attempted",
        }

    def run_case(self, case: BenchmarkCase, *, debug_failures: bool = False) -> BenchmarkCaseResult:
        values = self._case_result_template(case)
        started = time.perf_counter()
        stage_seconds = {"architecture": 0.0, "rag": 0.0, "generation": 0.0, "testing": 0.0}
        try:
            if case.validate_reference():
                raise ValueError("Invalid reference benchmark fixture: " + ", ".join(case.validate_reference()))

            stage = time.perf_counter()
            architecture = OfflineArchitecturePlanner().run(case.specification)
            stage_seconds["architecture"] = time.perf_counter() - stage

            stage = time.perf_counter()
            rag_context = self.rag.retrieve_for_architecture(architecture, top_k=8)
            stage_seconds["rag"] = time.perf_counter() - stage
            values["retrieved_sources"] = rag_context.sources
            values["rag_policy_ids"] = rag_context.policy_ids
            hits = set(case.expected_rag_sources).intersection(rag_context.sources)
            values["expected_source_recall_at_k"] = len(hits) / len(case.expected_rag_sources) if case.expected_rag_sources else None
            scores = [float(item.get("score", 0.0)) for item in rag_context.results]
            values["average_retrieval_score"] = statistics.mean(scores) if scores else None

            stage = time.perf_counter()
            generated = ApplicationGenerator(output_root=self.generated_root).generate(
                architecture, rag_context=rag_context.to_dict()
            )
            stage_seconds["generation"] = time.perf_counter() - stage
            values.update({
                "generation_succeeded": generated.project_dir.is_dir() and generated.archive_path.is_file(),
                "project_path": str(generated.project_dir),
                "archive_path": str(generated.archive_path),
            })

            stage = time.perf_counter()
            tester = TestingAgent(
                self.generated_root,
                self.testing_reports,
                timeout_seconds=self.timeout_seconds,
            )
            testing_report = tester.run(generated.project_dir)
            stage_seconds["testing"] = time.perf_counter() - stage
            values["testing_status"] = testing_report.overall_status
            values["preflight_passed"] = all(
                case_result.status == "passed"
                for case_result in testing_report.cases
                if case_result.category != "api"
            )
            api_cases = [item for item in testing_report.cases if item.category == "api"]
            values["api_tests_total"] = len(api_cases)
            values["api_tests_passed"] = sum(item.status == "passed" for item in api_cases)
            values["api_tests_failed"] = sum(item.status in {"failed", "error", "blocked"} for item in api_cases)
            values["api_test_pass_rate"] = (
                values["api_tests_passed"] / len(api_cases) if api_cases else None
            )
            values["testing_report_path"] = testing_report.report_path

            if testing_report.overall_status != "passed" and debug_failures:
                debug_report = DebuggingAgent(
                    self.generated_root,
                    self.debug_reports,
                    backup_root=self.debug_backups,
                    max_attempts=2,
                    timeout_seconds=self.timeout_seconds,
                ).run(generated.project_dir, testing_report=testing_report)
                values["debugging_status"] = debug_report.overall_status
                values["debugging_succeeded"] = debug_report.overall_status == "fixed"
                if debug_report.final_testing_status:
                    values["testing_status"] = debug_report.final_testing_status

            end_status = "passed" if (
                values["generation_succeeded"]
                and values["preflight_passed"]
                and values["testing_status"] == "passed"
            ) else "failed"
            values["status"] = end_status
        except Exception as exc:
            values["error"] = f"{type(exc).__name__}: {exc}"
            values["status"] = "error"
        values.update({
            "architecture_seconds": stage_seconds["architecture"],
            "rag_seconds": stage_seconds["rag"],
            "code_generation_seconds": stage_seconds["generation"],
            "testing_seconds": stage_seconds["testing"],
            "end_to_end_seconds": time.perf_counter() - started,
        })
        return BenchmarkCaseResult.model_validate(values)

    @staticmethod
    def aggregate(results: list[BenchmarkCaseResult]) -> AggregateMetrics:
        total = len(results)
        passed = sum(item.status == "passed" for item in results)
        generated = sum(item.generation_succeeded for item in results)
        api_total = sum(item.api_tests_total for item in results)
        api_passed = sum(item.api_tests_passed for item in results)
        recalls = [item.expected_source_recall_at_k for item in results if item.expected_source_recall_at_k is not None]
        scores = [item.average_retrieval_score for item in results if item.average_retrieval_score is not None]
        durations = [item.end_to_end_seconds for item in results]
        debug_cases = [item for item in results if item.debugging_succeeded is not None]
        debug_success = sum(item.debugging_succeeded is True for item in debug_cases)
        return AggregateMetrics(
            cases_total=total,
            cases_passed=passed,
            generation_success_rate=generated / total if total else 0.0,
            end_to_end_success_rate=passed / total if total else 0.0,
            api_tests_total=api_total,
            api_tests_passed=api_passed,
            api_test_pass_rate=api_passed / api_total if api_total else None,
            average_expected_source_recall_at_k=statistics.mean(recalls) if recalls else None,
            average_retrieval_score=statistics.mean(scores) if scores else None,
            average_end_to_end_seconds=statistics.mean(durations) if durations else None,
            debugging_cases_attempted=len(debug_cases),
            debugging_success_rate=(debug_success / len(debug_cases)) if debug_cases else None,
            requirement_understanding_accuracy=None,
            requirement_accuracy_status="not_measured",
            requirement_accuracy_note=(
                "This benchmark uses curated Pydantic ApplicationSpec fixtures to isolate offline architecture, "
                "RAG, generation and testing. Requirement Agent / Gemini extraction accuracy is not measured."
            ),
        )

    def run_suite(
        self,
        case_ids: list[str] | None = None,
        *,
        debug_failures: bool = False,
    ) -> EvaluationReport:
        available = {case.case_id: case for case in get_benchmark_cases()}
        selected = list(available.values()) if not case_ids else [available[item] for item in case_ids]
        if not selected:
            raise ValueError("Select at least one benchmark case.")
        unknown = set(case_ids or []) - set(available)
        if unknown:
            raise ValueError(f"Unknown benchmark case IDs: {sorted(unknown)}")

        started_at = datetime.now()
        timer = time.perf_counter()
        results = [self.run_case(case, debug_failures=debug_failures) for case in selected]
        completed_at = datetime.now()
        report = EvaluationReport(
            run_id=uuid4().hex[:12],
            started_at=started_at,
            completed_at=completed_at,
            total_duration_seconds=time.perf_counter() - timer,
            cases=results,
            metrics=self.aggregate(results),
            limitations=[
                "Offline architecture uses deterministic rules and does not evaluate the Gemini Requirement Agent.",
                "RAG embeddings are local feature-hashed lexical vectors, not transformer semantic embeddings.",
                "Expected-source recall@k is measured against the curated source list for each case; it is not a human relevance judgment.",
                "The generated application is a controlled CRUD baseline; domain-specific workflows, authentication and advanced charts may need manual extension.",
                "Timing results depend on the local machine, Python version, installed packages and filesystem.",
                "A debugging success rate is reported only when a benchmark case actually enters the debugging path.",
            ],
        )
        return write_evaluation_report(report, self.output_dir)
