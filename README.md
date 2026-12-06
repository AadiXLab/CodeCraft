# CodeCraft — Agentic GenAI Application Builder

CodeCraft turns a user's natural-language description of a small CRUD application into a validated, runnable FastAPI + SQLite + HTML/CSS/JavaScript project. It combines live LLM-based requirement analysis, structured architecture planning, local RAG, template-based code generation, execution checks, testing, controlled debugging and LangGraph orchestration.

## User-friendly interface

The refreshed Streamlit interface groups related tasks into seven workspaces:

1. **Overview** — project counts, provider readiness and guided quick-start actions.
2. **Build your app** — requirements, architecture and application generation.
3. **Run & verify** — validation, execution, tests and debugging.
4. **Knowledge & RAG** — knowledge-base indexing and retrieval inspection.
5. **Agentic workflow** — run and inspect LangGraph orchestration.
6. **Evaluation** — benchmark cases, reports, requirement comparisons and human review.
7. **Settings & AI** — configure providers, test connectivity, tune request budgets and clear response cache.

The interface now uses paired high-contrast light and dark palettes. Text, code blocks, sidebar, dataframes, metrics, alerts and widgets follow the active Streamlit theme instead of a hard-coded light/dark CSS mix. The Overview page and guided step navigation make the typical build path easier to follow.

## AI provider reliability

- **Gemini is the default primary provider.** It uses the Google Gen AI Python SDK and Pydantic structured output.
- **Groq is an optional live GenAI fallback.** Add a Groq API key in Settings & AI to keep live LLM features usable when Gemini is quota-limited, overloaded or times out.
- **Provider order** is configurable. The default is Gemini first, then Groq.
- **Bounded latency:** default total AI request deadline is 13 seconds; each provider attempt is limited to 6 seconds. There are no stacked retry loops. The maximum total budget is capped at 15 seconds in Settings.
- **Local response cache:** an identical validated request can reuse a previous response without an API call. The cache key includes the prompt, schema, system instruction, provider order and model names. Settings provides a cache-clear action.
- The UI reports the provider, model and elapsed time for live responses, and labels cached responses as cache results.

A 10–15 second timeout is a **request budget, not a guarantee of successful remote inference**. Provider quota, availability, network conditions and account rate limits remain external. If both providers are unavailable, CodeCraft stops within the configured budget and presents an error instead of waiting for several minutes.

The full workflow (RAG, file generation, tests and process startup) is not included in the AI request deadline and may take longer.

## Configure Gemini and Groq

1. Create or copy a Gemini key at <https://aistudio.google.com/app/apikey>.
2. Create an optional Groq key at <https://console.groq.com/keys>.
3. Start CodeCraft and open **Settings & AI**.
4. Paste the keys into their password fields. Existing keys are not shown in the UI; leave a field blank to keep its currently saved key.
5. Keep the normal default as **Gemini first, Groq fallback**, or choose **Groq first, Gemini fallback** for the panel if Groq is the provider you have verified and Gemini quota is exhausted.
6. Click **Save AI settings**. The keys are written to the local `.env` in the CodeCraft project folder. Do not commit or share `.env`.
7. Click **Test AI connection** once. The result identifies the provider and latency. Each live connection test consumes provider quota.

Default models are configurable in the same screen. The current default Groq model is `openai/gpt-oss-20b`; verify model availability in your Groq account/model catalog before a live presentation.

## Windows installation and update

Use Python 3.12. The user's Windows Application Control policy may block `pip.exe`, `streamlit.exe` and PowerShell activation scripts. Therefore these instructions invoke the virtual-environment Python directly and do not require activation.

If updating an existing CodeCraft folder, stop Streamlit with `Ctrl+C`, extract the provided update ZIP, then merge the included `CodeCraft_Phase10` folder into the existing `CodeCraft_Phase1` folder using Robocopy. **Preserve the existing `.env`, `.venv`, `data/`, RAG index and generated applications.**

```powershell
cd "$HOME\Desktop\CodeCraft_Phase1"
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
& ".\.venv\Scripts\python.exe" -m pip check
& ".\.venv\Scripts\python.exe" -m pytest -q
& ".\.venv\Scripts\python.exe" -m streamlit run streamlit_app.py
```

Alternatively, double-click `Start_CodeCraft.bat` in the project root. It launches Streamlit using `.venv\Scripts\python.exe`; no PowerShell activation is necessary.

## Core workflow

1. Open **Overview** and check the provider and saved-artifact status.
2. Enter a short natural-language application description in **Build your app → 1 · Requirements**.
2. Run the Requirement Agent. The LLM returns a validated `ApplicationSpec`.
3. Generate architecture. Choose live AI or the clearly labelled deterministic offline planner.
4. Generate the application. RAG retrieves relevant technical guidance and applies the supported generation policies to the template-based code generator.
5. Validate and run the reviewed generated project under `workspaces/generated`.
6. Run the Testing Agent and inspect structured results.
7. Run the Debugging Agent. It applies only explicitly supported, narrow repairs and re-tests; unknown failures are diagnosed for manual review.
8. Run the Agentic workflow to coordinate stages through LangGraph.
9. Evaluate one or more benchmark application types and export JSON, CSV and Markdown reports.

## GenAI honesty and system boundaries

- Requirement analysis and the Gemini/Groq architecture path are real LLM calls with Pydantic validation.
- The offline architecture option is deterministic rule-based output, not an LLM response.
- The code-generation engine is a controlled template-based generator. RAG context affects supported generated-code policies; it does not mean every source line is authored by an LLM.
- The current local RAG embedding baseline is feature-hashed lexical vectors, not transformer-based semantic embeddings.
- Local execution is bounded and limited to reviewed CodeCraft-generated workspaces, but it is not a full Docker or operating-system sandbox.
- Generated applications are small CRUD baselines. Custom business rules, production authentication and advanced workflows may need additional implementation.

## Faculty presentation script

See [`docs/FACULTY_PRESENTATION_SCRIPT.md`](docs/FACULTY_PRESENTATION_SCRIPT.md) for the complete spoken script, exact screen sequence, demo prompts, backup plan, likely faculty questions and a presentation-day checklist. See [`docs/INTERFACE_GUIDE.md`](docs/INTERFACE_GUIDE.md) for theme switching and workspace navigation. The shorter [`docs/PANEL_DEMO_RUNBOOK.md`](docs/PANEL_DEMO_RUNBOOK.md) remains a pre-demo quick checklist.

Recommended live path:

1. In **Settings & AI**, confirm provider status, set Groq first for this demo if it is the verified working provider, and keep the 13-second request budget. Test connectivity once.
2. In **Agentic workflow**, choose **Start from a new requirement**, enter a new prompt and run the live Requirement Agent through the graph. Show the provider/model/latency in the execution trace.
3. Show the architecture mode, retrieved RAG sources/policies, generated application and test results.
4. In **Run & verify**, validate and start the generated app, open the frontend and Swagger `/docs`, and demonstrate one CRUD action.
5. Show the saved five-case benchmark and explain which metrics are measured versus not measured.

Prepare a saved architecture and generated application before the panel as a fallback if both live providers are quota-limited or the network fails. Be transparent about which stage was live LLM and which stage used a local deterministic path. Never show API keys.

## Evaluation

The five curated offline benchmark cases are Expense Tracker, Library Management, Student Management, Inventory Management and Quiz Application. Report only results reproduced on the machine or from its saved report. The benchmark's structured fixtures measure deterministic generation, RAG retrieval against expected sources, validation and generated API tests; they do not by themselves measure natural-language understanding accuracy. Human review and debugging success are reported only when actually recorded/measured.

## Main documentation

- [`docs/UI_AND_AI_UPGRADE.md`](docs/UI_AND_AI_UPGRADE.md) — provider routing and latency contract.
- [`docs/INTERFACE_GUIDE.md`](docs/INTERFACE_GUIDE.md) — new theme, navigation and accessibility guide.
- [`docs/FACULTY_PRESENTATION_SCRIPT.md`](docs/FACULTY_PRESENTATION_SCRIPT.md) — complete faculty presentation script and click-by-click demo.
- [`docs/PANEL_DEMO_RUNBOOK.md`](docs/PANEL_DEMO_RUNBOOK.md) — setup quick checklist.
- [`docs/PROJECT_REPORT.md`](docs/PROJECT_REPORT.md) — academic report draft.
- [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md) — architecture and workflow diagrams.
- [`docs/EVALUATION_PROTOCOL.md`](docs/EVALUATION_PROTOCOL.md) — metric definitions and methodology.
- [`docs/VIVA_QUESTIONS.md`](docs/VIVA_QUESTIONS.md) — viva preparation.
- [`docs/PRESENTATION_OUTLINE.md`](docs/PRESENTATION_OUTLINE.md) — 12-slide outline.
- [`docs/FINAL_SUBMISSION_CHECKLIST.md`](docs/FINAL_SUBMISSION_CHECKLIST.md) — submission checklist.
