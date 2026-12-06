# CodeCraft Panel Demo — Quick Runbook

Use [`FACULTY_PRESENTATION_SCRIPT.md`](FACULTY_PRESENTATION_SCRIPT.md) for the complete 7–9 minute spoken script, exact screens, demonstration prompt, fallback plan and faculty Q&A.

## Before the panel

1. Run `Start_CodeCraft.bat` or launch Streamlit using the project virtual environment.
2. In the Streamlit menu (`⋮`), select **Settings → Theme → System**. Use Light/Dark if the projector makes one mode more readable.
3. In **Settings & AI**, confirm Groq is configured. For this panel, select **Groq first, Gemini fallback** if Groq is the verified provider and Gemini quota is exhausted. Keep the total AI budget at 13 seconds.
4. Test AI connectivity once. Do not show the key fields or `.env` file.
5. Confirm the local RAG index has chunks. Re-index only if it is empty or documents changed.
6. Keep one saved architecture and one previously generated application as a fallback.
7. Use a fresh natural-language prompt so the local response cache does not mask the live LLM call.

## Recommended screen sequence

1. **Overview** — orient the panel and show project readiness.
2. **Settings & AI** — show provider/model status and request budget, never API keys.
3. **Agentic workflow** — choose **Start from a new requirement**, enter a new request and run. The graph executes a live Requirement Agent, offline architecture planning, RAG, generation, testing and conditional debugging.
4. **Run & verify** — validate the new project, start it on localhost and demonstrate one CRUD action plus Swagger `/docs`.
5. **Evaluation** — show the latest actual benchmark report and explain measurement limitations.

## Important presentation honesty

- A response labelled `cache` is not a fresh live inference.
- The offline architecture planner is deterministic, not an LLM response.
- The current generator renders reviewed templates; do not claim every line is authored by the LLM.
- RAG uses feature-hashed lexical vectors and cosine similarity, not transformer-based semantic embeddings.
- Local process execution has path/manifest/timeout controls but is not a full OS or Docker sandbox.
- Report the latest local benchmark outputs, not development-container results or fabricated human ratings.
