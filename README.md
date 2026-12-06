# CodeCraft

## An Agentic GenAI System for Automated Software Development from Natural Language Requirements

CodeCraft converts a natural-language description of a small CRUD application into a validated, runnable project built with **FastAPI, SQLite, HTML, CSS and JavaScript**. It combines live LLM-based requirement analysis, structured architecture planning, local Retrieval-Augmented Generation (RAG), controlled template-based code generation, validation, testing, bounded debugging and **LangGraph** orchestration.

The project demonstrates how an agentic workflow can coordinate software-development stages while keeping generated output reviewable and system behavior transparent.

---

## Project at a glance

| Area | Implementation |
|---|---|
| User interface | Streamlit |
| Generated-app backend | FastAPI |
| Generated-app database | SQLite |
| Generated-app frontend | HTML, CSS and JavaScript |
| Live AI providers | Google Gemini (primary by default) and Groq (optional fallback) |
| Structured output | Pydantic |
| Agent orchestration | LangGraph |
| Retrieval | Local knowledge base with feature-hashed lexical vectors |
| Code generation | Controlled, template-based generator |
| Verification | Validation, generated API tests and bounded debugging |
| Evaluation | Five curated offline benchmark application types |

## Key capabilities

- **Natural-language requirements:** an LLM-based Requirement Agent converts a user's description into a validated application specification.
- **Architecture planning:** generate a structured architecture using a live AI provider or a clearly identified deterministic offline planner.
- **RAG-assisted generation:** retrieve relevant technical guidance from the local knowledge base and apply supported generation policies.
- **Runnable CRUD projects:** generate a FastAPI + SQLite backend and an HTML/CSS/JavaScript frontend.
- **Run and verify:** validate generated files, start reviewed projects, run tests and inspect structured results.
- **Controlled debugging:** apply only explicitly supported, narrow repairs; report unknown failures for manual review.
- **Agentic orchestration:** coordinate workflow stages and inspect execution through LangGraph.
- **Evaluation and reporting:** run curated benchmark cases and export JSON, CSV and Markdown reports.
- **Provider visibility:** inspect provider, model and elapsed time for live AI responses; cached responses are identified separately.

## User interface

The Streamlit application organizes its functionality into seven workspaces:

1. **Overview** — project counts, provider readiness and guided quick-start actions.
2. **Build your app** — requirements, architecture and application generation.
3. **Run & verify** — validation, execution, tests and debugging.
4. **Knowledge & RAG** — knowledge-base indexing and retrieval inspection.
5. **Agentic workflow** — run and inspect LangGraph orchestration.
6. **Evaluation** — benchmark cases, reports, requirement comparisons and human review.
7. **Settings & AI** — configure providers, test connectivity, tune request budgets and clear the response cache.

The interface provides coordinated high-contrast light and dark palettes. Text, code blocks, the sidebar, dataframes, metrics, alerts and widgets follow the active Streamlit theme.

## Architecture and workflow

`Natural-language requirement → Requirement Agent → Validated ApplicationSpec → Architecture planning → RAG-assisted context retrieval → Template-based code generation → Validation → Execution and tests → Controlled debugging`

LangGraph coordinates the agentic stages and exposes workflow execution for inspection. Generated applications are kept under `workspaces/generated`.

### System architecture diagram

![CodeCraft system architecture](docs/SYSTEM_ARCHITECTURE_DIAGRAM.md)

For the detailed component explanation, workflow diagrams, data artifacts and trust boundaries, see [System Architecture](docs/SYSTEM_ARCHITECTURE.md) and the [standalone architecture diagram](docs/SYSTEM_ARCHITECTURE_DIAGRAM.md).

## AI providers and request limits

- **Gemini** is the default primary provider and uses the Google Gen AI Python SDK with Pydantic structured output.
- **Groq** can be configured as an optional live GenAI fallback.
- Provider order is configurable. The default is Gemini first, then Groq.
- The default total AI request deadline is **13 seconds**, with each provider attempt limited to **6 seconds**. The configurable total budget is capped at 15 seconds.
- A local response cache can reuse an identical validated request without making another API call. Its key includes the prompt, schema, system instruction, provider order and model names.
- The interface reports the provider, model and elapsed time for live responses and labels cached responses as cache results.

**Important:** the timeout is a request budget, not a guarantee that a remote provider will successfully respond within that time. Provider quotas, service availability, network conditions and account rate limits are external dependencies. If both providers are unavailable, the request stops within the configured budget and reports an error.

The AI request deadline does not cover the entire workflow. RAG retrieval, file generation, tests and process startup can take additional time.

### Configure Gemini and Groq

1. Create a Gemini API key at [Google AI Studio](https://aistudio.google.com/app/apikey).
2. Optionally create a Groq API key at [Groq Console](https://console.groq.com/keys).
3. Start CodeCraft and open **Settings & AI**.
4. Enter the keys in their password fields. Existing keys are not displayed; leave a field blank to retain its currently saved value.
5. Keep Gemini first and Groq as fallback, or change the order if you have verified a different provider for your demonstration.
6. Select **Save AI settings**. The keys are stored in the local `.env` file in the project folder.
7. Select **Test AI connection** to check the configured provider. Each live connection test consumes provider quota.

Model names can also be configured in the same screen. Confirm that the selected model is currently available to your provider account before a live demonstration.

**Never commit, upload or share your `.env` file or API keys.** The repository includes `.env.example` as a configuration reference.

## Installation and setup

### Requirements

- Windows
- Python 3.12
- Git
- API key for at least one supported live provider (Gemini or Groq) to use live LLM features

### 1. Clone the repository

```powershell
git clone https://github.com/AadiXLab/CodeCraft.git
cd CodeCraft
```

### 2. Create and install the environment

```powershell
py -3.12 -m venv .venv
& ".\\.venv\\Scripts\\python.exe" -m pip install -r requirements.txt
```

If Python 3.12 is not registered with the `py` launcher, create the environment with the path to your Python 3.12 executable.

### 3. Check the installation and run tests

```powershell
& ".\\.venv\\Scripts\\python.exe" -m pip check
& ".\\.venv\\Scripts\\python.exe" -m pytest -q
```

### 4. Launch CodeCraft

```powershell
& ".\\.venv\\Scripts\\python.exe" -m streamlit run streamlit_app.py
```

Alternatively, double-click `Start_CodeCraft.bat` in the project root. It launches Streamlit using the virtual-environment Python executable.

The application can be opened in the local browser at the address printed by Streamlit.

### Existing local installation

If updating an existing CodeCraft folder, stop Streamlit with `Ctrl+C` before replacing project files. Preserve your local `.env`, `.venv`, data, RAG index and generated applications. Do not overwrite local credentials with shared or example files.

## Typical usage

1. Open **Overview** and check provider readiness and saved-artifact status.
2. Go to **Build your app → Requirements** and enter a concise description of the application.
3. Run the Requirement Agent to produce a validated `ApplicationSpec`.
4. Generate the architecture using live AI or the clearly labelled deterministic offline planner.
5. Generate the application. RAG retrieves relevant guidance and applies supported policies to the template-based generator.
6. Validate and run the reviewed generated project.
7. Run the Testing Agent and inspect the structured results.
8. Run the Debugging Agent. Supported narrow repairs are applied and re-tested; unknown failures are reported for manual review.
9. Use **Agentic workflow** to coordinate and inspect the stages through LangGraph.
10. Open **Evaluation** to run benchmark cases and export reports.

## Evaluation

The repository includes five curated offline benchmark cases:

- Expense Tracker
- Library Management
- Student Management
- Inventory Management
- Quiz Application

The structured fixtures measure deterministic generation, RAG retrieval against expected sources, validation and generated API tests. These benchmark cases do **not**, by themselves, measure natural-language understanding accuracy. Human-review outcomes and debugging success should be reported only when they have actually been recorded and measured.

## Important implementation boundaries

CodeCraft distinguishes between live AI operations and deterministic local operations:

- Requirement analysis and the Gemini/Groq architecture path use real LLM calls with Pydantic validation.
- The offline architecture option is deterministic, rule-based output; it is not an LLM response.
- The code-generation engine is a controlled template-based generator. RAG context influences supported generated-code policies; it does not mean every generated source line is authored by an LLM.
- The current local RAG embedding baseline uses feature-hashed lexical vectors, not transformer-based semantic embeddings.
- Local execution is bounded and limited to reviewed CodeCraft-generated workspaces, but it is **not** a full Docker or operating-system sandbox.
- Generated applications are small CRUD baselines. Custom business rules, production authentication and advanced workflows may require further engineering.

## Documentation

| Document | Description |
|---|---|
| [System Architecture](docs/SYSTEM_ARCHITECTURE.md) | System design and workflow diagrams |
| [Interface Guide](docs/INTERFACE_GUIDE.md) | Workspace navigation, themes and interface guidance |
| [UI and AI Upgrade](docs/UI_AND_AI_UPGRADE.md) | Provider routing and latency behavior |
| [Faculty Presentation Script](docs/FACULTY_PRESENTATION_SCRIPT.md) | Spoken presentation script, demo sequence and likely questions |
| [Panel Demo Runbook](docs/PANEL_DEMO_RUNBOOK.md) | Pre-demo setup and quick checklist |
| [Project Report](docs/PROJECT_REPORT.md) | Academic project report draft |
| [Evaluation Protocol](docs/EVALUATION_PROTOCOL.md) | Metric definitions and evaluation methodology |
| [Viva Questions](docs/VIVA_QUESTIONS.md) | Viva preparation |
| [Presentation Outline](docs/PRESENTATION_OUTLINE.md) | Presentation slide outline |
| [Final Submission Checklist](docs/FINAL_SUBMISSION_CHECKLIST.md) | Submission-readiness checklist |

## Faculty demonstration

Suggested demonstration sequence:

1. In **Settings & AI**, confirm provider status and test the provider you have verified. Avoid repeated connection tests because each live test can consume provider quota.
2. In **Agentic workflow**, start from a new requirement and run the live Requirement Agent. Show the provider, model and latency in the execution trace.
3. Show the selected architecture mode, retrieved RAG context, generated application and test results.
4. In **Run & verify**, validate and start the reviewed generated app. Open the frontend and FastAPI Swagger `/docs`, then demonstrate a CRUD operation.
5. Show the five-case benchmark and explain exactly what its metrics measure.

Prepare a saved architecture and generated application as a fallback in case provider quotas or network availability affect the live demonstration. Clearly distinguish live LLM stages from deterministic local stages, and never display API keys.

---

**Repository:** [AadiXLab/CodeCraft](https://github.com/AadiXLab/CodeCraft)

## Application screenshots

The following screenshots show the main CodeCraft interface and its core workflow.

### Overview dashboard
![CodeCraft overview dashboard](docs/screenshots/overview.png)

### Build an application
![CodeCraft application builder](docs/screenshots/build-app.png)

### Architecture planning
![CodeCraft architecture planning](docs/screenshots/architecture.png)

### Agentic workflow
![CodeCraft agentic workflow](docs/screenshots/agentic-workflow.png)

### Knowledge base and RAG
![CodeCraft RAG knowledge base](docs/screenshots/rag-knowledge-base.png)

### Generated application
![Generated application preview](docs/screenshots/generated-app.png)

### Testing results
![CodeCraft testing results](docs/screenshots/testing-results.png)

### Evaluation dashboard
![CodeCraft evaluation dashboard](docs/screenshots/evaluation.png)

### AI provider settings
![CodeCraft AI settings](docs/screenshots/ai-settings.png)
