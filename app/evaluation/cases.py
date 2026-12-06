"""Curated, offline benchmark cases for CodeCraft's supported CRUD application scope.

These are structured reference fixtures. They exercise the offline architecture,
RAG, code-generation and testing pipeline without consuming Gemini API quota.
They do NOT measure the LLM Requirement Agent's understanding accuracy.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from app.schemas.requirement_analysis import (
    ApplicationSpec,
    DataEntity,
    EntityField,
    EntityRelationship,
    FunctionalRequirement,
    PageDefinition,
)


@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    title: str
    requirement: str
    specification: ApplicationSpec
    expected_entities: tuple[str, ...]
    expected_features: tuple[str, ...]
    expected_rag_sources: tuple[str, ...]

    def validate_reference(self) -> list[str]:
        """Return missing fixture elements; an empty list means the fixture is complete."""
        actual_entities = {entity.name.casefold() for entity in self.specification.data_entities}
        missing = [name for name in self.expected_entities if name.casefold() not in actual_entities]
        feature_text = " ".join(self.specification.core_features).casefold()
        for feature in self.expected_features:
            if feature.casefold() not in feature_text:
                missing.append(f"feature:{feature}")
        return missing


def _field(name: str, data_type: str = "string", *, required: bool = True, unique: bool = False, description: str = "") -> EntityField:
    return EntityField(
        name=name,
        data_type=data_type,
        required=required,
        unique=unique,
        description=description,
    )


def _entity(name: str, fields: list[EntityField], description: str, display_field: str = "") -> DataEntity:
    return DataEntity(name=name, fields=fields, description=description, display_field=display_field)


def _fr(number: int, description: str, *criteria: str) -> FunctionalRequirement:
    return FunctionalRequirement(
        requirement_id=f"FR-{number:02d}",
        description=description,
        priority="must",
        acceptance_criteria=list(criteria),
    )


def get_benchmark_cases() -> list[BenchmarkCase]:
    """Return five deterministic application reference cases."""
    expense = ApplicationSpec(
        source_requirement=(
            "Build a student expense tracker. Students can record expenses, categorize them, "
            "search transactions and view monthly spending summaries."
        ),
        application_name="Student Expense Tracker",
        application_slug="student-expense-tracker-benchmark",
        purpose="Help college students record and review everyday expenses.",
        application_category="expense tracker",
        target_users=["College students"],
        user_roles=["Student"],
        core_features=["create expenses", "view expenses", "update expenses", "delete expenses", "search expenses", "monthly spending summary", "dashboard"],
        functional_requirements=[
            _fr(1, "Create and manage expense records", "A user can create an expense with title, amount, category and date.", "A saved expense appears in the expense list."),
            _fr(2, "Search expense records", "A user can search expense titles and categories."),
            _fr(3, "Review monthly totals", "The dashboard reports expense counts and totals."),
        ],
        data_entities=[_entity("Expense", [
            _field("title", description="Short expense label"),
            _field("amount", "number", description="Expense amount"),
            _field("category", description="Food, travel, education or other category"),
            _field("expense_date", "date", description="Date the expense occurred"),
            _field("notes", "text", required=False, description="Optional note"),
        ], "An individual student expense record.", "title")],
        suggested_pages=["Dashboard", "Expenses"],
        pages=[PageDefinition(name="Dashboard", purpose="Review overall and monthly spending", related_entities=["Expense"]), PageDefinition(name="Expenses", purpose="Create, search, edit and delete expenses", components=["Expense form", "Expense table", "Search"], related_entities=["Expense"])],
        constraints=["Use FastAPI, HTML/CSS/JavaScript and SQLite."],
        out_of_scope=["Bank account integration", "Payment processing"],
    )

    library = ApplicationSpec(
        source_requirement=(
            "Build a library management system with book and student records, book search, "
            "issue and return tracking, and a dashboard of issued books."
        ),
        application_name="Library Management System",
        application_slug="library-management-benchmark",
        purpose="Manage a small library's books, students and issue records.",
        application_category="library management system",
        target_users=["Librarians", "Students"],
        user_roles=["Admin", "Student"],
        core_features=["book management", "student management", "search books", "issue books", "return books", "issued books dashboard"],
        functional_requirements=[
            _fr(1, "Manage books", "An administrator can create, view, update and delete book records."),
            _fr(2, "Manage students", "An administrator can maintain student records."),
            _fr(3, "Track book issues", "An issue record references an existing book and student."),
            _fr(4, "Track returns", "An issue record can store a return date and status."),
        ],
        data_entities=[
            _entity("Book", [_field("title"), _field("author"), _field("isbn", unique=True), _field("category")], "A book in the library catalog.", "title"),
            _entity("Student", [_field("student_id", unique=True), _field("name"), _field("email", unique=True)], "A registered library student.", "name"),
            _entity("BookIssue", [_field("book_id", "integer"), _field("student_id", "integer"), _field("issue_date", "date"), _field("due_date", "date"), _field("returned_date", "date", required=False), _field("status")], "A book issue and return transaction.", "status"),
        ],
        relationships=[EntityRelationship(from_entity="Book", to_entity="BookIssue", relationship_type="one-to-many"), EntityRelationship(from_entity="Student", to_entity="BookIssue", relationship_type="one-to-many")],
        suggested_pages=["Dashboard", "Books", "Students", "Issue and Return"],
        pages=[PageDefinition(name="Dashboard", purpose="Review book and issue counts", related_entities=["Book", "BookIssue"]), PageDefinition(name="Books", purpose="Manage and search books", related_entities=["Book"]), PageDefinition(name="Students", purpose="Manage student records", related_entities=["Student"]), PageDefinition(name="Issue and Return", purpose="Record loans and returns", related_entities=["BookIssue", "Book", "Student"])],
        constraints=["Use FastAPI, HTML/CSS/JavaScript and SQLite."],
        out_of_scope=["Barcode scanning", "Email notifications"],
    )

    students = ApplicationSpec(
        source_requirement=(
            "Build a student management application that stores student profiles, departments, "
            "email addresses and enrollment dates, with search and a dashboard."
        ),
        application_name="Student Management System",
        application_slug="student-management-benchmark",
        purpose="Maintain student profiles and their department assignments.",
        application_category="student management system",
        target_users=["School or college administrators"],
        user_roles=["Admin"],
        core_features=["student records", "department management", "student search", "update student details", "dashboard"],
        functional_requirements=[
            _fr(1, "Maintain department records", "An administrator can create and update departments."),
            _fr(2, "Maintain student records", "A student record stores a unique student ID and email."),
            _fr(3, "Assign students to departments", "A student's department reference points to an existing department."),
            _fr(4, "Search students", "An administrator can search by student name or student ID."),
        ],
        data_entities=[
            _entity("Department", [_field("name", unique=True), _field("code", unique=True)], "An academic department.", "name"),
            _entity("Student", [_field("student_id", unique=True), _field("name"), _field("email", unique=True), _field("department_id", "integer"), _field("enrollment_date", "date")], "A student profile.", "name"),
        ],
        relationships=[EntityRelationship(from_entity="Department", to_entity="Student", relationship_type="one-to-many")],
        suggested_pages=["Dashboard", "Students", "Departments"],
        pages=[PageDefinition(name="Dashboard", purpose="Review student and department totals", related_entities=["Student", "Department"]), PageDefinition(name="Students", purpose="Manage and search student profiles", related_entities=["Student", "Department"]), PageDefinition(name="Departments", purpose="Manage department records", related_entities=["Department"])],
        constraints=["Use FastAPI, HTML/CSS/JavaScript and SQLite."],
        out_of_scope=["Attendance tracking", "Fee collection"],
    )

    inventory = ApplicationSpec(
        source_requirement=(
            "Build an inventory management application for products and stock movements. "
            "Users can manage products, record stock additions and removals, search products "
            "and see low-stock information."
        ),
        application_name="Inventory Management System",
        application_slug="inventory-management-benchmark",
        purpose="Track product catalogues and stock movement history.",
        application_category="inventory management system",
        target_users=["Small business inventory managers"],
        user_roles=["Admin", "Inventory Staff"],
        core_features=["product management", "stock movements", "add stock", "remove stock", "product search", "low-stock dashboard"],
        functional_requirements=[
            _fr(1, "Manage products", "Products have a unique SKU, name, quantity and unit price."),
            _fr(2, "Record stock movement", "A movement references an existing product and records quantity change."),
            _fr(3, "Search products", "Users can search product names and SKUs."),
            _fr(4, "Identify low stock", "The dashboard displays products at or below their reorder level."),
        ],
        data_entities=[
            _entity("Product", [_field("sku", unique=True), _field("name"), _field("category"), _field("quantity", "integer"), _field("unit_price", "number"), _field("reorder_level", "integer")], "A product held in inventory.", "name"),
            _entity("StockMovement", [_field("product_id", "integer"), _field("quantity_change", "integer"), _field("movement_type"), _field("movement_date", "date"), _field("notes", "text", required=False)], "A stock addition or removal event.", "movement_type"),
        ],
        relationships=[EntityRelationship(from_entity="Product", to_entity="StockMovement", relationship_type="one-to-many")],
        suggested_pages=["Dashboard", "Products", "Stock Movements"],
        pages=[PageDefinition(name="Dashboard", purpose="Review inventory totals and low-stock products", related_entities=["Product", "StockMovement"]), PageDefinition(name="Products", purpose="Manage and search products", related_entities=["Product"]), PageDefinition(name="Stock Movements", purpose="Record stock changes", related_entities=["StockMovement", "Product"])],
        constraints=["Use FastAPI, HTML/CSS/JavaScript and SQLite."],
        out_of_scope=["Supplier purchasing", "Accounting integration"],
    )

    quiz = ApplicationSpec(
        source_requirement=(
            "Build a quiz application where administrators create quizzes and questions, "
            "and students can record attempts and scores. Include a quiz list and dashboard."
        ),
        application_name="Quiz Application",
        application_slug="quiz-application-benchmark",
        purpose="Manage quizzes, multiple-choice questions and student attempts.",
        application_category="quiz application",
        target_users=["Teachers", "Students"],
        user_roles=["Admin", "Student"],
        core_features=["quiz management", "question management", "multiple choice questions", "record attempts", "score tracking", "quiz dashboard"],
        functional_requirements=[
            _fr(1, "Manage quizzes", "An administrator can create and update quiz records."),
            _fr(2, "Manage questions", "A question belongs to an existing quiz and has answer options."),
            _fr(3, "Record attempts", "A quiz attempt references a quiz and stores a score."),
            _fr(4, "Review quiz activity", "The dashboard lists quiz and attempt counts."),
        ],
        data_entities=[
            _entity("Quiz", [_field("title"), _field("description", "text", required=False), _field("duration_minutes", "integer")], "A quiz container.", "title"),
            _entity("Question", [_field("quiz_id", "integer"), _field("prompt", "text"), _field("option_a"), _field("option_b"), _field("option_c"), _field("option_d"), _field("correct_option")], "A multiple-choice question belonging to a quiz.", "prompt"),
            _entity("QuizAttempt", [_field("quiz_id", "integer"), _field("student_name"), _field("score", "number"), _field("attempted_at", "datetime")], "A student's attempt at a quiz.", "student_name"),
        ],
        relationships=[EntityRelationship(from_entity="Quiz", to_entity="Question", relationship_type="one-to-many"), EntityRelationship(from_entity="Quiz", to_entity="QuizAttempt", relationship_type="one-to-many")],
        suggested_pages=["Dashboard", "Quizzes", "Questions", "Attempts"],
        pages=[PageDefinition(name="Dashboard", purpose="Review quiz and attempt totals", related_entities=["Quiz", "QuizAttempt"]), PageDefinition(name="Quizzes", purpose="Manage quizzes", related_entities=["Quiz"]), PageDefinition(name="Questions", purpose="Manage multiple-choice questions", related_entities=["Question", "Quiz"]), PageDefinition(name="Attempts", purpose="Review quiz attempts and scores", related_entities=["QuizAttempt", "Quiz"])],
        constraints=["Use FastAPI, HTML/CSS/JavaScript and SQLite."],
        out_of_scope=["Timed exam enforcement", "Proctoring", "Automated grading of free-text answers"],
    )

    return [
        BenchmarkCase("expense_tracker", "Expense Tracker", expense.source_requirement, expense,
                      ("Expense",), ("create expenses", "search expenses", "monthly spending summary"),
                      ("sqlite_search_and_indexes.md", "frontend_fetch_patterns.md", "testing_and_debugging.md")),
        BenchmarkCase("library_management", "Library Management", library.source_requirement, library,
                      ("Book", "Student", "BookIssue"), ("book management", "issue books", "return books"),
                      ("fastapi_crud_patterns.md", "sqlite_search_and_indexes.md", "security_guidelines.md")),
        BenchmarkCase("student_management", "Student Management", students.source_requirement, students,
                      ("Student", "Department"), ("student records", "department management", "student search"),
                      ("fastapi_crud_patterns.md", "frontend_fetch_patterns.md", "python_project_structure.md")),
        BenchmarkCase("inventory_management", "Inventory Management", inventory.source_requirement, inventory,
                      ("Product", "StockMovement"), ("product management", "stock movements", "low-stock dashboard"),
                      ("sqlite_search_and_indexes.md", "fastapi_crud_patterns.md", "security_guidelines.md")),
        BenchmarkCase("quiz_application", "Quiz Application", quiz.source_requirement, quiz,
                      ("Quiz", "Question", "QuizAttempt"), ("quiz management", "question management", "record attempts"),
                      ("frontend_fetch_patterns.md", "fastapi_crud_patterns.md", "testing_and_debugging.md")),
    ]


def get_case(case_id: str) -> BenchmarkCase:
    for case in get_benchmark_cases():
        if case.case_id == case_id:
            return case
    raise KeyError(f"Unknown CodeCraft benchmark case: {case_id}")
