# CodeCraft Generation Rules

CodeCraft should generate small CRUD-oriented web applications from a validated architecture plan. Use FastAPI for the backend, SQLite for storage and vanilla HTML/CSS/JavaScript for the browser interface. Each generated table should receive list/search, create, read, update and delete operations where supported by its keys and relationships.

Prefer explicit data types, required-field validation, bounded pagination, clear HTTP status codes, reproducible SQL DDL and a basic API test suite. Keep generated applications self-contained, with their own README.md, requirements.txt and pytest.ini. Record which knowledge-base sources were retrieved so reviewers can inspect the technical grounding used during generation.
