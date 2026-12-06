"""Structured application specification produced by CodeCraft's Requirement Agent.

`RequirementAnalysis` remains an alias for backwards compatibility with Phase 1.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    """Base model that rejects unexpected keys from the LLM response."""

    model_config = ConfigDict(extra="forbid")


class EntityField(StrictModel):
    """One field/column belonging to a database entity."""

    name: str = Field(description="Snake_case field name, without spaces")
    data_type: Literal[
        "string", "text", "integer", "number", "boolean", "date", "datetime"
    ] = Field(default="string", description="Logical field type")
    required: bool = Field(default=True, description="Whether a value is required")
    unique: bool = Field(default=False, description="Whether values must be unique")
    description: str = Field(default="", description="What this field stores")

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip().lower().replace(" ", "_")
        if not cleaned or not re.fullmatch(r"[a-z][a-z0-9_]*", cleaned):
            raise ValueError("Field names must start with a letter and contain only letters, numbers and underscores.")
        return cleaned


class DataEntity(StrictModel):
    """A database entity and its typed fields."""

    name: str = Field(description="Singular entity name, for example Expense")
    description: str = Field(default="", description="What records of this entity represent")
    fields: list[EntityField] = Field(description="Fields/columns belonging to this entity")
    primary_key: str = Field(default="id", description="Primary key column name")
    display_field: str = Field(default="", description="Field useful for displaying this entity")

    @field_validator("fields", mode="before")
    @classmethod
    def support_phase1_string_fields(cls, value):
        """Convert Phase 1 string field names to the expanded typed field model."""
        if not isinstance(value, list):
            return value
        return [({"name": item} if isinstance(item, str) else item) for item in value]

    @field_validator("name")
    @classmethod
    def clean_entity_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Entity name cannot be empty.")
        return cleaned

    @model_validator(mode="after")
    def validate_entity_fields(self):
        names = [item.name for item in self.fields]
        if len(names) != len(set(names)):
            raise ValueError(f"Entity '{self.name}' contains duplicate field names.")
        if self.primary_key not in names and self.primary_key != "id":
            raise ValueError(
                f"Primary key '{self.primary_key}' must be one of the entity's fields or the default 'id'."
            )
        return self


class EntityRelationship(StrictModel):
    """Relationship between two data entities."""

    from_entity: str = Field(description="Name of the source entity")
    to_entity: str = Field(description="Name of the target entity")
    relationship_type: Literal["one-to-one", "one-to-many", "many-to-many"] = Field(
        description="Cardinality of the relationship"
    )
    description: str = Field(default="", description="Why the entities are related")


class FunctionalRequirement(StrictModel):
    """A user-visible capability the generated application should provide."""

    requirement_id: str = Field(description="Stable identifier such as FR-01")
    description: str = Field(description="A single functional requirement")
    priority: Literal["must", "should", "could"] = Field(default="must")
    acceptance_criteria: list[str] = Field(
        default_factory=list,
        description="Observable conditions used later to test this requirement",
    )


class PageDefinition(StrictModel):
    """A proposed frontend page/screen."""

    name: str = Field(description="Page name")
    purpose: str = Field(default="", description="What a user does on this page")
    components: list[str] = Field(
        default_factory=list, description="Main UI components, forms, tables or cards"
    )
    related_entities: list[str] = Field(
        default_factory=list, description="Data entities used by this page"
    )


class AuthenticationSpec(StrictModel):
    """Authentication requirement extracted from the request."""

    required: bool = Field(default=False)
    methods: list[Literal["email_password", "admin_login", "other"]] = Field(
        default_factory=list
    )
    notes: str = Field(default="", description="Clarifications or limits about authentication")


class NonFunctionalRequirement(StrictModel):
    """A quality or operational constraint."""

    category: Literal[
        "security", "usability", "performance", "accessibility", "reliability", "maintainability"
    ]
    description: str
    priority: Literal["must", "should", "could"] = "should"


class ApplicationSpec(StrictModel):
    """Complete, validated requirement specification for the next workflow nodes."""

    source_requirement: str = Field(
        default="", description="Original natural-language requirement entered by the user"
    )
    application_name: str = Field(description="Short, human-readable application name")
    application_slug: str = Field(
        default="", description="Lowercase folder-safe identifier, for example expense-tracker"
    )
    purpose: str = Field(description="One or two sentence application purpose")
    application_category: str = Field(
        description="For example: management system, tracker, booking app or quiz app"
    )
    target_users: list[str] = Field(
        default_factory=list, description="Intended user groups"
    )
    user_roles: list[str] = Field(
        default_factory=list, description="Roles represented in the application"
    )
    core_features: list[str] = Field(
        description="Concise list of the main requested application features"
    )
    functional_requirements: list[FunctionalRequirement] = Field(
        default_factory=list,
        description="Detailed functional requirements with priority and testable acceptance criteria",
    )
    non_functional_requirements: list[NonFunctionalRequirement] = Field(
        default_factory=list,
        description="Quality requirements and operational constraints",
    )
    data_entities: list[DataEntity] = Field(
        default_factory=list, description="Database entities with typed fields"
    )
    relationships: list[EntityRelationship] = Field(
        default_factory=list, description="Relationships between the data entities"
    )
    suggested_pages: list[str] = Field(
        default_factory=list, description="Simple list of suggested frontend pages"
    )
    pages: list[PageDefinition] = Field(
        default_factory=list, description="Detailed proposed pages and their content"
    )
    authentication: AuthenticationSpec = Field(default_factory=AuthenticationSpec)
    assumptions: list[str] = Field(
        default_factory=list,
        description="Details assumed because the user did not specify them",
    )
    open_questions: list[str] = Field(
        default_factory=list,
        description="Important questions that should be clarified before implementation",
    )
    constraints: list[str] = Field(
        default_factory=list, description="Technical or scope constraints from the request"
    )
    out_of_scope: list[str] = Field(
        default_factory=list, description="Features intentionally excluded from the first version"
    )

    @model_validator(mode="after")
    def normalize_and_check_specification(self):
        # Create a predictable folder slug if Gemini leaves it blank.
        if not self.application_slug:
            slug = re.sub(r"[^a-z0-9]+", "-", self.application_name.lower()).strip("-")
            self.application_slug = slug or "generated-app"
        else:
            slug = re.sub(r"[^a-z0-9]+", "-", self.application_slug.lower()).strip("-")
            self.application_slug = slug or "generated-app"

        # Keep compatibility fields and detailed page definitions aligned.
        if not self.suggested_pages and self.pages:
            self.suggested_pages = [page.name for page in self.pages]
        if not self.pages and self.suggested_pages:
            self.pages = [PageDefinition(name=name) for name in self.suggested_pages]

        entity_names = [entity.name.casefold() for entity in self.data_entities]
        if len(entity_names) != len(set(entity_names)):
            raise ValueError("Data entity names must be unique.")

        known_entities = set(entity_names)
        for relationship in self.relationships:
            if relationship.from_entity.casefold() not in known_entities:
                raise ValueError(
                    f"Relationship references unknown entity '{relationship.from_entity}'."
                )
            if relationship.to_entity.casefold() not in known_entities:
                raise ValueError(
                    f"Relationship references unknown entity '{relationship.to_entity}'."
                )

        for page in self.pages:
            for entity_name in page.related_entities:
                if entity_name.casefold() not in known_entities:
                    raise ValueError(
                        f"Page '{page.name}' references unknown entity '{entity_name}'."
                    )
        return self


# Existing Phase 1 imports continue to work while Phase 2 uses the clearer name.
RequirementAnalysis = ApplicationSpec
