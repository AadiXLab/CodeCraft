# CodeCraft benchmark suite

The offline benchmark includes five curated structured reference specifications:

1. Expense Tracker
2. Library Management System
3. Student Management System
4. Inventory Management System
5. Quiz Application

Each case runs the offline architecture planner, local RAG retrieval, template-driven generator, project preflight validator and generated API tests. Reports are written to `data/evaluation/reports` in JSON, CSV and Markdown.

**Interpretation:** These fixtures measure the deterministic architecture/generation/testing path. They do not measure Gemini requirement-understanding accuracy. Requirement accuracy must be evaluated separately by comparing actual Requirement Agent output against a manually reviewed gold specification. Human usability and quality scores must be entered by a reviewer; CodeCraft does not fabricate these scores.
