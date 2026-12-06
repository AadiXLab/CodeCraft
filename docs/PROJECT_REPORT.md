# CodeCraft: An Agentic GenAI System for Automated Software Development from Natural Language Requirements

**Project type:** Individual Applied GenAI Project — Track B  
**Domain:** Software Engineering & Code Intelligence  
**Author:** Aditya Jaiswal  
**Programme:** B.Tech Computer Science Engineering (Data Science), UPES

> Draft academic report. Replace bracketed institution-specific details and insert the locally generated benchmark report before final submission. Do not represent unrun experiments as results.

## Abstract

CodeCraft explores how Generative AI and agentic workflows can assist the early stages of software development by converting natural-language application requirements into small, runnable CRUD-style web applications. The system uses a pre-trained Large Language Model (LLM) for requirement interpretation and optional architecture generation, Pydantic schemas for structured validation, a deterministic offline architecture fallback, a local Retrieval-Augmented Generation (RAG) pipeline for retrieving development guidance, a controlled template-based generator for FastAPI/SQLite/HTML/CSS/JavaScript applications, and automated validation, testing and bounded debugging components. LangGraph coordinates these components through typed shared state and conditional workflow edges. The system deliberately limits its scope to small applications such as expense trackers, library systems, student records, inventory tools and quiz applications rather than arbitrary production software.

The project emphasizes reproducibility and inspectability. Generated projects contain an integrity manifest, application configuration, SQL schema, tests, RAG context and a README. Evaluation is performed through a five-case offline benchmark suite. The benchmark reports application generation success, end-to-end test success, API test pass rate, expected-source retrieval recall and execution time. Requirement-understanding accuracy and human usability are reported separately because they require actual LLM outputs or human review; they are not inferred from deterministic fixtures.

## 1. Introduction

Traditional software development requires knowledge of programming languages, backend frameworks, databases, frontend technologies and testing practices. This can make prototyping time-consuming and can create an entry barrier for non-technical users. CodeCraft investigates a controlled alternative: a user describes a small application, and a sequence of specialized software-development stages prepares a runnable prototype.

The project does not attempt to replace professional developers. Its objective is to demonstrate practical GenAI concepts across a constrained software development lifecycle (SDLC): requirement analysis, architecture planning, database design, documentation retrieval, code generation, testing and debugging.

## 2. Problem Statement

A natural-language request does not directly specify database columns, API routes, frontend components or validation rules. A system that simply prompts an LLM to write an application in one response may produce incomplete, inconsistent or untested files. CodeCraft addresses this by separating the process into validated intermediate artifacts and explicit workflow stages.

## 3. Objectives

1. Convert natural-language requests into structured application specifications.
2. Produce frontend, backend, API and relational database plans.
3. Retrieve relevant local technical documentation and apply selected guidance during generation.
4. Generate actual FastAPI, SQLite and HTML/CSS/JavaScript project files.
5. Validate generated file structure, integrity, Python syntax and SQL schema.
6. Execute a bounded generated API test suite.
7. Diagnose selected failures and apply only reviewed, reversible repairs.
8. Orchestrate the stages using LangGraph.
9. Evaluate performance across multiple CRUD application types.

## 4. Scope and Assumptions

### Included

- Small CRUD-oriented web applications.
- FastAPI backend, SQLite database and HTML/CSS/JavaScript frontend.
- Metadata-driven forms, tables, basic search and record-count dashboard.
- Local Markdown/text RAG knowledge base.
- Local automated validation and API tests.
- Bounded local execution for CodeCraft-generated templates.
- Offline evaluation suite and human-review capture.

### Excluded from the MVP

- Production-scale systems and arbitrary application requirements.
- Production authentication, authorization and account lifecycle unless separately implemented and reviewed.
- Payment processing, external banking, email/SMS integrations and third-party deployment.
- Unrestricted execution of arbitrary LLM-generated shell commands.
- Full container/OS sandboxing.
- Claims of production readiness or security certification.

## 5. Technology Stack

| Component | Technology | Role |
|---|---|---|
| Main language | Python | Agent services, orchestration and generation |
| LLM | Google Gemini API | Requirement understanding and optional architecture generation |
| Structured validation | Pydantic | Validate intermediate contracts |
| UI | Streamlit | CodeCraft dashboard |
| Agent orchestration | LangGraph | Shared state, graph nodes and conditional routing |
| RAG documents | Local Markdown/text | Technical knowledge base |
| Embeddings | Feature-hashed lexical vectors | Lightweight offline text representation |
| Vector persistence | SQLite | Store vectors and document metadata |
| Generated backend | FastAPI | REST API endpoints |
| Generated frontend | HTML/CSS/JavaScript | User interface |
| Generated database | SQLite | Application records |
| Testing | Pytest + HTTPX | Generated API tests |
| Project packaging | Python zipfile | Downloadable application archive |

## 6. System Architecture

The user supplies either a new natural-language requirement or a previously saved specification/architecture. The Requirement Agent produces an `ApplicationSpec`. The Architecture Agent or offline planner creates an `ArchitecturePlan`. The RAG service retrieves relevant knowledge-base chunks and policy identifiers. The generator combines the validated architecture and retrieved context to write a controlled set of reviewed templates. A manifest records SHA-256 hashes for generated files. The validator checks path safety, file inventory, hashes, Python syntax, runtime configuration and SQLite DDL. The Testing Agent runs the generated API suite. When tests fail, the Debugging Agent may apply an allowlisted, reversible repair and request a fresh test run. LangGraph coordinates transitions and retains an execution trace.

See `SYSTEM_ARCHITECTURE.md` for component and workflow diagrams.

## 7. Implementation Details

### 7.1 Requirement Analysis

The LLM returns a Pydantic-validated `ApplicationSpec` containing application purpose, user roles, features, functional and non-functional requirements, entities, fields, relationships, pages, assumptions and constraints. Saved JSON allows later phases to continue without another Gemini request.

### 7.2 Architecture and Database Design

The Gemini architecture path is optional. The offline planner constructs a deterministic baseline from the saved specification. It derives SQLite tables and CRUD API plans, and infers a foreign key only when an integer field follows a recognized `<entity>_id` convention. Such inferred relationships must be reviewed; the offline planner is not a substitute for domain modelling.

### 7.3 RAG

The RAG pipeline loads local `.md` and `.txt` documents, chunks them with overlap, computes normalized 384-dimensional feature-hashed lexical vectors, stores them in SQLite and performs cosine-similarity retrieval. Policy identifiers embedded in retrieved chunks can influence generation—for example, a REST create status policy can configure POST responses, and a database indexing policy can add indexes for searchable fields.

The current embedder is lexical and feature-hashed. It is not a transformer embedding model and should not be described as deep semantic understanding. A Sentence Transformers or equivalent semantic embedding model is a future improvement.

### 7.4 Code Generation

The generator uses reviewed templates and a validated architecture to write a backend, frontend, SQL schema, runtime configuration, tests, README and RAG context. User-entered values are passed to parameterized SQL. SQL identifiers come from validated schema data. A SHA-256 manifest captures generated template files for later integrity checks.

### 7.5 Validation and Testing

Preflight validation rejects symlinks and unsafe paths, checks the manifest and required files, verifies file hashes, parses Python source, validates runtime configuration and executes the SQLite DDL in memory with foreign-key checks. The Testing Agent then invokes only the generated `tests/test_api.py` using a bounded subprocess and timeout.

### 7.6 Debugging

The current debugging implementation is intentionally narrow. It diagnoses failures and can apply a known allowlisted correction to the generated POST response status when the saved RAG policy and configuration require it. It backs up the original source file, refreshes the manifest, validates again and reruns tests. Unknown failure types are diagnosed but not automatically rewritten.

### 7.7 Agentic Orchestration

LangGraph uses a typed shared state, nodes for the existing services, normal and conditional edges, reducer-backed event history and a bounded recursion limit. A saved architecture can start directly at code generation. Passing tests route to finalization; failed tests can route to debugging if the configured cycle limit permits. A verified repair returns to testing.

## 8. Evaluation Methodology

The built-in offline benchmark contains five curated application specifications: Expense Tracker, Library Management, Student Management, Inventory Management and Quiz Application. Each case uses a reference Pydantic specification, offline architecture planning, local RAG retrieval, template generation and a generated API test run.

Metrics and formulae are defined in `EVALUATION_PROTOCOL.md`. The system exports JSON, CSV and Markdown reports. An optional human-review form records requirement match, functional completeness, usability, code readability and documentation quality on a 1–5 scale.

**Important measurement boundary:** the offline suite starts from curated structured specifications. It therefore isolates architecture, RAG, generation and testing, but does not measure Gemini requirement-extraction accuracy. The UI contains a separate comparison tool for an actual saved Requirement Agent output against a curated reference. Human quality scores require a reviewer and are never fabricated.

## 9. Observed Demonstration Evidence

A user-run Library Management workflow screenshot showed a generated application, eight retrieved RAG documentation sources, two applied RAG policies, and a final test report of 28 passed tests and zero failures. This is one observed demonstration run, not a five-case benchmark result and not a claim of production readiness.

Insert the results generated on the final target machine here:

- Benchmark run ID: `[insert]`
- Machine / OS: `[insert]`
- Python version: `[insert]`
- Dependency versions: `[insert]`
- Cases passed: `[insert]`
- Generation success rate: `[insert]`
- End-to-end success rate: `[insert]`
- API test pass rate: `[insert]`
- Mean expected-source recall@k: `[insert]`
- Mean execution time: `[insert]`
- Human evaluation summary: `[insert after review]`

Attach the generated JSON/CSV/Markdown benchmark report in the appendix.

## 10. Limitations

1. The offline architecture planner is rule-based and may infer incomplete relationships.
2. The RAG embedder is feature-hashed lexical rather than transformer-based semantic embeddings.
3. The generated application template is a controlled CRUD baseline; domain-specific workflows require extension.
4. Production authentication, authorization, advanced business rules and deployment are outside the current MVP.
5. The local subprocess runner uses path, manifest and timeout controls but is not a complete operating-system sandbox.
6. Requirement accuracy cannot be measured by the offline fixture benchmark alone.
7. Timing and test results depend on the environment and dependency versions.
8. Gemini availability and quota can prevent live LLM stages; saved artifacts and offline modes allow other stages to proceed.

## 11. Future Work

- Replace lexical feature hashing with a semantic embedding model and compare retrieval quality.
- Add golden-set evaluation of actual LLM requirement extraction.
- Broaden the allowlisted repair catalogue with mutation-tested patches.
- Add container-based execution isolation.
- Add domain-specific workflows such as book issue/return and stock adjustment.
- Improve accessibility, responsive UI, authentication and role-based access control.
- Run multi-reviewer usability studies and report inter-rater agreement.
- Add a reproducible CI workflow and versioned benchmark dataset.

## 12. Conclusion

CodeCraft demonstrates a staged and inspectable approach to using GenAI for small-scale application development. Its principal contribution is the integration of structured requirement analysis, architecture planning, local RAG, controlled code generation, automated validation/testing, bounded debugging and LangGraph orchestration. The final evaluation should be based on benchmark reports and human reviews generated on the target environment, with the limitations above stated explicitly.

## References and Documentation

- Google Gemini API documentation: https://ai.google.dev/gemini-api/docs
- LangGraph documentation: https://docs.langchain.com/oss/python/langgraph/overview
- Pydantic documentation: https://docs.pydantic.dev/
- FastAPI documentation: https://fastapi.tiangolo.com/
- Streamlit documentation: https://docs.streamlit.io/
- Pytest documentation: https://docs.pytest.org/
- SQLite documentation: https://www.sqlite.org/docs.html
