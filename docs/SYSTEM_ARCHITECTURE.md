# CodeCraft System Architecture

## Component view

```mermaid
flowchart TD
    U[User requirement] --> R[Requirement Analysis Agent]
    R --> S[Validated ApplicationSpec]
    S --> A[Architecture Agent / Offline Planner]
    A --> P[Validated ArchitecturePlan]
    P --> G[Code Generation Engine]
    K[Local Knowledge Base] --> L[Document Loader and Chunker]
    L --> E[Feature-hashed lexical embeddings]
    E --> V[(SQLite Vector Store)]
    P --> Q[Retrieval query]
    V --> Q
    Q --> C[Retrieved RAG context and policy IDs]
    C --> G
    G --> F[Generated project + integrity manifest]
    F --> X[Project Validator]
    X --> T[Testing Agent]
    T --> D{Tests passed?}
    D -->|Yes| Z[Final application and report]
    D -->|No| B[Debugging Agent]
    B -->|Verified repair| T
    B -->|Unknown / blocked / limit reached| M[Manual review]
```

## LangGraph workflow

```mermaid
flowchart TD
    START((START)) --> ENTRY{Available input?}
    ENTRY -->|New requirement| REQ[Requirement node]
    ENTRY -->|Saved specification| ARCH[Architecture node]
    ENTRY -->|Saved architecture| CODE[Code generation node]
    REQ --> ARCH
    ARCH --> CODE
    CODE --> TEST[Testing node]
    TEST --> PASS{Testing status}
    PASS -->|Passed| FINAL[Finalize node]
    PASS -->|Failed and cycles remain| DEBUG[Debugging node]
    PASS -->|Failed and limit reached| FINAL
    DEBUG --> FIX{Verified repair?}
    FIX -->|Yes| TEST
    FIX -->|No / diagnosed / blocked| FINAL
    FINAL --> END((END))
```

## Data artifacts

| Artifact | Format | Main consumer |
|---|---|---|
| Application specification | JSON / Pydantic | Architecture planner |
| Architecture plan | JSON / Pydantic | Generator and SQL renderer |
| RAG context | JSON + Markdown | Code generator and reviewer |
| Generated app | Python, HTML, CSS, JS, SQL | Local runner and user |
| Integrity manifest | JSON + SHA-256 | Project validator |
| Testing report | JSON | Debugging Agent and evaluator |
| Debugging report | JSON | Workflow and reviewer |
| Workflow execution report | JSON | User and evaluator |
| Benchmark report | JSON, CSV, Markdown | Academic evaluation |
| Human review | JSON | Usability/quality summary |

## Trust boundaries

- Gemini output is treated as untrusted until Pydantic validation succeeds.
- Generated application source is created from reviewed templates rather than arbitrary model-written source in the MVP.
- Generated project paths are restricted to the CodeCraft generated workspace.
- Preflight validation runs before generated tests or application startup.
- The subprocess runner is bounded, but it is not a full OS/container sandbox.
