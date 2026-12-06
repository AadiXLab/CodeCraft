# CodeCraft — Faculty Presentation and Live Demonstration Script

**Recommended duration:** 7–9 minutes  
**Project:** CodeCraft — An Agentic GenAI System for Automated Software Development from Natural Language Requirements  
**Presentation mode:** Live Requirement Agent + saved/local workflow stages + one running generated application

This script is written for the current CodeCraft interface. Use only features and results that are visible in your current local run. Do not describe an offline result as a live LLM response, or the template generator as unrestricted AI-written code.

---

## A. Prepare the computer before the panel

Complete these checks 10–15 minutes before your slot.

### 1. Start CodeCraft

Open PowerShell and run:

```powershell
cd "$HOME\Desktop\CodeCraft_Phase1"
& ".\.venv\Scripts\python.exe" -m streamlit run streamlit_app.py
```

Open `http://localhost:8501`.

If the Windows Application Control policy blocks the `streamlit.exe` launcher or PowerShell activation, keep using the `python.exe -m streamlit` command above. Do not change the computer's security policy for the presentation.

### 2. Set the interface theme

In the Streamlit menu at the top-right (`⋮`), choose **Settings → Theme → System**. This lets the interface follow the computer/browser appearance. If the projector makes that mode hard to read, select **Light** or **Dark** from the same menu. The project includes paired palettes for both modes.

Use browser zoom around 90–100%. Collapse the sidebar during dense tables or code views if needed.

### 3. Prepare the AI provider

1. Open **Settings & AI**.
2. Confirm **Groq** is configured. The presenter has previously verified that Groq works on the demo account.
3. For this presentation, set provider order to **Groq first, Gemini fallback** so the working provider is tried first. Keep the total request budget at 13 seconds and the per-provider timeout at 6 seconds.
4. Click **Save AI settings** if you changed the order.
5. Click **Test AI connection** once. Record the provider and response time displayed.
6. Never show the password fields or `.env` file to the panel.

If you want to prove a fresh LLM call, use a new prompt. An identical request may be served from the local response cache. Clear the local AI cache in Settings & AI before the presentation only if you understand that this deletes cached responses (not saved specifications or projects).

### 4. Prepare local artifacts

- In **Knowledge & RAG**, confirm the local knowledge base is already indexed. Re-index only if its chunk count is zero or documents changed.
- Keep at least one saved architecture available.
- Keep one previously generated application that has passed validation and API tests. This is the fallback if the network or both providers fail.
- If possible, run the five-application benchmark once before the panel and leave its report saved in **Evaluation**. Do not spend presentation time running all five cases from scratch.
- Close Notepad or terminals that might reveal `.env`, API keys or other secrets.

---

## B. Exact 7–9 minute demonstration sequence

### 0:00–0:40 — Introduce the project

**Open:** `Overview`.

**Say:**

> Good morning respected faculty members. My project is CodeCraft, an Agentic Generative AI System for Automated Software Development from Natural Language Requirements.
>
> The problem I am addressing is that even a small software application requires several separate tasks: understanding requirements, planning the architecture, designing the database, writing the frontend and backend, and then testing and debugging the result.
>
> CodeCraft brings these stages into one guided workflow. A user describes a small application in normal language, and the system produces a structured specification, an architecture plan, a runnable project, and validation and testing reports.

**Show:** The Overview metrics and the guided path: Describe → Design & Generate → Verify.

**Say:**

> I have intentionally limited the MVP to small CRUD-style web applications. This makes the system practical to build, inspect and evaluate as an individual academic project.

### 0:40–1:20 — Confirm the live AI provider

**Open:** `Settings & AI`.

**Show:** Provider names, model names, provider order and request budget. Do not expose either API key.

**Say:**

> CodeCraft supports Gemini as a primary model and Groq as a configurable alternative. The provider response is validated against a Pydantic schema before the result is accepted. I have configured Groq first for this demonstration because it is the provider I have already verified on this machine.
>
> The configured 13-second budget applies to an individual model request. It is not a guarantee that the remote service will always respond successfully, and it does not include the later local code generation and testing stages.

Do not repeatedly press the connection test. It makes a live provider request.

### 1:20–2:20 — Demonstrate real GenAI requirement understanding

**Open:** `Build your app` → **1 · Requirements**.

Enter a new prompt such as:

```text
Create a university club and event directory. An administrator can create, edit, search and delete events. Each event has a title, category, date, venue and description. Store venues with a name, building and capacity. Show a dashboard with the number of events and venues. Use SQLite and a simple web interface.
```

Click **Run Requirement Agent**.

**Show:** The returned application name, purpose, user roles, features, functional requirements, entities, fields and acceptance criteria. Point to the provider/model/elapsed-time success message.

**Say:**

> This is the live Generative AI stage. The model is interpreting the natural-language prompt and extracting a structured application specification. The result is not accepted as arbitrary text. CodeCraft validates it using Pydantic, and then saves it as JSON so later stages can reuse it without repeating the same model request.
>
> This separation is useful because the Requirement Agent's output becomes a stable contract for the rest of the development pipeline.

**Important:** If the UI reports `cache`, say it is a cached response, not a fresh live inference. Use a new prompt or clear cache if the panel specifically needs to see a live provider call.

### 2:20–3:00 — Show architecture and database planning

**Open:** `Build your app` → **2 · Architecture**.

Select the latest requirement specification.

For a reliable, quota-conscious demo, choose **Offline rule-based fallback (no API call)** and click **Generate Architecture**. If the AI provider is responding well and time allows, you may instead select **Gemini (AI generation)**; the provider result will be labelled in the interface.

**Say when using offline mode:**

> For this run I am using the offline architecture planner. This stage is deterministic and is not being presented as a second LLM response. It converts the validated requirement specification into a baseline frontend plan, backend endpoints and relational database design. I use this option to avoid an unnecessary second cloud request during the demo.

**Show:** Pages, API endpoints, database tables, columns, relationships and generated SQLite DDL.

### 3:00–3:40 — Demonstrate RAG retrieval

**Open:** `Knowledge & RAG`.

Enter a query such as:

```text
FastAPI CRUD routes, SQLite foreign keys, searchable columns and safe SQL
```

Click **Search Knowledge Base**.

**Show:** Retrieved document titles, source filenames, similarity scores and recognized policy IDs.

**Say:**

> CodeCraft includes a local Retrieval-Augmented Generation pipeline. It loads technical guidance, splits the documents into chunks, creates feature-hashed vectors, stores them in a local SQLite vector store and retrieves the most relevant chunks for a generation request.
>
> The retrieved context is passed to the code generator. For example, recognized policies can influence the POST response status or SQLite search indexing.

**Be precise:** The current embedder is a lightweight feature-hashed lexical vector baseline with cosine similarity. It is not a transformer-based semantic embedding model. Do not call it a Sentence Transformer or claim deep semantic understanding.

### 3:40–5:10 — Run the complete LangGraph workflow

**Open:** `Agentic workflow`.

Choose **Start from a new requirement (Gemini required for Requirement Agent)**. Enter the same new event-directory prompt (or a short, clear variation) and click **Run Complete Agentic Workflow**.

The workflow path uses the live Requirement Agent, then the configured offline architecture path, local RAG, template-based code generation and the Testing Agent. It only enters Debugging when a test failure and the bounded repair conditions allow it.

**Say while it runs:**

> This is the orchestration layer. LangGraph manages a shared workflow state and routes execution between the specialized nodes. The graph can start from a new natural-language requirement, a saved specification or an existing architecture.
>
> In this run, the Requirement Agent performs the live LLM interpretation. The architecture baseline is deterministic, RAG retrieves local technical guidance, the generator creates the application files, and the Testing Agent validates the generated project.

**Show:** The Agent Execution Trace. Point out the requirement event's provider/model/elapsed time, architecture mode, code-generation event, RAG sources and testing result.

**If tests pass:**

> Since the tests passed, the conditional edge routes directly to finalization. The Debugging Agent is correctly skipped. A debugging system should not modify code that is already passing its checks.

**If tests fail:**

> The graph can route the failure to the Debugging Agent. The current automatic repair catalogue is deliberately narrow; unknown failures are diagnosed for manual review rather than rewritten blindly. A verified repair is sent back to testing.

### 5:10–6:20 — Open the generated application

**Open:** `Run & verify` → **1 · Validate & Run**.

Select the newly generated application. Click **Validate & Run API Tests**.

Show the validation report, including manifest/file integrity, Python syntax, runtime configuration, SQLite schema and generated API tests. When validation passes, click **Run Application on Localhost**.

Open the application link shown by CodeCraft. Demonstrate one simple supported CRUD operation: add a record and show it in the list/table. If time allows, open the generated FastAPI `/docs` page to show the API routes.

**Say:**

> CodeCraft does not stop after writing files. It checks file integrity, validates the Python source and database schema, executes the generated API test suite and only then enables the managed local run option.
>
> The generated application uses a controlled FastAPI, SQLite and HTML/CSS/JavaScript template. It is a runnable academic MVP, not an unrestricted production software generator.

### 6:20–7:10 — Show testing, debugging and evaluation evidence

**Open:** `Run & verify` → **2 · Testing Agent** and then **3 · Debugging Agent**, or show the saved reports from the completed workflow.

Then open **Evaluation** and show the latest saved five-case benchmark.

**Say:**

> The Testing Agent records individual test outcomes and table coverage. The Debugging Agent records diagnoses, approved repairs, backups and re-test results. If the initial tests pass, zero repair attempts is the correct outcome.
>
> The evaluation workspace runs curated cases for Expense Tracker, Library Management, Student Management, Inventory Management and Quiz Application. It reports generation success, API test pass rate, expected-source recall and execution time. Requirement understanding accuracy and human usability scores are separate measurements and are not inferred from the offline fixtures.

Use the latest local report only. Do not assume an earlier benchmark result is still the current result if the code or environment has changed.

### 7:10–7:30 — Close

**Say:**

> To conclude, CodeCraft demonstrates how a live LLM, structured specifications, RAG, specialized agents, template-based code generation, automated testing and conditional debugging can be combined into an inspectable software-development workflow.
>
> The current scope is deliberately limited to small CRUD applications. The future improvements include stronger semantic embeddings, broader repair patterns, deeper domain-specific workflows and container-based execution isolation. Thank you. I am happy to answer questions.

---

## C. Backup plan if a live AI provider fails

If both Gemini and Groq are unavailable, do not pretend an offline result came from an LLM.

1. State clearly: “The live provider is currently unavailable, so I will use a previously saved validated specification for the remainder of the demonstration.”
2. Open **Agentic workflow** and choose **Use saved architecture (recommended — no Gemini call)**.
3. Run the local RAG, code generation, Testing Agent and conditional Debugging stages.
4. Open **Run & verify** and demonstrate the previously generated application.
5. Show a saved real Requirement Agent result from an earlier live run if you have one. Label it as a previously saved LLM response.

This fallback still demonstrates local generation, RAG, execution, testing and graph orchestration. It does not prove a fresh LLM request during that presentation.

---

## D. Likely faculty questions and suggested answers

### 1. What makes CodeCraft an Agentic AI system?

The system has specialized stages with defined responsibilities, shared typed state and conditional routing. LangGraph controls nodes and edges. A passing Testing Agent result bypasses debugging; a failure can route to the bounded Debugging Agent and, after an approved repair, back to testing.

### 2. What is the role of the LLM?

The live LLM interprets natural-language software requirements and produces structured outputs that are validated using Pydantic. The architecture stage can also use a live model. The generator itself uses reviewed templates driven by the validated architecture; it is not an unrestricted LLM code writer.

### 3. What is RAG, and how does CodeCraft use it?

RAG retrieves relevant technical material at generation time and passes the retrieved text/policies to the generator. CodeCraft loads local Markdown documents, chunks them, creates feature-hashed lexical vectors, stores them in SQLite and ranks them by cosine similarity.

### 4. Are you using transformer embeddings?

No. The current MVP uses a lightweight 384-dimensional feature-hashed lexical vector baseline. It is offline, fast and easy to reproduce, but it is not equivalent to transformer-based semantic embeddings. Replacing it with a Sentence Transformer is future work.

### 5. How do you validate generated code?

The preflight validator checks the generation manifest, file paths and hashes, required files, Python syntax, runtime configuration and SQLite DDL. The Testing Agent then executes the generated API test suite in a bounded subprocess.

### 6. What happens when a test fails?

The Testing Agent records failure details. The Debugging Agent maps known issues to an allow-listed repair. It backs up the file, validates the changed project and runs the tests again. Unknown failures are diagnosed but not automatically rewritten.

### 7. Does CodeCraft generate any type of software?

No. It intentionally targets small CRUD-style web applications that fit the supported FastAPI, SQLite and HTML/CSS/JavaScript templates. Complex workflows and production-scale applications are outside the current scope.

### 8. Is execution completely secure?

No. CodeCraft restricts execution to reviewed template-generated projects in its workspace, checks paths and file integrity, uses a fixed local server command and applies timeouts. It is controlled local execution, not a full Docker or operating-system sandbox.

### 9. What if Gemini quota is exhausted?

The provider layer can try Groq as a configured alternative. If both providers fail, saved specifications and deterministic offline architecture planning allow local RAG, code generation and testing to continue. The interface labels which stages were live LLM calls and which were local.

### 10. How did you evaluate the system?

The offline benchmark includes five curated application types and measures generation success, end-to-end success, API test pass rate, expected-source recall@k and runtime. Requirement extraction accuracy requires comparing an actual LLM output against a reference specification. Human usability scores require an actual reviewer.

---

## E. Final checklist for the day

- [ ] CodeCraft opens from the project virtual environment.
- [ ] Theme is set to System, or to the mode that reads best on the projector.
- [ ] Groq is configured and tested once.
- [ ] The Requirement Agent cache will not hide the fresh demo call.
- [ ] RAG has indexed documents.
- [ ] One saved architecture and one previously generated application are ready.
- [ ] A current benchmark report is available.
- [ ] Browser zoom is readable on the projector.
- [ ] `.env` and API key fields are never shown.
- [ ] Every benchmark figure shown is from a real saved report.
