"""Validated data contracts for benchmark and human-evaluation reports."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BenchmarkCaseResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    application_name: str
    status: Literal["passed", "failed", "error"]
    reference_spec_valid: bool = False
    generation_succeeded: bool = False
    preflight_passed: bool = False
    testing_status: Literal["passed", "failed", "blocked", "not_run"] = "not_run"
    api_tests_total: int = 0
    api_tests_passed: int = 0
    api_tests_failed: int = 0
    api_test_pass_rate: float | None = None
    retrieved_sources: list[str] = Field(default_factory=list)
    expected_sources: list[str] = Field(default_factory=list)
    expected_source_recall_at_k: float | None = None
    average_retrieval_score: float | None = None
    rag_policy_ids: list[str] = Field(default_factory=list)
    architecture_seconds: float = 0.0
    rag_seconds: float = 0.0
    code_generation_seconds: float = 0.0
    testing_seconds: float = 0.0
    end_to_end_seconds: float = 0.0
    project_path: str | None = None
    archive_path: str | None = None
    testing_report_path: str | None = None
    debugging_status: str = "not_attempted"
    debugging_succeeded: bool | None = None
    error: str | None = None


class AggregateMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cases_total: int = 0
    cases_passed: int = 0
    generation_success_rate: float = 0.0
    end_to_end_success_rate: float = 0.0
    api_tests_total: int = 0
    api_tests_passed: int = 0
    api_test_pass_rate: float | None = None
    average_expected_source_recall_at_k: float | None = None
    average_retrieval_score: float | None = None
    average_end_to_end_seconds: float | None = None
    debugging_cases_attempted: int = 0
    debugging_success_rate: float | None = None
    requirement_understanding_accuracy: float | None = None
    requirement_accuracy_status: Literal["not_measured", "measured"] = "not_measured"
    requirement_accuracy_note: str = (
        "Offline benchmark fixtures are pre-structured; this run does not evaluate Gemini requirement extraction."
    )


class EvaluationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_version: int = 1
    run_id: str
    benchmark_mode: Literal["offline_deterministic"] = "offline_deterministic"
    started_at: datetime
    completed_at: datetime
    total_duration_seconds: float
    cases: list[BenchmarkCaseResult]
    metrics: AggregateMetrics
    limitations: list[str] = Field(default_factory=list)
    json_path: str | None = None
    csv_path: str | None = None
    markdown_path: str | None = None


class HumanReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str
    run_id: str
    case_id: str
    reviewer: str = ""
    requirement_match: int = Field(ge=1, le=5)
    functional_completeness: int = Field(ge=1, le=5)
    usability: int = Field(ge=1, le=5)
    code_readability: int = Field(ge=1, le=5)
    documentation_quality: int = Field(ge=1, le=5)
    comments: str = Field(default="", max_length=3000)
    created_at: datetime = Field(default_factory=datetime.now)

    @property
    def average_score(self) -> float:
        scores = [
            self.requirement_match,
            self.functional_completeness,
            self.usability,
            self.code_readability,
            self.documentation_quality,
        ]
        return round(sum(scores) / len(scores), 2)
