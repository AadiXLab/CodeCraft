# Final Submission Checklist

## Working system
- [ ] CodeCraft runs on the target Windows/Python environment.
- [ ] Gemini API key is stored in `.env` and is not committed.
- [ ] Offline architecture path runs without Gemini quota.
- [ ] RAG index can be rebuilt from `knowledge_base/`.
- [ ] Generated app passes preflight validation and API tests.
- [ ] LangGraph saved-architecture workflow completes.
- [ ] All unit/integration tests pass on the final machine.

## Evaluation evidence
- [ ] Run all five offline benchmark cases.
- [ ] Save JSON, CSV and Markdown benchmark reports.
- [ ] Record operating system, Python version and dependency versions.
- [ ] Compare an actual Requirement Agent output to a curated gold specification when Gemini is available.
- [ ] Obtain human review scores from an evaluator/user; do not fabricate scores.
- [ ] Include failed/partial cases and limitations, not only successful runs.

## Academic documentation
- [ ] Update `PROJECT_REPORT.md` with actual local benchmark results.
- [ ] Review system and workflow diagrams.
- [ ] Add final screenshots of implemented application screens.
- [ ] Prepare presentation from `PRESENTATION_OUTLINE.md`.
- [ ] Revise `VIVA_QUESTIONS.md` based on implemented code and faculty feedback.
- [ ] Include README and reproducible installation/run instructions.

## Repository hygiene
- [ ] `.env` is excluded from Git.
- [ ] `.venv`, caches and temporary generated data are excluded from Git.
- [ ] Commit source code, knowledge-base documents, benchmark definitions and tests.
- [ ] Decide which generated benchmark reports and sample applications belong in the final submission archive.
