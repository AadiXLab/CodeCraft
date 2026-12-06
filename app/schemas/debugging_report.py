"""Structured output contract for the CodeCraft Debugging Agent."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


DebuggingStatus = Literal["fixed", "no_action", "diagnosed", "blocked", "failed"]
Severity = Literal["info", "warning", "error"]
RepairStatus = Literal["applied", "rolled_back", "skipped"]


class DiagnosticItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=100)
    severity: Severity = "warning"
    summary: str = Field(min_length=1, max_length=300)
    explanation: str = ""
    evidence: list[str] = Field(default_factory=list)
    suggested_action: str = ""


class RepairAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repair_id: str = Field(min_length=1, max_length=100)
    file_path: str
    description: str
    status: RepairStatus
    backup_path: str | None = None
    before_sha256: str | None = None
    after_sha256: str | None = None


class DebuggingReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_version: int = 1
    project_name: str
    project_path: str
    overall_status: DebuggingStatus
    initial_testing_status: str
    final_testing_status: str | None = None
    attempts: int = 0
    max_attempts: int = 2
    diagnostics: list[DiagnosticItem] = Field(default_factory=list)
    repairs: list[RepairAction] = Field(default_factory=list)
    initial_testing_report_path: str | None = None
    final_testing_report_path: str | None = None
    backup_directory: str | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)
    report_path: str | None = None
