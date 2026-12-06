# CodeCraft Viva Preparation — Questions and Suggested Answers

## Project and motivation

**1. What is CodeCraft?**  
CodeCraft is an agentic GenAI system that converts natural-language requirements into small CRUD-style web applications through requirement analysis, architecture planning, RAG, code generation, testing and controlled debugging.

**2. What problem does it solve?**  
It reduces repetitive initial prototyping work and demonstrates how natural-language requirements can be transformed into structured, testable software artifacts.

**3. Why is the scope limited to CRUD applications?**  
An individual academic project needs a reproducible and testable boundary. Arbitrary production applications would require extensive domain logic, security, scaling and integrations.

**4. What is the main contribution?**  
The contribution is the connected development pipeline with validated intermediate artifacts, local documentation retrieval, integrity checks, automated tests and conditional agent orchestration—not a new foundation model.

## GenAI concepts

**5. What is an LLM?**  
A large language model is a neural model trained on large text/code corpora to predict and generate token sequences. CodeCraft uses a pre-trained model rather than training one from scratch.

**6. What is an agent in CodeCraft?**  
An agent is a component with a defined responsibility, controlled inputs/outputs and access to relevant tools or services. Examples include Requirement, Architecture, Testing and Debugging agents.

**7. What is the difference between an agent and a workflow?**  
An agent performs a task; the workflow controls when components run, which state they receive and which stage follows.

**8. What is RAG?**  
Retrieval-Augmented Generation retrieves relevant external/local knowledge and supplies it as context to a generation step.

**9. Does CodeCraft use real RAG?**  
Yes. It loads local documents, chunks them, embeds them into lexical feature-hash vectors, stores them in SQLite, retrieves top-k chunks and passes the content and policy identifiers into the application generator. The current embeddings are lexical, not transformer semantic embeddings.

**10. What is an embedding?**  
An embedding is a numerical vector representation of content used for similarity comparison. CodeCraft's current baseline maps tokens and adjacent-token features into a normalized 384-dimensional vector.

**11. Why use a vector database?**  
It stores embeddings and their source text/metadata so the system can rank knowledge chunks by vector similarity. CodeCraft uses SQLite as a lightweight local store.

## Architecture and implementation

**12. Why Pydantic?**  
Pydantic validates data against explicit schemas. It catches missing, malformed or unexpected fields before downstream generation consumes them.

**13. What is an ApplicationSpec?**  
It is the structured requirement artifact containing application purpose, users, features, entities, fields, relationships, pages and constraints.

**14. What is an ArchitecturePlan?**  
It describes frontend pages, backend modules/endpoints, relational database tables/columns/keys and project files.

**15. Why use SQLite?**  
SQLite is simple, embedded and suitable for small local prototypes without a separate database server.

**16. Why FastAPI?**  
FastAPI provides Python-based REST endpoints and automatic API documentation, and works well with the generated CRUD templates.

**17. Why Streamlit?**  
It lets the project provide a Python-based dashboard without creating a separate React control frontend.

**18. Why LangGraph?**  
LangGraph provides stateful graph orchestration with nodes, edges and conditional transitions. It supports the test-pass and test-fail/debug/re-test paths.

**19. What is shared state?**  
Shared state is the structured data passed between workflow nodes, such as the application specification, architecture plan, project path, test report and execution events.

## Testing and debugging

**20. How does CodeCraft validate generated code?**  
It verifies workspace paths and symlinks, the SHA-256 manifest, required files, Python syntax, runtime configuration and SQLite DDL before running the generated test suite.

**21. What does the Testing Agent do?**  
It executes preflight checks and a bounded generated API test suite, then records individual results, test counts and table-level coverage.

**22. What does the Debugging Agent do?**  
It diagnoses failures and applies only a small allowlisted, reversible repair when a known pattern matches. Unknown failures are not rewritten automatically.

**23. Why back up files before repair?**  
Backups allow rollback if post-repair validation or testing fails and preserve evidence of what changed.

**24. Is the generated code fully sandboxed?**  
No. CodeCraft uses path restrictions, manifest verification, bounded subprocess timeouts and reviewed templates. This is not a full container or OS sandbox.

## Evaluation

**25. What are the benchmark applications?**  
Expense Tracker, Library Management, Student Management, Inventory Management and Quiz Application.

**26. What is generation success rate?**  
The number of selected benchmark cases for which the generated directory and ZIP exist divided by selected cases.

**27. What is the API test pass rate?**  
Passed generated API test cases divided by executed API test cases.

**28. How is RAG relevance evaluated?**  
The offline benchmark measures expected-source recall@k against a curated source list. Retrieval cosine similarity is also logged, but it is not a human relevance score.

**29. Does the offline benchmark measure Gemini requirement accuracy?**  
No. It uses pre-structured reference ApplicationSpec fixtures. Actual LLM extraction must be compared against a gold reference specification, and the UI provides entity/field/feature/page comparisons for that purpose.

**30. What are the main limitations?**  
The supported app scope is constrained, offline architecture is heuristic, RAG vectors are lexical, some domain-specific workflows need custom code, and local process execution is not a complete security sandbox.
