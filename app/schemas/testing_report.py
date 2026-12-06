"""Structured output contracts for the CodeCraft Testing Agent."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


TestStatus = Literal["passed", "failed", "skipped", "blocked", "error"]
TestCategory = Literal["preflight", "api", "database", "security", "code_quality", "configuration"]


class TestCaseResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_id: str = Field(min_length=1, max_length=300)
    name: str = Field(min_length=1, max_length=300)
    category: TestCategory
    status: TestStatus
    details: str = ""


class TableCoverage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table_name: str
    expected_operations: list[str] = Field(default_factory=list)
    executed_test_ids: list[str] = Field(default_factory=list)
    coverage_status: Literal["covered", "partial", "not_run"]


class TestingReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_version: int = 1
    project_name: str
    project_path: str
    overall_status: Literal["passed", "failed", "blocked"]
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    blocked: int = 0
    cases: list[TestCaseResult] = Field(default_factory=list)
    table_coverage: list[TableCoverage] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""
    created_at: datetime = Field(default_factory=datetime.now)
    report_path: str | None = None
