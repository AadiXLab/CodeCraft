# CodeCraft Demonstration Script (8–10 minutes)

## Before the demonstration

1. Launch CodeCraft using the existing virtual environment.
2. Confirm the local RAG knowledge base has been indexed.
3. Keep one saved Library Management or Expense Tracker architecture available.
4. Do not depend on Gemini for the main live demonstration; choose the saved-architecture path.
5. Have a previously generated app and report available as a fallback in case the demonstration machine is slow.

## Suggested sequence

### 1. Introduce the problem (1 minute)

Explain that a natural-language request must be converted into validated entities, fields, pages, routes and database schema before code can be reliably generated.

### 2. Show requirement analysis (1 minute)

Show a saved `ApplicationSpec`. Explain functional requirements, data entities, relationships and assumptions. Mention that a live Gemini request is optional and may be affected by API quota.

### 3. Show architecture planning (1 minute)

Open Architecture & Database. Show tables, keys, endpoints and project file plan. Distinguish Gemini architecture mode from offline rule-based baseline.

### 4. Demonstrate RAG (1 minute)

Show indexed document count, a retrieval query, top-k chunks, scores and policy IDs. Explain the current lexical feature-hash vector implementation honestly.

### 5. Generate the application (1 minute)

Show generated project files, database schema, configuration and RAG context. Download the ZIP if requested.

### 6. Validate and test (1 minute)

Show manifest/hash checks, syntax validation, SQLite schema execution and API test report.

### 7. Show LangGraph workflow (1–2 minutes)

Run from a saved architecture. Explain state, nodes and conditional test/debug route. Show execution trace and final report.

### 8. Show evaluation (1–2 minutes)

Run one or all benchmark cases. Show JSON/CSV/Markdown outputs. Explain which metrics are measured and which remain not measured without LLM gold comparisons or human review.

## Closing statement

CodeCraft is an academic MVP for a controlled set of CRUD-style applications. It demonstrates a staged LLM/RAG/agentic workflow with local validation, generated tests and bounded repair. It is not an unrestricted production-code generator or a complete sandbox.
