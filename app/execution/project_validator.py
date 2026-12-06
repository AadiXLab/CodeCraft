"""Validate a CodeCraft-generated project before tests or local execution.

This validator is intentionally limited to projects directly generated under
workspaces/generated. It verifies the Phase 5 manifest, expected file layout,
Python syntax, runtime metadata and SQLite DDL without importing generated code.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any


REQUIRED_FILES = {
    "backend/__init__.py",
    "backend/main.py",
    "backend/database.py",
    "frontend/index.html",
    "frontend/style.css",
    "frontend/app.js",
    "tests/test_api.py",
    "application_config.json",
    "database_schema.sql",
    "requirements.txt",
    "README.md",
    ".gitignore",
}
ALLOWED_REQUIREMENTS = {"fastapi", "uvicorn", "pydantic", "pytest", "httpx"}
IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")
ALLOWED_SQLITE_TYPES = {"TEXT", "INTEGER", "REAL", "BLOB", "NUMERIC"}


@dataclass
class ValidationCheck:
    name: str
    passed: bool
    detail: str


@dataclass
class ProjectValidationReport:
    project_path: str
    application_name: str
    checks: list[ValidationCheck]

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(check.passed for check in self.checks)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_path": self.project_path,
            "application_name": self.application_name,
            "passed": self.passed,
            "checks": [asdict(check) for check in self.checks],
        }


class ProjectValidationError(RuntimeError):
    """Raised when the selected path cannot be safely inspected."""


class ProjectValidator:
    """Run non-executing validation on a CodeCraft-generated project."""

    def __init__(self, generated_root: Path):
        self.generated_root = Path(generated_root).resolve()

    def validate(self, project_dir: Path) -> ProjectValidationReport:
        project = Path(project_dir).resolve(strict=True)
        if not project.is_dir():
            raise ProjectValidationError("Selected generated project is not a directory.")
        if project.parent != self.generated_root:
            raise ProjectValidationError(
                "For controlled execution, select a project directly inside CodeCraft/workspaces/generated."
            )

        checks: list[ValidationCheck] = []
        app_name = project.name

        # Reject symbolic links so a generated project cannot redirect reads or
        # writes outside its own workspace.
        symlinks = [str(path.relative_to(project)) for path in project.rglob("*") if path.is_symlink()]
        checks.append(ValidationCheck(
            "workspace_symlinks",
            not symlinks,
            "No symbolic links found." if not symlinks else f"Symbolic links are not allowed: {symlinks[:5]}",
        ))
        if symlinks:
            return ProjectValidationReport(str(project), app_name, checks)

        manifest_path = project / ".codecraft-manifest.json"
        if not manifest_path.is_file():
            checks.append(ValidationCheck(
                "generation_manifest",
                False,
                "Manifest not found. Regenerate this application using the Phase 5 CodeCraft generator.",
            ))
            return ProjectValidationReport(str(project), app_name, checks)

        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            checks.append(ValidationCheck("generation_manifest", False, f"Manifest cannot be read: {exc}"))
            return ProjectValidationReport(str(project), app_name, checks)

        manifest_ok = (
            isinstance(manifest, dict)
            and manifest.get("manifest_version") == 1
            and isinstance(manifest.get("files"), dict)
        )
        checks.append(ValidationCheck(
            "generation_manifest",
            manifest_ok,
            "Phase 5 generation manifest is present." if manifest_ok else "Manifest format/version is invalid.",
        ))
        if not manifest_ok:
            return ProjectValidationReport(str(project), app_name, checks)

        manifest_files: dict[str, str] = manifest["files"]
        safe_paths = True
        for relative in manifest_files:
            parsed = PurePosixPath(relative)
            if not relative or parsed.is_absolute() or ".." in parsed.parts or "\\" in relative:
                safe_paths = False
                break
            candidate = (project / Path(*parsed.parts)).resolve()
            if project not in candidate.parents:
                safe_paths = False
                break
        checks.append(ValidationCheck(
            "manifest_paths",
            safe_paths,
            "All manifest paths are relative and remain inside the generated project." if safe_paths
            else "Manifest contains an unsafe relative path.",
        ))
        if not safe_paths:
            return ProjectValidationReport(str(project), app_name, checks)

        missing = sorted(REQUIRED_FILES - set(manifest_files))
        checks.append(ValidationCheck(
            "required_files",
            not missing,
            "All required application files are listed." if not missing
            else f"Required files missing from manifest: {missing}",
        ))

        mismatches: list[str] = []
        unreadable: list[str] = []
        for relative, expected_hash in manifest_files.items():
            path = project / Path(*PurePosixPath(relative).parts)
            if not path.is_file():
                unreadable.append(relative)
                continue
            try:
                actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                unreadable.append(relative)
                continue
            if not isinstance(expected_hash, str) or actual_hash != expected_hash:
                mismatches.append(relative)
        hashes_ok = not mismatches and not unreadable
        details = "All manifest file hashes match." if hashes_ok else (
            f"Hash mismatches: {mismatches[:5]}; missing/unreadable: {unreadable[:5]}"
        )
        checks.append(ValidationCheck("file_integrity", hashes_ok, details))

        # Refuse untracked Python source in runtime/test folders. Runtime-created
        # bytecode caches and SQLite data files are intentionally ignored.
        tracked = set(manifest_files)
        untracked_python = []
        for folder in (project / "backend", project / "tests"):
            if folder.exists():
                for path in folder.rglob("*.py"):
                    relative = path.relative_to(project).as_posix()
                    if "__pycache__" not in path.parts and relative not in tracked:
                        untracked_python.append(relative)
        checks.append(ValidationCheck(
            "python_source_inventory",
            not untracked_python,
            "No untracked Python source files found." if not untracked_python
            else f"Untracked Python files are not allowed: {untracked_python[:5]}",
        ))

        syntax_errors: list[str] = []
        for relative in sorted(tracked):
            if relative.endswith(".py"):
                source_path = project / Path(*PurePosixPath(relative).parts)
                if source_path.is_file():
                    try:
                        ast.parse(source_path.read_text(encoding="utf-8"), filename=relative)
                    except (SyntaxError, UnicodeDecodeError) as exc:
                        syntax_errors.append(f"{relative}: {exc}")
        checks.append(ValidationCheck(
            "python_syntax",
            not syntax_errors,
            "All generated Python files parse successfully." if not syntax_errors
            else "; ".join(syntax_errors[:4]),
        ))

        config_ok, config_name, config_detail = self._validate_runtime_config(project)
        checks.append(ValidationCheck("runtime_config", config_ok, config_detail))
        if config_name:
            app_name = config_name

        sql_ok, sql_detail = self._validate_sql(project)
        checks.append(ValidationCheck("sqlite_schema", sql_ok, sql_detail))

        requirements_ok, requirements_detail = self._validate_requirements(project)
        checks.append(ValidationCheck("requirements_allowlist", requirements_ok, requirements_detail))

        return ProjectValidationReport(str(project), app_name, checks)

    @staticmethod
    def _validate_runtime_config(project: Path) -> tuple[bool, str, str]:
        try:
            config = json.loads((project / "application_config.json").read_text(encoding="utf-8"))
            app_name = config["application_name"]
            tables = config["tables"]
            if not isinstance(app_name, str) or not app_name.strip() or not isinstance(tables, list) or not tables:
                raise ValueError("application_name and a non-empty tables list are required")
            table_names: set[str] = set()
            for table in tables:
                name = table["table_name"]
                if not isinstance(name, str) or not IDENTIFIER.fullmatch(name) or name in table_names:
                    raise ValueError(f"invalid or duplicate table name: {name!r}")
                table_names.add(name)
                columns = table["columns"]
                if not isinstance(columns, list) or not columns:
                    raise ValueError(f"table {name} has no columns")
                column_names: set[str] = set()
                for column in columns:
                    column_name = column["name"]
                    if not isinstance(column_name, str) or not IDENTIFIER.fullmatch(column_name) or column_name in column_names:
                        raise ValueError(f"invalid or duplicate column in {name}: {column_name!r}")
                    if column.get("sqlite_type") not in ALLOWED_SQLITE_TYPES:
                        raise ValueError(f"unsupported SQLite type in {name}.{column_name}")
                    column_names.add(column_name)
            return True, app_name, f"Runtime config contains {len(tables)} valid table definition(s)."
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            return False, "", f"Runtime config validation failed: {exc}"

    @staticmethod
    def _validate_sql(project: Path) -> tuple[bool, str]:
        connection = sqlite3.connect(":memory:")
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            ddl = (project / "database_schema.sql").read_text(encoding="utf-8")
            connection.executescript(ddl)
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
            if integrity != "ok":
                return False, f"SQLite integrity_check returned: {integrity}"
            if foreign_key_errors:
                return False, f"SQLite foreign-key errors detected: {foreign_key_errors[:3]}"
            return True, "SQLite DDL executed in memory; integrity and foreign-key checks passed."
        except (OSError, sqlite3.Error) as exc:
            return False, f"SQLite schema validation failed: {exc}"
        finally:
            connection.close()

    @staticmethod
    def _validate_requirements(project: Path) -> tuple[bool, str]:
        try:
            lines = (project / "requirements.txt").read_text(encoding="utf-8").splitlines()
            packages = []
            for line in lines:
                value = line.strip()
                if not value or value.startswith("#"):
                    continue
                match = re.match(r"^([A-Za-z0-9_.-]+)", value)
                if not match:
                    return False, f"Unsupported requirement syntax: {value!r}"
                package = match.group(1).lower().replace("_", "-").replace(".", "-")
                packages.append(package)
            unknown = sorted(set(packages) - ALLOWED_REQUIREMENTS)
            if unknown:
                return False, f"Requirements include packages outside the allowlist: {unknown}"
            return True, f"Dependencies are limited to reviewed packages: {', '.join(packages)}."
        except OSError as exc:
            return False, f"Could not read requirements.txt: {exc}"
