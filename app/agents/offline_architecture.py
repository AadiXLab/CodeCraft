"""Deterministic architecture planner used when Gemini quota is unavailable.

This is deliberately NOT an LLM agent. It derives a baseline architecture from a
validated ApplicationSpec using explicit, inspectable rules. Users should review
relationship heuristics before using the generated application with real data.
"""

from __future__ import annotations

import re
from collections import defaultdict

from app.schemas.architecture_plan import (
    APIEndpoint,
    ArchitecturePlan,
    BackendArchitecture,
    DatabaseColumn,
    DatabaseDesign,
    DatabaseIndex,
    DatabaseTable,
    FrontendArchitecture,
    FrontendPagePlan,
    ProjectFilePlan,
)
from app.schemas.requirement_analysis import ApplicationSpec, DataEntity, EntityField


SQLITE_TYPE_MAP = {
    "string": "TEXT",
    "text": "TEXT",
    "integer": "INTEGER",
    "number": "REAL",
    "boolean": "INTEGER",
    "date": "TEXT",
    "datetime": "TEXT",
}


def _snake(value: str) -> str:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value.strip())
    value = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_").lower()
    if not value:
        return "item"
    if value[0].isdigit():
        value = f"item_{value}"
    return value


def _pluralize(word: str) -> str:
    if word.endswith("quiz"):
        return word + "zes"
    if word.endswith("y") and len(word) > 1 and word[-2] not in "aeiou":
        return word[:-1] + "ies"
    if word.endswith(("s", "x", "z", "ch", "sh")):
        return word + "es"
    return word + "s"


def _table_name(entity_name: str) -> str:
    return _pluralize(_snake(entity_name))


def _unique_name(candidate: str, used: set[str]) -> str:
    result = candidate
    suffix = 2
    while result in used:
        result = f"{candidate}_{suffix}"
        suffix += 1
    used.add(result)
    return result


class OfflineArchitecturePlanner:
    """Create a rule-based ArchitecturePlan without making an external API call."""

    def run(self, application_spec: ApplicationSpec) -> ArchitecturePlan:
        if not isinstance(application_spec, ApplicationSpec):
            raise TypeError("OfflineArchitecturePlanner.run expects a validated ApplicationSpec.")

        if not application_spec.data_entities:
            raise ValueError(
                "The offline architecture planner needs at least one data entity. "
                "Add entities to the Phase 2 specification or use Gemini mode when quota is available."
            )

        entities = application_spec.data_entities
        table_names: dict[str, str] = {}
        used_table_names: set[str] = set()
        for entity in entities:
            table_names[entity.name.casefold()] = _unique_name(_table_name(entity.name), used_table_names)

        tables: list[DatabaseTable] = []
        primary_columns: dict[str, DatabaseColumn] = {}
        fields_by_entity: dict[str, dict[str, EntityField]] = {}
        entity_columns: dict[str, list[DatabaseColumn]] = {}

        # First pass: create all entity tables and their declared fields.
        for entity in entities:
            entity_key = entity.name.casefold()
            table_name = table_names[entity_key]
            source_fields = {field.name: field for field in entity.fields}
            fields_by_entity[entity_key] = source_fields
            columns: list[DatabaseColumn] = []

            if entity.primary_key in source_fields:
                pk_field = source_fields[entity.primary_key]
                columns.append(self._field_column(pk_field, primary_key=True))
                primary_columns[entity_key] = columns[-1]
            else:
                # The Phase 2 schema defaults the PK to "id" when no explicit key was supplied.
                columns.append(
                    DatabaseColumn(
                        name="id",
                        logical_type="integer",
                        sqlite_type="INTEGER",
                        primary_key=True,
                        autoincrement=True,
                        nullable=False,
                        description=f"Generated primary key for {entity.name} records.",
                    )
                )
                primary_columns[entity_key] = columns[-1]

            for field in entity.fields:
                if field.name == entity.primary_key:
                    continue
                columns.append(self._field_column(field))

            entity_columns[entity_key] = columns

        # Second pass: infer foreign keys only from explicit *_id field names that
        # match a known entity name and have a compatible SQLite type.
        target_lookup: dict[str, str] = {}
        for entity in entities:
            key = entity.name.casefold()
            snake_name = _snake(entity.name)
            target_lookup[snake_name] = key
            # A common class/entity name has a singular and plural form.
            target_lookup[_pluralize(snake_name)] = key

        notes: list[str] = [
            "This plan was generated locally by deterministic rules, not by Gemini.",
            "CRUD API endpoints are a baseline derived from the entities; confirm business rules before implementation.",
            "Foreign keys are inferred from integer fields named <entity>_id when their target can be identified.",
        ]

        for entity in entities:
            entity_key = entity.name.casefold()
            columns = entity_columns[entity_key]
            for field in entity.fields:
                if field.name == entity.primary_key or not field.name.endswith("_id"):
                    continue
                possible_target = field.name[:-3]
                target_key = target_lookup.get(possible_target)
                if target_key is None:
                    continue
                target_pk = primary_columns[target_key]
                candidate = next((column for column in columns if column.name == field.name), None)
                if candidate is None:
                    continue
                if candidate.sqlite_type != target_pk.sqlite_type:
                    notes.append(
                        f"Relationship review required: {entity.name}.{field.name} does not have the same SQLite type as "
                        f"{table_names[target_key]}.{target_pk.name}; no foreign key was added."
                    )
                    continue
                replacement = candidate.model_copy(
                    update={
                        "foreign_key_table": table_names[target_key],
                        "foreign_key_column": target_pk.name,
                    }
                )
                columns[columns.index(candidate)] = replacement

        # Add a join table for declared many-to-many relationships.
        association_tables: list[DatabaseTable] = []
        for relationship in application_spec.relationships:
            if relationship.relationship_type != "many-to-many":
                continue
            from_key = relationship.from_entity.casefold()
            to_key = relationship.to_entity.casefold()
            if from_key not in table_names or to_key not in table_names:
                continue
            from_table = table_names[from_key]
            to_table = table_names[to_key]
            association_name = _unique_name(
                f"{_snake(relationship.from_entity)}_{_snake(relationship.to_entity)}",
                used_table_names,
            )
            from_pk = primary_columns[from_key]
            to_pk = primary_columns[to_key]
            association_tables.append(
                DatabaseTable(
                    table_name=association_name,
                    source_entity="",
                    description=(
                        f"Associative table for {relationship.from_entity} and {relationship.to_entity}."
                    ),
                    columns=[
                        DatabaseColumn(
                            name=f"{_snake(relationship.from_entity)}_id",
                            logical_type=from_pk.logical_type,
                            sqlite_type=from_pk.sqlite_type,
                            primary_key=True,
                            foreign_key_table=from_table,
                            foreign_key_column=from_pk.name,
                        ),
                        DatabaseColumn(
                            name=f"{_snake(relationship.to_entity)}_id",
                            logical_type=to_pk.logical_type,
                            sqlite_type=to_pk.sqlite_type,
                            primary_key=True,
                            foreign_key_table=to_table,
                            foreign_key_column=to_pk.name,
                        ),
                    ],
                )
            )

        for entity in entities:
            entity_key = entity.name.casefold()
            table_name = table_names[entity_key]
            columns = entity_columns[entity_key]
            indexes: list[DatabaseIndex] = []
            for column in columns:
                if column.foreign_key_table:
                    indexes.append(
                        DatabaseIndex(
                            name=f"idx_{table_name}_{column.name}",
                            columns=[column.name],
                        )
                    )
            tables.append(
                DatabaseTable(
                    table_name=table_name,
                    source_entity=entity.name,
                    description=entity.description or f"Records for {entity.name}.",
                    columns=columns,
                    indexes=indexes,
                )
            )
        tables.extend(association_tables)

        for relationship in application_spec.relationships:
            if relationship.relationship_type != "many-to-many":
                notes.append(
                    f"Review relationship {relationship.from_entity} → {relationship.to_entity} "
                    f"({relationship.relationship_type}); a foreign key is added only when a matching compatible *_id field exists."
                )

        database = DatabaseDesign(tables=tables, design_notes=notes)
        backend = self._build_backend(tables)
        frontend = self._build_frontend(application_spec, table_names, backend)
        project_files = self._project_files(tables)

        plan = ArchitecturePlan(
            application_name=application_spec.application_name,
            application_slug=application_spec.application_slug,
            architecture_summary=(
                f"Rule-based baseline architecture for {application_spec.application_name}: "
                "HTML/CSS/JavaScript frontend, FastAPI backend and SQLite database. "
                "This plan was derived locally from the saved Phase 2 specification."
            ),
            frontend=frontend,
            backend=backend,
            database=database,
            project_files=project_files,
            security_considerations=[
                "Validate request data with Pydantic models before writing to the database.",
                "Use parameterized SQL queries; never concatenate user input into SQL statements.",
                "Keep API keys and credentials outside source code in environment variables.",
                "If authentication is required, hash passwords with a suitable password-hashing algorithm.",
            ],
            implementation_notes=[
                "Offline rule-based architecture; no Gemini request was made.",
                "Review entity naming, inferred relationships and endpoint semantics before code generation.",
                "This is a deterministic baseline, not an LLM-generated design.",
            ],
            generation_mode="offline_rules",
        )
        return plan

    @staticmethod
    def _field_column(field: EntityField, *, primary_key: bool = False) -> DatabaseColumn:
        sqlite_type = SQLITE_TYPE_MAP[field.data_type]
        return DatabaseColumn(
            name=field.name,
            logical_type=field.data_type,
            sqlite_type=sqlite_type,
            nullable=not field.required and not primary_key,
            unique=field.unique,
            primary_key=primary_key,
            autoincrement=False,
            description=field.description,
        )

    @staticmethod
    def _build_backend(tables: list[DatabaseTable]) -> BackendArchitecture:
        endpoints: list[APIEndpoint] = []
        for table in tables:
            resource = table.table_name.replace("_", "-")
            collection_path = f"/api/{resource}"
            item_path = f"{collection_path}/{{record_id}}"
            request_fields = [column.name for column in table.columns if not column.primary_key]
            endpoints.extend(
                [
                    APIEndpoint(
                        method="GET",
                        path=collection_path,
                        summary=f"List and search {table.table_name.replace('_', ' ')}.",
                        related_table=table.table_name,
                        query_parameters=["search"],
                        response_description="A list of matching records.",
                    ),
                    APIEndpoint(
                        method="POST",
                        path=collection_path,
                        summary=f"Create a {table.table_name.replace('_', ' ')} record.",
                        related_table=table.table_name,
                        request_fields=request_fields,
                        response_description="The created record.",
                    ),
                    APIEndpoint(
                        method="GET",
                        path=item_path,
                        summary=f"Get one {table.table_name.replace('_', ' ')} record.",
                        related_table=table.table_name,
                        response_description="The requested record.",
                    ),
                    APIEndpoint(
                        method="PUT",
                        path=item_path,
                        summary=f"Update one {table.table_name.replace('_', ' ')} record.",
                        related_table=table.table_name,
                        request_fields=request_fields,
                        response_description="The updated record.",
                    ),
                    APIEndpoint(
                        method="DELETE",
                        path=item_path,
                        summary=f"Delete one {table.table_name.replace('_', ' ')} record.",
                        related_table=table.table_name,
                        response_description="A deletion confirmation.",
                    ),
                ]
            )
        return BackendArchitecture(
            modules=["main application", "database connection", "Pydantic request schemas", "CRUD route modules"],
            endpoints=endpoints,
        )

    @staticmethod
    def _build_frontend(
        spec: ApplicationSpec,
        table_names: dict[str, str],
        backend: BackendArchitecture,
    ) -> FrontendArchitecture:
        raw_pages = spec.pages or []
        if not raw_pages:
            from app.schemas.requirement_analysis import PageDefinition

            raw_pages = [PageDefinition(name=name) for name in spec.suggested_pages]
        if not raw_pages:
            from app.schemas.requirement_analysis import PageDefinition

            raw_pages = [PageDefinition(name="Dashboard", purpose="View application summary and records.")]

        collection_by_table = {
            endpoint.related_table: endpoint.path
            for endpoint in backend.endpoints
            if endpoint.method == "GET" and "{" not in endpoint.path
        }
        pages: list[FrontendPagePlan] = []
        used_routes: set[str] = set()
        entity_label_to_table = {
            entity_name.casefold(): table_name for entity_name, table_name in table_names.items()
        }
        table_by_simple = {table.replace("_", " ").casefold(): table for table in table_names.values()}

        for index, page in enumerate(raw_pages):
            page_name = page.name.strip() or f"Page {index + 1}"
            page_slug = _snake(page_name)
            route = "/" if index == 0 or "dashboard" in page_slug or page_slug == "home" else f"/{page_slug.replace('_', '-') }"
            if route in used_routes:
                base_route = route.rstrip("/")
                route = f"{base_route}-{index + 1}" if base_route else f"/page-{index + 1}"
            used_routes.add(route)

            matched_tables: list[str] = []
            for related_entity in page.related_entities:
                resolved = entity_label_to_table.get(related_entity.casefold())
                if resolved and resolved not in matched_tables:
                    matched_tables.append(resolved)
            if not matched_tables:
                page_words = set(re.findall(r"[a-z0-9]+", page_name.casefold()))
                for normalized_table, table_name in table_by_simple.items():
                    if page_words.intersection(normalized_table.split()):
                        matched_tables.append(table_name)
            if not matched_tables and (index == 0 or "dashboard" in page_name.casefold()):
                matched_tables = list(collection_by_table)

            dependencies = [collection_by_table[table] for table in matched_tables if table in collection_by_table]
            components = list(page.components)
            if not components:
                components = ["summary cards", "search and filter controls", "data table", "create/edit form"]
            pages.append(
                FrontendPagePlan(
                    name=page_name,
                    route=route,
                    purpose=page.purpose or f"Manage and view {page_name.lower()} information.",
                    components=components,
                    api_dependencies=dependencies,
                )
            )

        entry_page = next(
            (page.name for page in pages if "dashboard" in page.name.casefold() or page.route == "/"),
            pages[0].name,
        )
        return FrontendArchitecture(
            entry_page=entry_page,
            pages=pages,
            shared_components=["navigation bar", "page header", "status badge", "confirmation dialog"],
        )

    @staticmethod
    def _project_files(tables: list[DatabaseTable]) -> list[ProjectFilePlan]:
        files = [
            ProjectFilePlan(path="requirements.txt", purpose="Python runtime dependencies.", language="Text"),
            ProjectFilePlan(path="README.md", purpose="Setup and run instructions.", language="Markdown"),
            ProjectFilePlan(path="database_schema.sql", purpose="SQLite table and index definitions.", language="SQL"),
            ProjectFilePlan(path="backend/main.py", purpose="FastAPI application entry point.", language="Python"),
            ProjectFilePlan(path="backend/database.py", purpose="SQLite connection and initialization.", language="Python"),
            ProjectFilePlan(path="backend/schemas.py", purpose="Pydantic request and response models.", language="Python"),
            ProjectFilePlan(path="frontend/index.html", purpose="Main application interface.", language="HTML"),
            ProjectFilePlan(path="frontend/style.css", purpose="Application styling.", language="CSS"),
            ProjectFilePlan(path="frontend/app.js", purpose="Frontend interactions and API calls.", language="JavaScript"),
            ProjectFilePlan(path="tests/test_api.py", purpose="Automated API tests.", language="Python"),
        ]
        for table in tables:
            files.append(
                ProjectFilePlan(
                    path=f"backend/routes/{table.table_name}.py",
                    purpose=f"CRUD API routes for {table.table_name}.",
                    language="Python",
                )
            )
        return files
