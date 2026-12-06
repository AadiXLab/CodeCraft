"""CodeCraft Architecture and Database Design Agent (Phase 3)."""

from collections.abc import Callable

from pydantic import BaseModel

from app.llm.gemini_provider import generate_structured_output
from app.schemas.architecture_plan import ArchitecturePlan
from app.schemas.requirement_analysis import ApplicationSpec


SYSTEM_INSTRUCTION = """
You are CodeCraft's Architecture and Database Design Agent.

You receive a validated ApplicationSpec for a small CRUD-oriented web application.
Produce a practical implementation plan for this fixed stack:
- Frontend: HTML, CSS and vanilla JavaScript
- Backend: Python FastAPI
- Database: SQLite

Rules:
1. Keep the design small, understandable and feasible for one undergraduate developer.
2. Use the provided ApplicationSpec as the source of truth. Do not add unrelated features.
3. Create one database table for every supplied data entity. Set source_entity to the
   exact entity name. You may add an associative table only when a many-to-many
   relationship genuinely requires it; use source_entity="" for that table.
4. Preserve every supplied entity field in its table. You may add an integer id primary
   key when the entity does not define a suitable primary key.
5. Map string, text, date and datetime to SQLite TEXT; integer and boolean to INTEGER;
   number to REAL. Use INTEGER PRIMARY KEY AUTOINCREMENT for generated integer IDs.
6. Express relationships using explicit foreign_key_table and foreign_key_column
   values. Referenced tables and columns must exist. Avoid inventing relationships.
7. Design only the necessary API endpoints. Use conventional CRUD methods and paths.
   related_table must exactly match a database table name. request_fields must be
   columns belonging to that table.
8. Frontend page API dependencies must exactly match paths in backend.endpoints.
9. Provide a concise but useful project_files list using safe relative paths. Include
   requirements.txt, backend entry/database modules, frontend files and tests as needed.
10. Include basic security considerations such as input validation, parameterized SQL,
    password hashing if authentication is requested, and avoiding hardcoded secrets.
11. Do not generate source code or raw SQL. This stage produces architecture metadata only.
12. Keep names in snake_case where a database/table/column/path identifier is required.
""".strip()


class ArchitectureAgent:
    """Generate and validate a complete frontend/backend/database architecture plan."""

    def __init__(
        self,
        llm_call: Callable[[str, type[BaseModel], str], BaseModel] | None = None,
    ) -> None:
        self._llm_call = llm_call or generate_structured_output

    def run(self, application_spec: ApplicationSpec) -> ArchitecturePlan:
        if not isinstance(application_spec, ApplicationSpec):
            raise TypeError("ArchitectureAgent.run expects a validated ApplicationSpec.")

        prompt = self._build_prompt(application_spec)
        plan = self._llm_call(prompt, ArchitecturePlan, SYSTEM_INSTRUCTION)

        # The source specification remains authoritative for project identity.
        plan.application_name = application_spec.application_name
        plan.application_slug = application_spec.application_slug
        plan.generation_mode = "gemini"
        self._validate_against_spec(application_spec, plan)
        return plan

    @staticmethod
    def _build_prompt(application_spec: ApplicationSpec) -> str:
        specification_json = application_spec.model_dump_json(indent=2)
        return (
            "Design the application architecture from this validated ApplicationSpec. "
            "Return only a structured ArchitecturePlan matching the supplied schema.\n\n"
            "APPLICATION SPECIFICATION:\n"
            f"{specification_json}"
        )

    @staticmethod
    def _validate_against_spec(
        application_spec: ApplicationSpec,
        plan: ArchitecturePlan,
    ) -> None:
        known_entities = {entity.name.casefold(): entity for entity in application_spec.data_entities}
        represented_list = [
            table.source_entity.casefold()
            for table in plan.database.tables
            if table.source_entity
        ]
        if len(represented_list) != len(set(represented_list)):
            raise ValueError("Each source entity must map to exactly one database table.")
        represented_entities = set(represented_list)

        missing_entities = set(known_entities) - represented_entities
        if missing_entities:
            raise ValueError(
                "Architecture database design is missing tables for these application entities: "
                + ", ".join(sorted(missing_entities))
            )

        for table in plan.database.tables:
            if not table.source_entity:
                continue
            source_entity = known_entities.get(table.source_entity.casefold())
            if source_entity is None:
                raise ValueError(
                    f"Database table '{table.table_name}' references unknown source entity '{table.source_entity}'."
                )
            planned_columns = {column.name: column for column in table.columns}
            missing_fields = {field.name for field in source_entity.fields} - set(planned_columns)
            if missing_fields:
                raise ValueError(
                    f"Database table '{table.table_name}' is missing source fields: {sorted(missing_fields)}"
                )
            primary_key_column = planned_columns.get(source_entity.primary_key)
            if primary_key_column is None or not primary_key_column.primary_key:
                raise ValueError(
                    f"Database table '{table.table_name}' must mark '{source_entity.primary_key}' as its primary key."
                )
            for source_field in source_entity.fields:
                database_column = planned_columns[source_field.name]
                if database_column.logical_type != source_field.data_type:
                    raise ValueError(
                        f"Column '{table.table_name}.{source_field.name}' does not preserve its source logical type."
                    )
                if source_field.required and database_column.nullable:
                    raise ValueError(
                        f"Required source field '{table.table_name}.{source_field.name}' cannot be nullable."
                    )
                if not source_field.required and not database_column.nullable:
                    raise ValueError(
                        f"Optional source field '{table.table_name}.{source_field.name}' should be nullable."
                    )
                if source_field.unique and not (database_column.unique or database_column.primary_key):
                    raise ValueError(
                        f"Source field '{table.table_name}.{source_field.name}' must preserve its unique constraint."
                    )

        expected_slug = application_spec.application_slug
        if plan.application_slug != expected_slug:
            raise ValueError("Architecture plan application_slug does not match the source specification.")
