# CodeCraft Evaluation Protocol

## 1. Benchmark purpose

The offline benchmark measures deterministic architecture planning, RAG retrieval, template-based application generation, preflight validation and generated API tests across five CRUD application categories. It is designed to run without Gemini API calls.

## 2. Benchmark cases

| Case ID | Application | Core entities |
|---|---|---|
| `expense_tracker` | Student Expense Tracker | Expense |
| `library_management` | Library Management System | Book, Student, BookIssue |
| `student_management` | Student Management System | Department, Student |
| `inventory_management` | Inventory Management System | Product, StockMovement |
| `quiz_application` | Quiz Application | Quiz, Question, QuizAttempt |

The curated structured specifications are the benchmark inputs. Each case includes expected entities, feature labels and expected RAG source documents.

## 3. Metrics

### Generation success rate

`generated cases / selected benchmark cases`

A case counts as generated when the generated project directory and downloadable ZIP both exist.

### End-to-end success rate

`cases with generation + preflight + API test suite all passing / selected cases`

### API test pass rate

`passed generated API test cases / executed generated API test cases`

Preflight checks are reported separately and are not included in this API-only denominator.

### Expected-source recall@k

`expected documentation sources present in top-k retrieved sources / expected documentation sources for the case`

This is a reference-source hit metric. It is not equivalent to a human relevance judgment or standard benchmark nDCG.

### Mean retrieval score

Arithmetic mean of the similarity values returned by CodeCraft's feature-hashed lexical vector retriever. These scores should only be compared within the same embedder/version and configuration.

### Mean end-to-end time

Arithmetic mean of per-case wall-clock durations, including architecture, retrieval, generation and testing. Compare only when recording the same hardware/software environment.

### Debugging success rate

`debugging cases marked fixed after verification / debugging cases attempted`

It is `not measured` when no benchmark case enters debugging. A run in which every case passes initially must not report 0% or 100% debugging success.

### Requirement-understanding accuracy

Not measured by the offline suite because it uses pre-structured gold `ApplicationSpec` objects. To evaluate actual Gemini extraction, save the Requirement Agent output and use the UI comparison tool against the selected curated reference. It reports entity precision/recall/F1, field precision/recall, feature recall and page recall separately.

### Human evaluation

Reviewers score each app from 1 (poor) to 5 (excellent) on requirement match, functional completeness, usability, code readability and documentation quality. Each review is saved with case and benchmark run ID. Report reviewer identity or anonymization policy as required by the institution.

## 4. Running the benchmark

PowerShell:

```powershell
cd "$HOME\Desktop\CodeCraft_Phase1"
& ".\.venv\Scripts\python.exe" scripts/run_benchmarks.py
```

Single case:

```powershell
& ".\.venv\Scripts\python.exe" scripts/run_benchmarks.py --case library_management
```

Include debugging for failures:

```powershell
& ".\.venv\Scripts\python.exe" scripts/run_benchmarks.py --debug-failures
```

The same suite is available in Streamlit under **9. Evaluation & Benchmarks**.

## 5. Output files

Each run creates a JSON, CSV and Markdown report in `data/evaluation/reports/`. Generated benchmark applications are stored separately under `workspaces/benchmark_generated/`. Per-case Testing Agent reports are stored under `data/evaluation/testing_reports/`.

## 6. Reproducibility checklist

Record the run ID, date/time, operating system, CPU/RAM if available, Python version, package versions, selected case IDs, test timeout, retrieval top-k, knowledge-base version and whether debugging was enabled. Keep raw JSON/CSV with the report. Do not merge different runs without their environment metadata.

## 7. Interpretation cautions

- Passing generated API tests does not prove complete domain correctness.
- CRUD coverage is not equivalent to acceptance testing of every natural-language requirement.
- Offline architecture planning is deterministic and limited by explicit rules.
- The lexical RAG embedder is not a transformer semantic model.
- Human review is needed for usability and requirement fit.
- Requirement extraction accuracy needs real LLM outputs compared against gold references.
