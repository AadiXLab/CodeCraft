# CodeCraft UI and AI Reliability Upgrade

## What changed

- Replaced the crowded nine-tab layout with seven task-oriented workspaces: **Overview**, **Build your app**, **Run & verify**, **Knowledge & RAG**, **Agentic workflow**, **Evaluation**, and **Settings & AI**.
- Added a guided Overview page with project counts, provider readiness and quick navigation buttons.
- Added paired, high-contrast light and dark palettes in `.streamlit/config.toml`. Text and surfaces inherit Streamlit's theme instead of forcing conflicting CSS colors. Users can choose System, Light or Dark from the Streamlit app menu.
- Added guided step progress for Build your app and Run & verify, plus clearer labels and accessible focus outlines.
- Added a provider configuration screen. API keys are entered as password fields and saved only to the local project `.env` file. Existing keys are not displayed back into the UI.
- Added Gemini-first routing with optional Groq fallback. Groq uses an OpenAI-compatible chat-completions client, while the Gemini path uses the Google Gen AI SDK.
- Added per-provider timeouts, a total request deadline, no stacked automatic retry loops, and local caching of validated structured responses.
- Added provider and latency metadata to successful LLM operations. Cached responses are labelled as cache results rather than live model responses.
- Added `Start_CodeCraft.bat` so Windows users can start Streamlit through the virtual-environment Python executable without activating a PowerShell script.

## Recommended AI configuration

1. Keep the Gemini API key as the primary provider if available.
2. Create a Groq API key at <https://console.groq.com/keys> and add it in **Settings & AI** as the backup provider.
3. Keep provider order set to `Gemini first, Groq fallback`.
4. Keep the total request budget at 13 seconds and each provider budget at 6 seconds to allow a short failover within the total deadline.
5. Use the model names shown in the Settings screen and confirm them against the provider's current model catalog before a panel demonstration.
6. Click **Test AI connection** once before the demo. It makes a live request, so do not repeatedly press it.

## Latency contract

The configured 13-second deadline is a **maximum budget for a structured AI provider request**, not a guarantee that a remote provider will return a valid response. CodeCraft times out each provider and fails over to the next configured provider when time remains. If all providers are quota-limited, unavailable, or slow, the request fails with a useful message within the configured deadline.

The complete workflow also includes local RAG retrieval, file generation, validation, pytest, process startup and health checks. Those stages are not part of the 13-second AI request deadline and may take longer. Benchmark them separately on the actual demo laptop.

## Keep the GenAI contribution visible

For the panel, demonstrate a **fresh, live Requirement Agent call** and show which provider produced the result. A repeat of an identical prompt may be served from local cache; use a new concise prompt or clear the cache before a live demonstration. If Gemini is out of quota and Groq responds, the provider metadata should say Groq. Do not describe an offline rule-based architecture plan as an LLM response.

The architecture/code generation remains a controlled CRUD MVP with deterministic templates and RAG-derived generation policies. The GenAI contribution includes natural-language requirement understanding and AI-generated structured plans. Avoid claiming that every generated line of code is authored by an LLM.

## Theme and accessibility

CodeCraft now includes `[theme.light]` and `[theme.dark]` palettes plus corresponding sidebar palettes in `.streamlit/config.toml`. Use the Streamlit app menu (`⋮` → Settings → Theme → System) to follow the computer/browser appearance, or choose Light/Dark manually. Text/surface colors were selected with high contrast; the hero banner is the one intentionally fixed dark panel and uses light text in both modes. See `INTERFACE_GUIDE.md`.

## Windows quick start

```powershell
cd "$HOME\Desktop\CodeCraft_Phase1"
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
& ".\.venv\Scripts\python.exe" -m pip check
& ".\.venv\Scripts\python.exe" -m pytest -q
& ".\.venv\Scripts\python.exe" -m streamlit run streamlit_app.py
```

Alternatively, double-click `Start_CodeCraft.bat` from the project root. The batch file runs the virtual-environment Python and does not require PowerShell activation.

## Panel sequence (5–7 minutes)

1. **Problem and input (30 sec):** state that CodeCraft builds bounded CRUD web apps from natural-language requirements.
2. **Live GenAI (60 sec):** in **Build your app → Requirements**, submit a new concise requirement. Show the provider name, model and elapsed request time. This is the key proof that a real LLM is integrated.
3. **Architecture + RAG (60 sec):** show the generated application specification, architecture choice, and top retrieved documentation chunks/policies.
4. **Generated app (90 sec):** select the architecture, generate files, then show the preview/running app and Swagger API docs.
5. **Testing/debugging (60 sec):** show the test report and debugging report. Explain that zero repair attempts is correct when all tests pass.
6. **LangGraph + evaluation (60 sec):** show the workflow trace and five-case benchmark results with stated limitations.

## Before the panel

- Configure both Gemini and Groq keys locally.
- Test connectivity once and record the responding provider and latency.
- Warm local RAG index and ensure one saved architecture exists.
- Pre-generate a fallback application and retain its ZIP/report in case provider quotas or network fail during the live demo.
- Never show `.env`, API keys, or account tokens on screen.
- Re-run benchmarks locally and report actual laptop results, not development-container results.
