"""Shared fixtures for offline Architecture Agent tests."""

from app.schemas.architecture_plan import ArchitecturePlan
from app.schemas.requirement_analysis import ApplicationSpec


def sample_application_spec() -> ApplicationSpec:
    return ApplicationSpec(
        application_name="Library Management System",
        application_slug="library-management-system",
        purpose="Manage books, students and book issue records.",
        application_category="Management system",
        target_users=["Librarian", "Students"],
        user_roles=["Admin", "Student"],
        core_features=["Manage books", "Search books", "Issue and return books"],
        data_entities=[
            {
                "name": "Book",
                "description": "A book in the library catalog.",
                "fields": [
                    {"name": "title", "data_type": "string"},
                    {"name": "author", "data_type": "string"},
                    {"name": "isbn", "data_type": "string", "unique": True},
                ],
            },
            {
                "name": "Student",
                "description": "A student who can borrow books.",
                "fields": [
                    {"name": "student_id", "data_type": "string", "unique": True},
                    {"name": "name", "data_type": "string"},
                    {"name": "email", "data_type": "string", "unique": True},
                ],
            },
            {
                "name": "BookIssue",
                "description": "A record of a book issued to a student.",
                "fields": [
                    {"name": "book_id", "data_type": "integer"},
                    {"name": "student_id", "data_type": "integer"},
                    {"name": "issue_date", "data_type": "date"},
                    {"name": "return_date", "data_type": "date", "required": False},
                ],
            },
        ],
        relationships=[
            {"from_entity": "BookIssue", "to_entity": "Book", "relationship_type": "one-to-many"},
        ],
        suggested_pages=["Dashboard", "Books", "Students", "Issue and Return"],
    )


def sample_architecture_plan() -> ArchitecturePlan:
    return ArchitecturePlan(
        application_name="Library Management System",
        application_slug="library-management-system",
        architecture_summary="A small FastAPI and SQLite CRUD application with a vanilla JavaScript frontend.",
        frontend={
            "entry_page": "Dashboard",
            "pages": [
                {"name": "Dashboard", "route": "/", "purpose": "Show library statistics.", "components": ["summary cards"]},
                {"name": "Books", "route": "/books", "purpose": "Manage and search books.", "components": ["book table", "book form"], "api_dependencies": ["/api/books"]},
                {"name": "Students", "route": "/students", "purpose": "Manage students.", "components": ["student table"], "api_dependencies": ["/api/students"]},
                {"name": "Issue and Return", "route": "/issues", "purpose": "Track borrowing.", "components": ["issue form"], "api_dependencies": ["/api/book-issues"]},
            ],
            "shared_components": ["navigation", "page header", "status badge"],
        },
        backend={
            "modules": ["book routes", "student routes", "issue routes", "database access"],
            "endpoints": [
                {"method": "GET", "path": "/api/books", "summary": "List and search books.", "related_table": "books", "query_parameters": ["search"]},
                {"method": "POST", "path": "/api/books", "summary": "Create a book.", "related_table": "books", "request_fields": ["title", "author", "isbn"]},
                {"method": "GET", "path": "/api/students", "summary": "List students.", "related_table": "students"},
                {"method": "POST", "path": "/api/book-issues", "summary": "Issue a book.", "related_table": "book_issues", "request_fields": ["book_id", "student_id", "issue_date"]},
            ],
        },
        database={
            "tables": [
                {
                    "table_name": "books", "source_entity": "Book", "description": "Library books.",
                    "columns": [
                        {"name": "id", "logical_type": "integer", "sqlite_type": "INTEGER", "primary_key": True, "autoincrement": True},
                        {"name": "title", "logical_type": "string", "sqlite_type": "TEXT"},
                        {"name": "author", "logical_type": "string", "sqlite_type": "TEXT"},
                        {"name": "isbn", "logical_type": "string", "sqlite_type": "TEXT", "unique": True},
                    ],
                    "indexes": [{"name": "idx_books_title", "columns": ["title"]}],
                },
                {
                    "table_name": "students", "source_entity": "Student", "description": "Library students.",
                    "columns": [
                        {"name": "id", "logical_type": "integer", "sqlite_type": "INTEGER", "primary_key": True, "autoincrement": True},
                        {"name": "student_id", "logical_type": "string", "sqlite_type": "TEXT", "unique": True},
                        {"name": "name", "logical_type": "string", "sqlite_type": "TEXT"},
                        {"name": "email", "logical_type": "string", "sqlite_type": "TEXT", "unique": True},
                    ],
                },
                {
                    "table_name": "book_issues", "source_entity": "BookIssue", "description": "Book borrowing records.",
                    "columns": [
                        {"name": "id", "logical_type": "integer", "sqlite_type": "INTEGER", "primary_key": True, "autoincrement": True},
                        {"name": "book_id", "logical_type": "integer", "sqlite_type": "INTEGER", "foreign_key_table": "books", "foreign_key_column": "id"},
                        {"name": "student_id", "logical_type": "integer", "sqlite_type": "INTEGER", "foreign_key_table": "students", "foreign_key_column": "id"},
                        {"name": "issue_date", "logical_type": "date", "sqlite_type": "TEXT"},
                        {"name": "return_date", "logical_type": "date", "sqlite_type": "TEXT", "nullable": True},
                    ],
                },
            ],
            "design_notes": ["Foreign keys are enabled for the SQLite connection."],
        },
        project_files=[
            {"path": "backend/main.py", "purpose": "FastAPI application entry point.", "language": "Python"},
            {"path": "backend/database.py", "purpose": "SQLite connection and schema.", "language": "Python"},
            {"path": "frontend/index.html", "purpose": "Main UI.", "language": "HTML"},
            {"path": "frontend/style.css", "purpose": "Frontend styling.", "language": "CSS"},
            {"path": "frontend/app.js", "purpose": "Frontend API integration.", "language": "JavaScript"},
            {"path": "tests/test_api.py", "purpose": "API tests.", "language": "Python"},
            {"path": "requirements.txt", "purpose": "Runtime dependencies.", "language": "Text"},
        ],
        security_considerations=["Use parameterized SQL queries.", "Validate all incoming request data."],
        implementation_notes=["Keep the first version single-admin unless additional roles are explicitly required."],
    )
