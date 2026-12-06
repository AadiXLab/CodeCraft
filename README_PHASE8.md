# CodeCraft Phase 8 — Controlled Debugging Agent

Phase 8 adds an offline, rule-based Debugging Agent to the Phase 1–7 project.

## What it does

1. Runs a fresh Phase 7 Testing Agent report (or accepts a report for the same generated project).
2. Blocks all mutation if generated-project preflight/integrity checks fail.
3. Diagnoses common failures such as SQLite schema errors, missing Python modules, syntax errors, test timeouts, and unknown API failures.
4. Applies one narrowly allow-listed repair when a generated POST route is hard-coded to HTTP 200 while the validated `application_config.json` and saved RAG policy require HTTP 201.
5. Backs up the original file outside the generated project, updates the corresponding SHA-256 in `.codecraft-manifest.json`, validates again, and reruns tests.
6. Rolls the file back if the post-repair preflight validation fails.
7. Saves a structured Pydantic debugging report under `data/debugging/reports/`.

The repair agent does not call Gemini, execute shell commands, install dependencies, evaluate generated code, or rewrite arbitrary Python source. Unknown failures are diagnosed for manual review. The agent is a controlled rule-based debugging component, not a general autonomous code-repair system.

## Windows update

Stop Streamlit with `Ctrl+C`, extract `CodeCraft_Phase8_Update.zip`, then merge:

```powershell
Expand-Archive -LiteralPath "$HOME\Downloads\CodeCraft_Phase8_Update.zip" `
  -DestinationPath "$HOME\Desktop\CodeCraft_Phase8_Update" -Force

robocopy "$HOME\Desktop\CodeCraft_Phase8_Update\CodeCraft_Phase8" `
  "$HOME\Desktop\CodeCraft_Phase1" /E
```

Your `.env`, `.venv`, and existing generated projects are not deleted by this merge.

Run checks and start CodeCraft:

```powershell
cd "$HOME\Desktop\CodeCraft_Phase1"
& ".\.venv\Scripts\python.exe" -m pip check
& ".\.venv\Scripts\python.exe" -m pytest -q
& ".\.venv\Scripts\python.exe" -m streamlit run streamlit_app.py
```

Expected development test result: `70 passed`.

## Use the new tab

Open `http://localhost:8501` and choose **7. Debugging Agent**. Select a generated project and click **Run Debugging Agent**.

- If tests pass, the report will say `NO ACTION REQUIRED`.
- If the known HTTP 201 policy mismatch is detected, the agent backs up and repairs `backend/main.py`, then reruns the full tests.
- If a project fails integrity preflight or the issue is not in the allow-list, the agent blocks mutation or provides diagnosis without editing files.

Reports are saved to `data/debugging/reports/`; backups are saved to `data/debugging/backups/`.

## Tests

The Phase 8 offline suite includes tests for passing projects, the known repair path, rollback/manifest safety, unknown failure diagnosis and cross-project report rejection. Full local suite: **70 passed**.
