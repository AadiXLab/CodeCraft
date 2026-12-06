# CodeCraft Interface Guide

## Theme and text visibility

CodeCraft now includes paired light and dark theme palettes in `.streamlit/config.toml`. The application avoids forcing white or dark text on the main workspace and sidebar; Streamlit applies the selected theme's text, surface, link, code and dataframe colors.

To follow the computer's appearance:

1. Start CodeCraft.
2. Open the Streamlit app menu (`⋮`) at the top-right.
3. Choose **Settings → Theme → System**.
4. Choose **Light** or **Dark** in the same menu if you prefer a fixed appearance.

The custom light and dark palettes use high-contrast text on both the main and secondary surfaces. The hero banner is a deliberate dark accent panel with light text in both modes.

## Main navigation

- **Overview:** project counts, provider readiness and quick navigation.
- **Build your app:** three guided steps — Requirements, Architecture, Generate.
- **Run & verify:** Validate & Run, Testing Agent, Debugging Agent.
- **Knowledge & RAG:** index the local knowledge base and inspect retrieved chunks and policies.
- **Agentic workflow:** run the LangGraph pipeline and inspect its execution trace/state.
- **Evaluation:** run the five-case benchmark, compare requirement output and record human reviews.
- **Settings & AI:** configure Gemini/Groq, provider order, model names, API request budget and local response cache.

## Recommended first-time flow

1. Open **Settings & AI**, confirm that Groq is configured, and click **Test AI connection** once.
2. Open **Overview** and confirm that saved specifications and architecture plans are visible.
3. Open **Build your app → Requirements** and run the Requirement Agent with a new natural-language request.
4. Open **Build your app → Architecture** and choose Gemini AI or the clearly labelled offline rule-based planner.
5. Open **Knowledge & RAG** to inspect documentation retrieval.
6. Open **Build your app → Generate** to produce the project ZIP.
7. Use **Run & verify** to validate, test and start the generated app.
8. Use **Agentic workflow** to execute the coordinated pipeline.
9. Use **Evaluation** for benchmarks and academic evidence.

## Accessibility and readability tips

- Keep the app in **System** theme unless the projector washes out one mode; then select Light or Dark manually.
- Use browser zoom between 90% and 100% for a projected screen.
- Expand the sidebar only when showing navigation/provider status; collapse it during tables or code output if the content area is narrow.
- Never place API keys in text fields that are not password-protected, terminal screenshots, or presentation slides.
