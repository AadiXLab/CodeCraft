import sqlite3

import pytest

from app.agents.offline_architecture import OfflineArchitecturePlanner
from app.generator.sql_renderer import render_sqlite_ddl
from app.schemas.requirement_analysis import ApplicationSpec
from tests.architecture_samples import sample_application_spec


def test_offline_planner_generates_valid_baseline_without_gemini():
    spec = sample_application_spec()
    plan = OfflineArchitecturePlanner().run(spec)

    assert plan.generation_mode == "offline_rules"
    assert plan.application_slug == spec.application_slug
    assert {table.source_entity for table in plan.database.tables if table.source_entity} == {
        entity.name for entity in spec.data_entities
    }
    assert {table.table_name for table in plan.database.tables} >= {
        "books", "students", "book_issues"
    }
    assert len(plan.backend.endpoints) == len(plan.database.tables) * 5
    assert plan.frontend.pages


def test_offline_planner_infers_compatible_foreign_keys_and_sql_executes():
    plan = OfflineArchitecturePlanner().run(sample_application_spec())
    issues = next(table for table in plan.database.tables if table.table_name == "book_issues")
    book_id = next(column for column in issues.columns if column.name == "book_id")
    student_id = next(column for column in issues.columns if column.name == "student_id")

    assert (book_id.foreign_key_table, book_id.foreign_key_column) == ("books", "id")
    assert (student_id.foreign_key_table, student_id.foreign_key_column) == ("students", "id")

    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(render_sqlite_ddl(plan))
    foreign_keys = connection.execute("PRAGMA foreign_key_list(book_issues)").fetchall()
    assert len(foreign_keys) == 2
    connection.close()


def test_offline_planner_has_no_gemini_generated_claim():
    plan = OfflineArchitecturePlanner().run(sample_application_spec())
    assert "Rule-based baseline" in plan.architecture_summary
    assert any("Offline rule-based architecture" in note for note in plan.implementation_notes)


def test_offline_planner_requires_at_least_one_entity():
    spec = ApplicationSpec(
        application_name="Simple Notes",
        application_slug="simple-notes",
        purpose="Store short notes.",
        application_category="Productivity app",
        core_features=["Create notes", "View notes"],
        data_entities=[],
    )
    with pytest.raises(ValueError, match="at least one data entity"):
        OfflineArchitecturePlanner().run(spec)


def test_offline_planner_adds_many_to_many_join_table():
    spec = ApplicationSpec(
        application_name="Course Enrolment",
        application_slug="course-enrolment",
        purpose="Manage students and courses.",
        application_category="Management system",
        core_features=["Manage students", "Manage courses", "Enroll students"],
        data_entities=[
            {"name": "Student", "fields": [{"name": "name", "data_type": "string"}]},
            {"name": "Course", "fields": [{"name": "title", "data_type": "string"}]},
        ],
        relationships=[
            {
                "from_entity": "Student",
                "to_entity": "Course",
                "relationship_type": "many-to-many",
            }
        ],
    )
    plan = OfflineArchitecturePlanner().run(spec)
    join_table = next(table for table in plan.database.tables if table.source_entity == "")
    assert join_table.table_name == "student_course"
    assert len([column for column in join_table.columns if column.primary_key]) == 2

    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(render_sqlite_ddl(plan))
    connection.close()
