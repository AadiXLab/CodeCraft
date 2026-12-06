"""Validated architecture and database design produced by CodeCraft Phase 3."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictArchitectureModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _clean_identifier(value: str) -> str:
    value = value.strip().lower().replace(" ", "_").replace("-", "_")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", value):
        raise ValueError("Use snake_case identifiers beginning with a letter.")
    return value


class DatabaseColumn(StrictArchitectureModel):
    name: str = Field(description="SQLite column name in snake_case")
    logical_type: Literal["string", "text", "integer", "number", "boolean", "date", "datetime"]
    sqlite_type: Literal["TEXT", "INTEGER", "REAL", "BLOB"]
    nullable: bool = False
    unique: bool = False
    primary_key: bool = False
    autoincrement: bool = False
    foreign_key_table: str | None = Field(default=None, description="Referenced table name, if this is a foreign key")
    foreign_key_column: str | None = Field(default=None, description="Referenced column name, if this is a foreign key")
    description: str = ""

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _clean_identifier(value)

    @model_validator(mode="after")
    def validate_column_constraints(self):
        if bool(self.foreign_key_table) != bool(self.foreign_key_column):
            raise ValueError("A foreign key must specify both its table and column.")
        if self.autoincrement and not (self.primary_key and self.sqlite_type == "INTEGER"):
            raise ValueError("AUTOINCREMENT is only valid for an INTEGER primary key.")
        expected_sqlite_type = {
            "string": "TEXT",
            "text": "TEXT",
            "integer": "INTEGER",
            "number": "REAL",
            "boolean": "INTEGER",
            "date": "TEXT",
            "datetime": "TEXT",
        }[self.logical_type]
        if self.sqlite_type != expected_sqlite_type:
            raise ValueError(
                f"Logical type '{self.logical_type}' must map to SQLite {expected_sqlite_type}."
            )
        return self


class DatabaseIndex(StrictArchitectureModel):
    name: str
    columns: list[str] = Field(min_length=1)
    unique: bool = False

    @field_validator("name")
    @classmethod
    def validate_index_name(cls, value: str) -> str:
        return _clean_identifier(value)

    @field_validator("columns")
    @classmethod
    def validate_columns(cls, values: list[str]) -> list[str]:
        return [_clean_identifier(value) for value in values]


class DatabaseTable(StrictArchitectureModel):
    table_name: str
    source_entity: str = Field(default="", description="Exact entity name from ApplicationSpec; blank only for an associative table")
    description: str = ""
    columns: list[DatabaseColumn] = Field(min_length=1)
    indexes: list[DatabaseIndex] = Field(default_factory=list)

    @field_validator("table_name")
    @classmethod
    def validate_table_name(cls, value: str) -> str:
        return _clean_identifier(value)

    @model_validator(mode="after")
    def validate_table(self):
        names = [column.name for column in self.columns]
        if len(names) != len(set(names)):
            raise ValueError(f"Table '{self.table_name}' contains duplicate columns.")
        primary_keys = [column for column in self.columns if column.primary_key]
        if not primary_keys:
            raise ValueError(f"Table '{self.table_name}' must define at least one primary key column.")
        if len(primary_keys) > 1 and any(column.autoincrement for column in primary_keys):
            raise ValueError("AUTOINCREMENT cannot be used with a composite primary key.")
        for index in self.indexes:
            unknown = set(index.columns) - set(names)
            if unknown:
                raise ValueError(f"Index '{index.name}' references unknown columns: {sorted(unknown)}")
        return self


class DatabaseDesign(StrictArchitectureModel):
    tables: list[DatabaseTable] = Field(default_factory=list)
    design_notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_database_references(self):
        table_names = [table.table_name for table in self.tables]
        if len(table_names) != len(set(table_names)):
            raise ValueError("Database table names must be unique.")
        table_map = {table.table_name: table for table in self.tables}
        index_names = [index.name for table in self.tables for index in table.indexes]
        if len(index_names) != len(set(index_names)):
            raise ValueError("Database index names must be unique across the database.")
        for table in self.tables:
            for column in table.columns:
                if column.foreign_key_table:
                    target = table_map.get(column.foreign_key_table)
                    if target is None:
                        raise ValueError(
                            f"Foreign key '{table.table_name}.{column.name}' references unknown table '{column.foreign_key_table}'."
                        )
                    target_columns = {item.name for item in target.columns}
                    target_column = next(
                        (item for item in target.columns if item.name == column.foreign_key_column),
                        None,
                    )
                    if target_column is None:
                        raise ValueError(
                            f"Foreign key '{table.table_name}.{column.name}' references unknown column "
                            f"'{column.foreign_key_table}.{column.foreign_key_column}'."
                        )
                    if not (target_column.primary_key or target_column.unique):
                        raise ValueError(
                            f"Foreign key target '{column.foreign_key_table}.{column.foreign_key_column}' "
                            "must be a primary-key or unique column."
                        )
                    if column.sqlite_type != target_column.sqlite_type:
                        raise ValueError("Foreign key and referenced column SQLite types must match.")
        return self


class FrontendPagePlan(StrictArchitectureModel):
    name: str
    route: str = Field(description="Browser path, for example /books")
    purpose: str
    components: list[str] = Field(default_factory=list)
    api_dependencies: list[str] = Field(default_factory=list, description="API endpoint paths used by this page")

    @field_validator("route")
    @classmethod
    def validate_route(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("/") or ".." in PurePosixPath(value).parts:
            raise ValueError("Frontend routes must start with '/' and cannot traverse directories.")
        return value


class FrontendArchitecture(StrictArchitectureModel):
    framework: Literal["HTML/CSS/JavaScript"] = "HTML/CSS/JavaScript"
    entry_page: str = "Dashboard"
    pages: list[FrontendPagePlan] = Field(default_factory=list)
    shared_components: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_pages(self):
        routes = [page.route for page in self.pages]
        if len(routes) != len(set(routes)):
            raise ValueError("Frontend page routes must be unique.")
        if self.pages and self.entry_page not in {page.name for page in self.pages}:
            raise ValueError("The frontend entry_page must match one of the defined pages.")
        return self


class APIEndpoint(StrictArchitectureModel):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    path: str = Field(description="FastAPI path, for example /api/books/{book_id}")
    summary: str
    related_table: str = Field(description="Database table primarily used by this endpoint")
    request_fields: list[str] = Field(default_factory=list)
    query_parameters: list[str] = Field(default_factory=list)
    response_description: str = ""

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("/") or ".." in value:
            raise ValueError("API paths must start with '/' and cannot contain '..'.")
        return value


class BackendArchitecture(StrictArchitectureModel):
    framework: Literal["FastAPI"] = "FastAPI"
    modules: list[str] = Field(default_factory=list, description="Backend responsibilities/modules")
    endpoints: list[APIEndpoint] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_endpoint_uniqueness(self):
        keys = [(endpoint.method, endpoint.path) for endpoint in self.endpoints]
        if len(keys) != len(set(keys)):
            raise ValueError("Backend API method/path combinations must be unique.")
        return self


class ProjectFilePlan(StrictArchitectureModel):
    path: str = Field(description="Relative POSIX path in the generated app")
    purpose: str
    language: str = ""

    @field_validator("path")
    @classmethod
    def validate_relative_path(cls, value: str) -> str:
        value = value.strip().replace("\\", "/")
        path = PurePosixPath(value)
        if not value or path.is_absolute() or ".." in path.parts:
            raise ValueError("Project file paths must be non-empty relative paths without '..'.")
        return value


class ArchitecturePlan(StrictArchitectureModel):
    application_name: str
    generation_mode: Literal["gemini", "offline_rules"] = Field(
        default="gemini",
        description="Whether the plan was generated by Gemini or deterministic local rules.",
    )
    application_slug: str
    architecture_summary: str
    frontend: FrontendArchitecture
    backend: BackendArchitecture
    database: DatabaseDesign
    project_files: list[ProjectFilePlan] = Field(default_factory=list)
    security_considerations: list[str] = Field(default_factory=list)
    implementation_notes: list[str] = Field(default_factory=list)

    @field_validator("application_slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        normalized = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
        if not normalized:
            raise ValueError("Application slug cannot be empty.")
        return normalized

    @model_validator(mode="after")
    def validate_cross_component_references(self):
        table_names = {table.table_name for table in self.database.tables}
        for endpoint in self.backend.endpoints:
            if endpoint.related_table not in table_names:
                raise ValueError(
                    f"Endpoint '{endpoint.method} {endpoint.path}' references unknown table '{endpoint.related_table}'."
                )
            table = next(table for table in self.database.tables if table.table_name == endpoint.related_table)
            column_names = {column.name for column in table.columns}
            unknown_fields = set(endpoint.request_fields) - column_names
            if unknown_fields:
                raise ValueError(
                    f"Endpoint '{endpoint.method} {endpoint.path}' references unknown request fields: {sorted(unknown_fields)}"
                )

        endpoint_paths = {endpoint.path for endpoint in self.backend.endpoints}
        for page in self.frontend.pages:
            unknown_paths = set(page.api_dependencies) - endpoint_paths
            if unknown_paths:
                raise ValueError(
                    f"Page '{page.name}' references unknown API paths: {sorted(unknown_paths)}"
                )

        file_paths = [item.path for item in self.project_files]
        if len(file_paths) != len(set(file_paths)):
            raise ValueError("Project file paths must be unique.")
        return self
