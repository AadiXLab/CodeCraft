"""CodeCraft Phase 10: agentic generation, benchmarking and evaluation."""

import json
import os
from pathlib import Path
from uuid import uuid4

import streamlit as st

from app.agents.architecture_agent import ArchitectureAgent
from app.agents.debugging_agent import DebuggingAgent
from app.agents.offline_architecture import OfflineArchitecturePlanner
from app.agents.requirement_agent import RequirementAnalysisAgent
from app.agents.testing_agent import TestingAgent
from app.config.settings import PROJECT_ROOT, settings, reload_settings, ENV_PATH
from app.generator.sql_renderer import render_sqlite_ddl
from app.generator.application_generator import ApplicationGenerationError, ApplicationGenerator
from app.rag.pipeline import RAGService
from app.execution.execution_service import ProjectExecutionService
from app.execution.process_manager import ApplicationExecutionError, ApplicationProcessManager
from app.evaluation.cases import get_benchmark_cases
from app.evaluation.models import HumanReview
from app.evaluation.runner import BenchmarkRunner
from app.evaluation.review import save_human_review, summarize_human_reviews
from app.evaluation.requirement_comparison import compare_requirement_specifications, save_requirement_comparison
from app.llm.gemini_provider import (
    GeminiConfigurationError,
    GeminiServiceError,
    test_ai_connection,
    get_last_ai_info,
    provider_status,
    clear_ai_cache,
)
from app.schemas.architecture_plan import ArchitecturePlan
from app.schemas.requirement_analysis import ApplicationSpec
from app.storage.analysis_store import save_analysis
from app.storage.architecture_store import load_architecture_plan, save_architecture_plan
from app.workflow.graph import create_initial_state, invoke_codecraft_workflow, workflow_mermaid


st.set_page_config(
    page_title="CodeCraft | AI App Builder",
    page_icon="🧩",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Theme-aware styling: Streamlit's TOML theme controls all text/surface colors.
# CSS here is intentionally limited to layout, spacing and the high-contrast hero.
st.markdown(
    """
    <style>
    .block-container { max-width: 1480px; padding-top: 1.25rem; padding-bottom: 3rem; }
    [data-testid="stSidebar"] { border-right: 1px solid rgba(120,130,150,.22); }
    [data-testid="stSidebar"] [data-testid="stRadio"] > label {
        font-size: .75rem; font-weight: 750; text-transform: uppercase;
        letter-spacing: .08em; opacity: .82;
    }
    [data-testid="stSidebar"] [role="radiogroup"] { gap: .32rem; }
    [data-testid="stSidebar"] [role="radio"] {
        border: 1px solid rgba(120,130,150,.22); padding: .60rem .72rem;
        border-radius: 11px; margin: .10rem 0;
    }
    [data-testid="stSidebar"] [role="radio"]:has(input:checked) {
        outline: 2px solid currentColor; outline-offset: -2px;
    }
    .cc-brand { display:flex; align-items:center; gap:12px; padding:.45rem .15rem 1.05rem; }
    .cc-brand-mark {
        width:42px; height:42px; display:flex; align-items:center; justify-content:center;
        border-radius:13px; color:#fff; font-weight:850; font-size:1rem;
        background:linear-gradient(135deg,#716ce8,#3733a6);
        box-shadow:0 7px 20px rgba(20,25,60,.20);
    }
    .cc-brand-name { font-size:1.14rem; font-weight:850; letter-spacing:-.03em; }
    .cc-brand-sub { opacity:.76; font-size:.70rem; margin-top:1px; }
    .cc-hero {
        background:linear-gradient(112deg,#172744 0%,#293c70 58%,#514fb8 100%);
        color:#fff; border-radius:19px; padding:1.35rem 1.55rem;
        margin:.1rem 0 1.1rem; box-shadow:0 10px 28px rgba(35,48,90,.16);
    }
    .cc-hero-kicker { text-transform:uppercase; letter-spacing:.12em; font-size:.72rem; color:#e1e6ff; font-weight:750; }
    .cc-hero-title { color:#fff; font-size:1.8rem; line-height:1.16; font-weight:850; letter-spacing:-.04em; margin:.30rem 0 .42rem; }
    .cc-hero-copy { color:#f0f2ff; font-size:.95rem; max-width:850px; }
    .cc-chip { display:inline-block; border:1px solid rgba(255,255,255,.50); border-radius:999px; padding:.27rem .65rem; margin-top:.72rem; color:#fff; font-size:.73rem; }
    h1,h2,h3 { letter-spacing:-.025em; }
    h2 { font-size:1.42rem !important; }
    h3 { font-size:1.08rem !important; }
    [data-testid="stMetric"] { border-radius:14px; padding:.88rem 1rem; }
    div[data-testid="stForm"], div[data-testid="stExpander"],
    div[data-testid="stVerticalBlockBorderWrapper"] { border-radius:14px; }
    .stButton > button, .stDownloadButton > button,
    [data-testid="stFormSubmitButton"] > button {
        border-radius:10px; min-height:2.65rem; font-weight:680;
        transition:transform .14s ease, border-color .14s ease;
    }
    .stButton > button:hover, .stDownloadButton > button:hover { transform:translateY(-1px); }
    .stButton > button:focus-visible, .stDownloadButton > button:focus-visible {
        outline:3px solid currentColor; outline-offset:2px;
    }
    div[data-testid="stAlert"] { border-radius:12px; }
    [data-testid="stDataFrame"], [data-testid="stTable"] { border-radius:11px; overflow:hidden; }
    .cc-section-note { opacity:.80; margin-top:-.42rem; margin-bottom:1.0rem; }
    @media (max-width: 760px) {
        .cc-hero { padding:1rem; }
        .cc-hero-title { font-size:1.42rem; }
        .block-container { padding-left:1rem; padding-right:1rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

ANALYSIS_DIR = PROJECT_ROOT / "data" / "analyses"
ARCHITECTURE_DIR = PROJECT_ROOT / "data" / "architectures"


def list_specification_files() -> list[Path]:
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(ANALYSIS_DIR.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)


def render_specification(spec_data: dict) -> None:
    st.subheader("Application specification")
    st.write(f"**Application:** {spec_data['application_name']}")
    st.write(f"**Purpose:** {spec_data['purpose']}")
    st.write("**Core features:** " + ", ".join(spec_data.get("core_features", [])))
    with st.expander("View complete specification JSON"):
        st.json(spec_data)


def _save_local_env(updates: dict[str, str]) -> None:
    """Persist local API settings without exposing existing values in the UI."""
    existing = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    handled: set[str] = set()
    output: list[str] = []
    for line in existing:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                output.append(f"{key}={updates[key]}")
                handled.add(key)
                continue
        output.append(line)
    for key, value in updates.items():
        if key not in handled:
            output.append(f"{key}={value}")
    ENV_PATH.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")
    for key, value in updates.items():
        os.environ[key] = value
    reload_settings()


def _navigate_workspace(page: str, step_key: str | None = None, step_value: str | None = None) -> None:
    """Navigate from overview cards via Streamlit's pre-rerun callback."""
    st.session_state["cc_workspace_navigation"] = page
    if step_key and step_value:
        st.session_state[step_key] = step_value


with st.sidebar:
    st.markdown(
        "<div class='cc-brand'><div class='cc-brand-mark'>CC</div><div><div class='cc-brand-name'>CodeCraft</div><div class='cc-brand-sub'>Agentic AI App Builder</div></div></div>",
        unsafe_allow_html=True,
    )
    st.markdown("**WORKSPACE**")
    active_page = st.radio(
        "Workspace navigation",
        ["Overview", "Build your app", "Run & verify", "Knowledge & RAG", "Agentic workflow", "Evaluation", "Settings & AI"],
        label_visibility="collapsed",
        key="cc_workspace_navigation",
    )
    st.divider()
    st.markdown("**AI PROVIDERS**")
    statuses = provider_status()
    if statuses["gemini"]:
        st.success("Gemini configured", icon="🟢")
    else:
        st.warning("Gemini key not set", icon="🔑")
    if statuses["groq"]:
        st.success("Groq backup configured", icon="⚡")
    else:
        st.caption("Optional fast backup: Groq not configured")
    st.caption(f"AI request budget: {settings.ai_request_timeout_seconds:.0f}s maximum")
    if st.button("Test AI connection", use_container_width=True, type="primary"):
        try:
            with st.spinner("Checking configured AI providers..."):
                connection = test_ai_connection()
            st.success(
                f"{connection['provider'].title()} connected · {connection['elapsed_seconds']:.2f}s"
            )
        except (GeminiConfigurationError, GeminiServiceError) as exc:
            st.error(str(exc))
    st.caption("Display follows the selected Streamlit theme. Use ⋮ → Settings → Theme → System, Light or Dark.")
    st.caption("API keys stay in your local .env file. Never share them in screenshots or reports.")

st.markdown(
    """
    <div class="cc-hero">
      <div class="cc-hero-kicker">Applied Generative AI · Software Engineering</div>
      <div class="cc-hero-title">Turn an idea into a working application.</div>
      <div class="cc-hero-copy">Describe what you need. CodeCraft plans the architecture, retrieves technical guidance, generates the project, tests it and helps diagnose failures.</div>
      <span class="cc-chip">LLM-assisted · RAG-grounded · Agent-orchestrated</span>
    </div>
    """,
    unsafe_allow_html=True,
)

# Compact step navigation keeps related actions together instead of showing nine crowded tabs.
active_step = None
step_options = {
    "Build your app": ["1 · Requirements", "2 · Architecture", "3 · Generate"],
    "Run & verify": ["1 · Validate & Run", "2 · Testing Agent", "3 · Debugging Agent"],
}
if active_page in step_options:
    active_step = st.radio(
        "Steps",
        step_options[active_page],
        horizontal=True,
        label_visibility="collapsed",
        key=f"cc_steps_{active_page}",
    )
    current_step_index = step_options[active_page].index(active_step)
    st.progress(
        (current_step_index + 1) / len(step_options[active_page]),
        text=f"Step {current_step_index + 1} of {len(step_options[active_page])} · {active_step.split('·', 1)[-1].strip()}",
    )

page_intros = {
    "Overview": ("Your CodeCraft workspace", "A guided place to build, test and present generated applications."),
    "Build your app": ("Build your application", "Move from a plain-language idea to a generated project."),
    "Run & verify": ("Run and verify", "Validate generated files, execute tests and inspect debugging results."),
    "Knowledge & RAG": ("Knowledge base", "Index programming guidance and inspect the context used during generation."),
    "Agentic workflow": ("Agentic workflow", "Run the coordinated development pipeline and inspect its execution trace."),
    "Evaluation": ("Evaluation & benchmarks", "Measure generation reliability and document human-reviewed quality."),
    "Settings & AI": ("Settings & AI providers", "Configure Gemini and an optional Groq backup with short request timeouts."),
}
page_title, page_copy = page_intros[active_page]
st.markdown(f"## {page_title}")
st.markdown(f"<div class='cc-section-note'>{page_copy}</div>", unsafe_allow_html=True)

if active_page == "Overview":
    spec_count = len(list_specification_files())
    architecture_count = len(list(ARCHITECTURE_DIR.glob("*.json"))) if ARCHITECTURE_DIR.exists() else 0
    generated_root_overview = PROJECT_ROOT / "workspaces" / "generated"
    generated_count = len([item for item in generated_root_overview.iterdir() if item.is_dir()]) if generated_root_overview.exists() else 0
    overview_status = provider_status()

    overview_metrics = st.columns(4)
    overview_metrics[0].metric("Saved requirements", spec_count)
    overview_metrics[1].metric("Architecture plans", architecture_count)
    overview_metrics[2].metric("Generated apps", generated_count)
    overview_metrics[3].metric("AI providers ready", sum(bool(value) for value in overview_status.values()))

    st.markdown("### Start here")
    st.caption("Recommended path: describe → plan → generate → verify. You can continue from any saved step.")
    quick_cols = st.columns(3, gap="medium")
    with quick_cols[0]:
        with st.container(border=True):
            st.markdown("#### 1 · Describe")
            st.write("Tell the Requirement Agent what application you need. It converts your prompt into a validated specification.")
            st.button(
                "Open requirements", use_container_width=True, type="primary",
                key="overview_to_requirements",
                on_click=_navigate_workspace,
                args=("Build your app", "cc_steps_Build your app", "1 · Requirements"),
            )
    with quick_cols[1]:
        with st.container(border=True):
            st.markdown("#### 2 · Design & generate")
            st.write("Create the architecture, retrieve coding guidance and generate a downloadable FastAPI + SQLite application.")
            st.button(
                "Open architecture", use_container_width=True,
                key="overview_to_architecture",
                on_click=_navigate_workspace,
                args=("Build your app", "cc_steps_Build your app", "2 · Architecture"),
            )
    with quick_cols[2]:
        with st.container(border=True):
            st.markdown("#### 3 · Verify")
            st.write("Run preflight checks, API tests and the generated application on localhost.")
            st.button(
                "Open validation", use_container_width=True,
                key="overview_to_validation",
                on_click=_navigate_workspace,
                args=("Run & verify", "cc_steps_Run & verify", "1 · Validate & Run"),
            )

    st.markdown("### System readiness")
    ready_cols = st.columns(3)
    with ready_cols[0]:
        if overview_status.get("gemini"):
            st.success(f"Gemini ready · {settings.gemini_model}")
        else:
            st.info("Gemini key not configured")
    with ready_cols[1]:
        if overview_status.get("groq"):
            st.success(f"Groq ready · {settings.groq_model}")
        else:
            st.info("Groq backup not configured")
    with ready_cols[2]:
        kb_count = len(list((PROJECT_ROOT / "knowledge_base").glob("*.md")))
        st.success(f"Local RAG knowledge base · {kb_count} source documents" if kb_count else "RAG documents not found")

    st.info(
        "Presentation tip: demonstrate one fresh live Requirement Agent response, then use the saved architecture path for the full workflow. "
        "Keep a previously generated application ready in case a cloud provider is unavailable."
    )
    with st.expander("What each CodeCraft stage does"):
        st.markdown(
            """
            - **LLM / Requirement Agent:** interprets natural language and returns a Pydantic-validated specification.
            - **Architecture:** creates frontend, backend, API and relational database plans. The offline planner is explicitly labelled when used.
            - **RAG:** retrieves local technical documentation and passes retrieved policies into generation.
            - **Code Generator:** renders reviewed FastAPI, SQLite and HTML/CSS/JavaScript templates.
            - **Testing / Debugging:** runs generated API tests and only applies allow-listed repairs.
            - **LangGraph:** coordinates stages through shared state and conditional transitions.
            """
        )

if active_page == "Build your app" and active_step == "1 · Requirements":
    st.subheader("Describe the application you want to build")
    example_requirement = (
        "Create a library management web application. An admin can manage books. "
        "Students can search books. The admin can issue and return books. "
        "The dashboard should show total, available and issued books. "
        "Each book has a title, author, ISBN and category. Each student has a name, "
        "student ID and email."
    )
    with st.form("requirement_form"):
        requirement_text = st.text_area(
            "Application requirements",
            value=example_requirement,
            height=160,
            max_chars=4000,
        )
        submitted = st.form_submit_button(
            "Run Requirement Agent", type="primary", use_container_width=True
        )

    if submitted:
        try:
            with st.spinner("Requirement Agent is analyzing the application..."):
                analysis = RequirementAnalysisAgent().run(requirement_text)
                saved_path = save_analysis(analysis)
            st.session_state["latest_analysis"] = analysis.model_dump(mode="json")
            st.session_state["latest_analysis_path"] = str(saved_path)
            ai_info = get_last_ai_info()
            if ai_info.get("provider") == "cache":
                st.success("Specification loaded from local AI cache (0 API requests).")
            elif ai_info.get("provider"):
                model_label = ai_info.get("model") or "configured model"
                st.success(
                    f"Requirement specification validated · {ai_info['provider'].title()} · "
                    f"{model_label} · {ai_info.get('elapsed_seconds', 0):.2f}s"
                )
            else:
                st.success("Requirement specification validated and saved.")
        except ValueError as exc:
            st.error(str(exc))
        except (GeminiConfigurationError, GeminiServiceError) as exc:
            message = str(exc)
            lowered = message.lower()
            if "429" in lowered or "too_many_requests" in lowered or "rate limit" in lowered:
                st.error("The configured AI provider reached its quota/rate limit. This is not a local CodeCraft validation failure.")
                st.warning(message)
                st.info("Your saved specifications remain available. Configure a Groq backup in Settings & AI or use the offline architecture option.")
            else:
                st.error(message)
                if "503" in message or "overload" in lowered or "high demand" in lowered:
                    st.info("The temporary provider-capacity error did not erase previous saved specifications. Configure a backup provider or continue with the offline architecture option.")
        except Exception as exc:
            st.error(f"Unexpected requirement-analysis error: {exc}")

    latest = st.session_state.get("latest_analysis")
    if latest:
        render_specification(latest)
        st.caption(f"Saved: {st.session_state.get('latest_analysis_path', '')}")

if active_page == "Build your app" and active_step == "2 · Architecture":
    st.subheader("Generate application architecture")
    st.write(
        "Select a validated Phase 2 application specification. The Architecture Agent "
        "will create the frontend plan, FastAPI endpoint contract, relational database "
        "design and a SQLite schema file."
    )

    spec_files = list_specification_files()
    latest_session_data = st.session_state.get("latest_analysis")
    options: list[str] = []
    if latest_session_data:
        options.append("Latest specification in this session")
    options.extend(str(path) for path in spec_files)

    selected_spec: ApplicationSpec | None = None
    selected_label = None
    if options:
        selected_label = st.selectbox("Application specification", options)
        try:
            if selected_label == "Latest specification in this session":
                selected_spec = ApplicationSpec.model_validate(latest_session_data)
            else:
                selected_spec = ApplicationSpec.model_validate_json(
                    Path(selected_label).read_text(encoding="utf-8")
                )
            st.success(f"Loaded: {selected_spec.application_name}")
            st.caption(selected_spec.purpose)
        except Exception as exc:
            st.error(f"Could not load the selected specification: {exc}")
    else:
        st.info("No saved specification found. Run the Requirement Agent first or place a valid JSON specification in data/analyses/.")

    generation_mode_label = st.radio(
        "Architecture generation mode",
        options=["Gemini (AI generation)", "Offline rule-based fallback (no API call)"],
        horizontal=True,
        help=(
            "Gemini uses your configured API quota. Offline mode builds a deterministic baseline "
            "from the saved specification and does not contact Google."
        ),
    )
    use_offline_mode = generation_mode_label.startswith("Offline")
    if use_offline_mode:
        st.info(
            "Offline mode is a deterministic rules-based planner, not an LLM response. "
            "It can create a validated baseline architecture and SQLite schema while Gemini quota is unavailable. "
            "Review inferred relationships before generating an application."
        )

    if st.button(
        "Generate Architecture",
        type="primary",
        use_container_width=True,
        disabled=selected_spec is None,
    ):
        try:
            with st.spinner("Generating and validating frontend, backend, database and API architecture..."):
                if use_offline_mode:
                    plan = OfflineArchitecturePlanner().run(selected_spec)
                else:
                    plan = ArchitectureAgent().run(selected_spec)
                json_path, sql_path = save_architecture_plan(plan)
            st.session_state["latest_architecture"] = plan.model_dump(mode="json")
            st.session_state["latest_architecture_mode"] = plan.generation_mode
            st.session_state["latest_architecture_json_path"] = str(json_path)
            st.session_state["latest_architecture_sql_path"] = str(sql_path)
            if plan.generation_mode == "offline_rules":
                st.success("Offline architecture plan validated and saved.")
            else:
                ai_info = get_last_ai_info()
                provider_name = ai_info.get("provider", "AI provider").title()
                elapsed = ai_info.get("elapsed_seconds", 0)
                model_label = ai_info.get("model") or "configured model"
                st.success(f"Architecture plan validated · {provider_name} · {model_label} · {elapsed:.2f}s")
        except (GeminiConfigurationError, GeminiServiceError) as exc:
            message = str(exc)
            lowered = message.lower()
            if "429" in lowered or "too_many_requests" in lowered or "rate limit" in lowered:
                st.error("The configured AI provider quota/rate limit has been reached. The CodeCraft dashboard is running; only live AI generation is blocked.")
                st.warning(message)
                st.info("Configure a Groq backup in Settings & AI, or use the saved specification and offline architecture path.")
            else:
                st.error(message)
                st.info("Your input specification remains saved. You can switch to Offline rule-based fallback while Gemini is unavailable.")
        except Exception as exc:
            st.error(f"Architecture design failed validation: {exc}")

    architecture_data = st.session_state.get("latest_architecture")
    if architecture_data:
        st.divider()
        st.subheader("Architecture plan")
        architecture_mode = architecture_data.get("generation_mode", st.session_state.get("latest_architecture_mode", "gemini"))
        if architecture_mode == "offline_rules":
            st.warning("Generated in OFFLINE RULE-BASED mode. This is not a Gemini-generated design; review relationship assumptions before implementation.")
        else:
            st.success("Generated using Gemini AI.")
        frontend = architecture_data["frontend"]
        backend = architecture_data["backend"]
        database = architecture_data["database"]

        first, second, third = st.columns(3)
        first.metric("Frontend pages", len(frontend["pages"]))
        second.metric("API endpoints", len(backend["endpoints"]))
        third.metric("Database tables", len(database["tables"]))

        st.markdown("### Architecture summary")
        st.write(architecture_data["architecture_summary"])

        st.markdown("### Frontend pages")
        for page in frontend["pages"]:
            with st.expander(f"{page['name']} — {page['route']}"):
                st.write(page["purpose"])
                st.write("Components: " + ", ".join(page["components"]))
                st.write("API dependencies: " + ", ".join(page["api_dependencies"]))

        st.markdown("### Backend API endpoints")
        if backend["endpoints"]:
            st.dataframe(
                [
                    {
                        "Method": endpoint["method"],
                        "Path": endpoint["path"],
                        "Table": endpoint["related_table"],
                        "Purpose": endpoint["summary"],
                    }
                    for endpoint in backend["endpoints"]
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No API endpoints were returned.")

        st.markdown("### Database design")
        for table in database["tables"]:
            with st.expander(f"{table['table_name']} ({table['source_entity'] or 'associative table'})"):
                st.write(table["description"])
                st.dataframe(
                    [
                        {
                            "Column": column["name"],
                            "SQLite type": column["sqlite_type"],
                            "Primary key": column["primary_key"],
                            "Nullable": column["nullable"],
                            "Unique": column["unique"],
                            "Foreign key": (
                                f"{column['foreign_key_table']}.{column['foreign_key_column']}"
                                if column["foreign_key_table"] else ""
                            ),
                        }
                        for column in table["columns"]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

        # Revalidate at the UI boundary before rendering SQL.
        validated_plan = ArchitecturePlan.model_validate(architecture_data)
        sql_text = render_sqlite_ddl(validated_plan)
        st.markdown("### Generated SQLite DDL")
        st.code(sql_text, language="sql")

        st.download_button(
            "Download architecture JSON",
            data=json.dumps(architecture_data, indent=2),
            file_name=f"{architecture_data['application_slug']}_architecture.json",
            mime="application/json",
        )
        st.download_button(
            "Download SQLite schema SQL",
            data=sql_text,
            file_name=f"{architecture_data['application_slug']}_schema.sql",
            mime="text/sql",
        )
        st.caption(f"Architecture JSON saved: {st.session_state.get('latest_architecture_json_path', '')}")
        st.caption(f"SQLite DDL saved: {st.session_state.get('latest_architecture_sql_path', '')}")

if active_page == "Build your app" and active_step == "3 · Generate":
    st.subheader("Generate a runnable application project")
    st.write(
        "Select a saved Phase 3 architecture. CodeCraft will create a FastAPI backend, "
        "SQLite database layer, HTML/CSS/JavaScript frontend, setup instructions and API smoke tests."
    )

    architecture_files = sorted(
        ARCHITECTURE_DIR.glob("*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    ) if ARCHITECTURE_DIR.exists() else []
    latest_architecture_data = st.session_state.get("latest_architecture")
    architecture_options: list[str] = []
    if latest_architecture_data:
        architecture_options.append("Latest architecture in this session")
    architecture_options.extend(str(path) for path in architecture_files)

    selected_plan: ArchitecturePlan | None = None
    selected_architecture_label = None
    if architecture_options:
        selected_architecture_label = st.selectbox(
            "Architecture plan", architecture_options, key="phase4_architecture_selection"
        )
        try:
            if selected_architecture_label == "Latest architecture in this session":
                selected_plan = ArchitecturePlan.model_validate(latest_architecture_data)
            else:
                selected_plan = load_architecture_plan(Path(selected_architecture_label))
            st.success(f"Loaded architecture: {selected_plan.application_name}")
            if selected_plan.generation_mode == "offline_rules":
                st.warning(
                    "This architecture was created using offline rules. Review database relationships "
                    "and business rules before using the generated application."
                )
            st.caption(
                f"{len(selected_plan.database.tables)} database tables · "
                f"{len(selected_plan.backend.endpoints)} planned API endpoints · "
                f"{len(selected_plan.frontend.pages)} frontend pages"
            )
        except Exception as exc:
            st.error(f"Could not load architecture plan: {exc}")
    else:
        st.info("No saved architecture found. Generate an architecture in the previous tab first.")

    st.info(
        "The generator uses reviewed, fixed Python/HTML/CSS/JavaScript templates and validated "
        "architecture metadata. Phase 5 adds manifest verification and a separate localhost runner."
    )

    if st.button(
        "Generate Application Files",
        type="primary",
        use_container_width=True,
        disabled=selected_plan is None,
        key="generate_application_files",
    ):
        try:
            with st.spinner("Retrieving technical documentation and generating application files..."):
                rag_service = RAGService()
                rag_stats = rag_service.stats()
                if rag_stats["chunk_count"] == 0:
                    rag_service.index_knowledge_base()
                rag_context = rag_service.retrieve_for_architecture(selected_plan, top_k=8)
                generated = ApplicationGenerator().generate(
                    selected_plan,
                    rag_context=rag_context.to_dict(),
                )
            st.session_state["latest_generated_project"] = {
                "project_dir": str(generated.project_dir),
                "archive_path": str(generated.archive_path),
                "file_count": generated.file_count,
                "application_name": generated.application_name,
                "rag_sources": rag_context.sources,
                "rag_policy_ids": rag_context.policy_ids,
                "rag_context": rag_context.to_dict(),
            }
            st.success("Application source files generated with retrieved RAG guidance.")
        except (ApplicationGenerationError, ValueError, TypeError) as exc:
            st.error(f"Application generation failed validation: {exc}")
        except Exception as exc:
            st.error(f"Unexpected application generation error: {exc}")

    generated_data = st.session_state.get("latest_generated_project")
    if generated_data:
        project_dir = Path(generated_data["project_dir"])
        archive_path = Path(generated_data["archive_path"])
        if project_dir.is_dir() and archive_path.is_file():
            st.divider()
            st.subheader(f"Generated: {generated_data['application_name']}")
            first, second = st.columns(2)
            first.metric("Generated files", generated_data["file_count"])
            second.metric("Project size", f"{max(1, archive_path.stat().st_size // 1024)} KB")
            st.code(str(project_dir), language="text")
            with st.expander("View generated project structure", expanded=True):
                tree_lines = [project_dir.name + "/"]
                for path in sorted(project_dir.rglob("*")):
                    if path.is_file():
                        tree_lines.append("  " + str(path.relative_to(project_dir)).replace("\\", "/"))
                st.code("\n".join(tree_lines), language="text")
            st.download_button(
                "Download generated application ZIP",
                data=archive_path.read_bytes(),
                file_name=archive_path.name,
                mime="application/zip",
                use_container_width=True,
                key="download_generated_application",
            )
            if generated_data.get("rag_sources"):
                st.markdown("**RAG documentation used during generation**")
                st.write(", ".join(generated_data["rag_sources"]))
                st.caption("Applied generation policies: " + (", ".join(generated_data.get("rag_policy_ids", [])) or "No policy markers matched"))
            st.caption(
                "Retrieved excerpts and policy decisions are recorded in RAG_CONTEXT.md and rag_context.json. "
                "Next: open Validate & Run to inspect and test the generated project."
            )
        else:
            st.warning("The previously generated project folder is not available. Generate it again.")



if active_page == "Run & verify" and active_step == "1 · Validate & Run":
    st.subheader("Validate and run a generated application")
    st.write(
        "Phase 5 checks the generated file manifest, Python syntax, runtime configuration and SQLite schema. "
        "If those checks pass, it runs the generated API smoke tests and can start the application on localhost."
    )
    generated_root = PROJECT_ROOT / "workspaces" / "generated"
    report_root = PROJECT_ROOT / "data" / "executions"
    log_root = PROJECT_ROOT / "data" / "execution_logs"
    generated_root.mkdir(parents=True, exist_ok=True)
    project_dirs = sorted(
        [path for path in generated_root.iterdir() if path.is_dir()],
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    if not project_dirs:
        st.info("No generated projects found. Generate an application in tab 3 first.")
    else:
        project_options = {path.name: path for path in project_dirs}
        selected_project_name = st.selectbox(
            "Generated application",
            list(project_options),
            key="phase5_project_selection",
        )
        selected_project_dir = project_options[selected_project_name]
        st.code(str(selected_project_dir), language="text")

        st.warning(
            "Execution is limited to CodeCraft-generated projects under workspaces/generated. "
            "The runner uses a fixed Uvicorn command, localhost binding and a health-check timeout. "
            "This is controlled process execution, not a full OS/Docker security sandbox."
        )

        validation_key = "phase5_validation_result"
        selected_key = "phase5_validated_project"
        validation_result = st.session_state.get(validation_key)
        already_validated = (
            isinstance(validation_result, dict)
            and st.session_state.get(selected_key) == str(selected_project_dir.resolve())
            and validation_result.get("passed") is True
        )

        if st.button("Validate & Run API Tests", type="primary", use_container_width=True, key="phase5_validate"):
            try:
                with st.spinner("Checking integrity, Python syntax, SQLite schema and generated API tests..."):
                    service = ProjectExecutionService(generated_root, report_root)
                    validation_result = service.validate_and_test(selected_project_dir)
                st.session_state[validation_key] = validation_result
                st.session_state[selected_key] = str(selected_project_dir.resolve())
                if validation_result.get("passed"):
                    st.success("All validation checks and generated API tests passed.")
                else:
                    st.error("Validation did not pass. Review the failed checks below before execution.")
            except Exception as exc:
                st.error(f"Project validation failed: {exc}")
                validation_result = None

        validation_result = st.session_state.get(validation_key)
        # Recompute after the validation button handler so the Run button can
        # become enabled immediately on the same Streamlit rerun.
        already_validated = (
            isinstance(validation_result, dict)
            and st.session_state.get(selected_key) == str(selected_project_dir.resolve())
            and validation_result.get("passed") is True
        )
        if (
            isinstance(validation_result, dict)
            and st.session_state.get(selected_key) == str(selected_project_dir.resolve())
        ):
            st.markdown("### Validation report")
            if validation_result.get("passed"):
                st.success("Validation status: PASSED")
            else:
                st.error("Validation status: FAILED")
            st.dataframe(
                [
                    {
                        "Check": check.get("name", ""),
                        "Result": "PASS" if check.get("passed") else "FAIL",
                        "Details": check.get("detail", ""),
                    }
                    for check in validation_result.get("checks", [])
                ],
                use_container_width=True,
                hide_index=True,
            )
            if validation_result.get("api_tests"):
                with st.expander("Generated API test output"):
                    st.code(
                        (validation_result["api_tests"].get("stdout", "") + "\n" +
                         validation_result["api_tests"].get("stderr", "")).strip(),
                        language="text",
                    )
            if validation_result.get("report_path"):
                st.caption(f"Report saved: {validation_result['report_path']}")
            failed_checks = {item.get("name") for item in validation_result.get("checks", []) if not item.get("passed")}
            if "generation_manifest" in failed_checks:
                st.warning(
                    "This project was generated before Phase 5 and has no integrity manifest. "
                    "Return to tab 3, generate a fresh project with the updated CodeCraft generator, then validate that new project."
                )

        active_apps = st.session_state.setdefault("phase5_active_apps", {})
        project_key = str(selected_project_dir.resolve())
        running = active_apps.get(project_key)
        if running is not None and not running.is_running:
            active_apps.pop(project_key, None)
            running = None

        if running is not None and running.is_running:
            st.success(f"{running.application_name} is running on localhost (PID {running.pid}).")
            st.markdown(f"**Application:** [Open {running.url}]({running.url})")
            st.markdown(f"**API documentation:** [{running.url}/docs]({running.url}/docs)")
            st.caption(f"Application log: {running.log_path}")
            if st.button("Stop Application", use_container_width=True, key="phase5_stop_app"):
                manager = ApplicationProcessManager(generated_root, log_root)
                manager.stop(running)
                active_apps.pop(project_key, None)
                st.success("Generated application stopped.")
                st.rerun()
        else:
            if st.button(
                "Run Application on Localhost",
                type="primary",
                use_container_width=True,
                disabled=not already_validated,
                key="phase5_start_app",
            ):
                try:
                    with st.spinner("Starting the validated application and checking /api/health..."):
                        manager = ApplicationProcessManager(generated_root, log_root)
                        running = manager.start(selected_project_dir)
                    active_apps[project_key] = running
                    st.success(f"Application started at {running.url}")
                    st.markdown(f"[Open generated application]({running.url})")
                    st.rerun()
                except ApplicationExecutionError as exc:
                    st.error(str(exc))

        if not already_validated:
            st.caption("Run validation and API tests successfully before enabling application execution.")

if active_page == "Knowledge & RAG":
    st.subheader("Local Knowledge Base & Retrieval-Augmented Generation")
    st.write(
        "Index the included Python, FastAPI, SQLite, frontend, testing and security guidance. "
        "CodeCraft retrieves relevant chunks before generating application files and applies selected generation policies."
    )

    rag_service = RAGService()
    rag_stats = rag_service.stats()
    metric_one, metric_two, metric_three = st.columns(3)
    metric_one.metric("Indexed chunks", rag_stats["chunk_count"])
    metric_two.metric("Source documents", rag_stats["source_count"])
    metric_three.metric("Embedding dimensions", 384 if rag_stats["chunk_count"] else 0)
    st.caption(
        f"Embedding model: {rag_stats['embedding_model']} · "
        f"Storage: data/rag/codecraft_vectors.sqlite3 · "
        f"Last indexed: {rag_stats['indexed_at'] or 'Not indexed'}"
    )
    st.info(
        "This MVP uses deterministic feature-hashed word/bigram vectors and cosine similarity in a local SQLite vector store. "
        "It works without Gemini or model downloads. It is lexical retrieval, not a transformer-based semantic embedding model; "
        "we can upgrade the embedder later without changing the retrieval interface."
    )

    rag_left, rag_right = st.columns([1, 1])
    with rag_left:
        if st.button("Index / Re-index Knowledge Base", type="primary", use_container_width=True):
            try:
                with st.spinner("Loading documents, chunking text, creating vectors and updating SQLite index..."):
                    index_result = rag_service.index_knowledge_base()
                st.session_state["rag_last_index_stats"] = index_result
                st.success(
                    f"Indexed {index_result['source_count']} documents into "
                    f"{index_result['chunk_count']} chunks."
                )
                st.rerun()
            except Exception as exc:
                st.error(f"Knowledge-base indexing failed: {exc}")
    with rag_right:
        st.write("**Knowledge-base files**")
        kb_files = sorted((PROJECT_ROOT / "knowledge_base").glob("*.md"))
        for kb_file in kb_files:
            st.caption(f"• {kb_file.name}")

    st.divider()
    st.markdown("### Test document retrieval")
    with st.form("rag_query_form"):
        rag_query = st.text_input(
            "Retrieval query",
            value="FastAPI CRUD create endpoint HTTP 201 SQLite searchable fields foreign keys and safe SQL",
        )
        rag_top_k = st.slider("Number of chunks to retrieve", min_value=1, max_value=10, value=5)
        rag_submitted = st.form_submit_button("Search Knowledge Base", use_container_width=True)

    if rag_submitted:
        try:
            with st.spinner("Searching local vector database..."):
                if rag_service.stats()["chunk_count"] == 0:
                    rag_service.index_knowledge_base()
                retrieval = rag_service.retrieve(rag_query, top_k=rag_top_k)
            st.session_state["rag_last_retrieval"] = retrieval.to_dict()
        except Exception as exc:
            st.error(f"Retrieval failed: {exc}")

    last_retrieval = st.session_state.get("rag_last_retrieval")
    if last_retrieval:
        st.markdown("### Retrieved documentation")
        if last_retrieval.get("policy_ids"):
            st.success("Recognized generation policies: " + ", ".join(last_retrieval["policy_ids"]))
        for index, item in enumerate(last_retrieval.get("results", []), start=1):
            with st.expander(
                f"{index}. {item['title']} · {item['source']} · score {item['score']:.3f}",
                expanded=index == 1,
            ):
                st.write(item["content"])

    st.divider()
    st.caption(
        "RAG is also run automatically before Phase 4 code generation. Retrieved sources, excerpts and applied policy IDs "
        "are saved in each generated application's RAG_CONTEXT.md and rag_context.json."
    )


if active_page == "Run & verify" and active_step == "2 · Testing Agent":
    st.subheader("Automated Testing Agent")
    st.write(
        "The Testing Agent performs a preflight validation, executes the generated application's own API test suite "
        "in a bounded subprocess, records individual test outcomes, and produces a structured report. "
        "It does not use Gemini or consume API quota."
    )
    testing_generated_root = PROJECT_ROOT / "workspaces" / "generated"
    testing_report_root = PROJECT_ROOT / "data" / "testing" / "reports"
    testing_generated_root.mkdir(parents=True, exist_ok=True)
    testing_projects = sorted(
        [path for path in testing_generated_root.iterdir() if path.is_dir()],
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not testing_projects:
        st.info("No generated applications found. Generate an application in tab 3 first.")
    else:
        testing_project_options = {path.name: path for path in testing_projects}
        testing_selected_name = st.selectbox(
            "Application to test",
            list(testing_project_options),
            key="phase7_testing_project_selection",
        )
        testing_selected_path = testing_project_options[testing_selected_name]
        st.code(str(testing_selected_path), language="text")
        st.info(
            "The agent first checks the Phase 5 integrity manifest and runtime metadata. "
            "Only when preflight checks pass does it run tests/test_api.py using the current CodeCraft Python interpreter. "
            "The generated project is not started as a long-running server by this tab."
        )
        if st.button(
            "Run Testing Agent",
            type="primary",
            use_container_width=True,
            key="phase7_run_testing_agent",
        ):
            try:
                with st.spinner("Testing Agent is validating the project and executing API tests..."):
                    testing_report = TestingAgent(
                        testing_generated_root,
                        testing_report_root,
                        timeout_seconds=60,
                    ).run(testing_selected_path)
                st.session_state["phase7_testing_report"] = testing_report.model_dump(mode="json")
                st.session_state["phase7_testing_project"] = str(testing_selected_path.resolve())
            except Exception as exc:
                st.error(f"Testing Agent could not complete: {exc}")

        current_testing_report = st.session_state.get("phase7_testing_report")
        current_testing_project = st.session_state.get("phase7_testing_project")
        if isinstance(current_testing_report, dict) and current_testing_project == str(testing_selected_path.resolve()):
            st.markdown("### Testing report")
            if current_testing_report.get("overall_status") == "passed":
                st.success("Testing status: PASSED")
            elif current_testing_report.get("overall_status") == "blocked":
                st.error("Testing status: BLOCKED — preflight validation failed")
            else:
                st.error("Testing status: FAILED — inspect failed cases")
            metric_total, metric_passed, metric_failed, metric_skipped = st.columns(4)
            metric_total.metric("Total cases", current_testing_report.get("total", 0))
            metric_passed.metric("Passed", current_testing_report.get("passed", 0))
            metric_failed.metric("Failed", current_testing_report.get("failed", 0))
            metric_skipped.metric("Skipped / blocked", current_testing_report.get("skipped", 0) + current_testing_report.get("blocked", 0))

            case_rows = [
                {
                    "Test": item.get("name", ""),
                    "Category": item.get("category", ""),
                    "Status": item.get("status", "").upper(),
                    "Details": item.get("details", ""),
                }
                for item in current_testing_report.get("cases", [])
            ]
            st.dataframe(case_rows, use_container_width=True, hide_index=True)

            if current_testing_report.get("table_coverage"):
                st.markdown("### Entity / table coverage")
                st.dataframe(
                    [
                        {
                            "Table": item.get("table_name", ""),
                            "Expected operations": ", ".join(item.get("expected_operations", [])),
                            "Coverage": item.get("coverage_status", "").upper(),
                            "Tests mapped": len(item.get("executed_test_ids", [])),
                        }
                        for item in current_testing_report.get("table_coverage", [])
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
            with st.expander("Generated API test output"):
                st.code(
                    (current_testing_report.get("stdout", "") + "\n" + current_testing_report.get("stderr", "")).strip(),
                    language="text",
                )
            report_path = current_testing_report.get("report_path")
            if report_path and Path(report_path).is_file():
                report_bytes = Path(report_path).read_bytes()
                st.download_button(
                    "Download structured testing report",
                    data=report_bytes,
                    file_name=Path(report_path).name,
                    mime="application/json",
                    use_container_width=True,
                    key="phase7_download_testing_report",
                )
                st.caption(f"Report saved: {report_path}")


if active_page == "Run & verify" and active_step == "3 · Debugging Agent":
    st.subheader("Controlled Debugging Agent")
    st.write(
        "The Debugging Agent analyzes a fresh Testing Agent report, identifies known failure patterns, "
        "and applies only a narrow set of reviewed, deterministic repairs. Every changed file is backed up, "
        "its manifest hash is refreshed, and the complete test suite is rerun. This agent does not use Gemini, "
        "execute shell commands, install packages or rewrite arbitrary Python code."
    )
    debugging_generated_root = PROJECT_ROOT / "workspaces" / "generated"
    debugging_report_root = PROJECT_ROOT / "data" / "debugging" / "reports"
    debugging_backup_root = PROJECT_ROOT / "data" / "debugging" / "backups"
    debugging_generated_root.mkdir(parents=True, exist_ok=True)
    debugging_projects = sorted(
        [path for path in debugging_generated_root.iterdir() if path.is_dir()],
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    if not debugging_projects:
        st.info("No generated applications found. Generate an application in tab 3 first.")
    else:
        debugging_options = {path.name: path for path in debugging_projects}
        debugging_selected_name = st.selectbox(
            "Application to diagnose",
            list(debugging_options),
            key="phase8_debugging_project_selection",
        )
        debugging_selected_path = debugging_options[debugging_selected_name]
        st.code(str(debugging_selected_path), language="text")
        st.warning(
            "The agent only modifies files inside a CodeCraft-generated workspace after manifest validation. "
            "Its current automatic repair registry supports one specific policy mismatch: restoring a generated "
            "POST route to use the configured HTTP 201 status when the retrieved RAG policy requires it. "
            "Other failures are diagnosed but left unchanged for manual review."
        )

        if st.button(
            "Run Debugging Agent",
            type="primary",
            use_container_width=True,
            key="phase8_run_debugging_agent",
        ):
            try:
                with st.spinner("Debugging Agent is running tests, analyzing failures and verifying safe repairs..."):
                    debug_result = DebuggingAgent(
                        debugging_generated_root,
                        debugging_report_root,
                        backup_root=debugging_backup_root,
                        max_attempts=2,
                        timeout_seconds=60,
                    ).run(debugging_selected_path)
                st.session_state["phase8_debugging_report"] = debug_result.model_dump(mode="json")
                st.session_state["phase8_debugging_project"] = str(debugging_selected_path.resolve())
            except Exception as exc:
                st.error(f"Debugging Agent could not complete: {exc}")

        current_debug_report = st.session_state.get("phase8_debugging_report")
        current_debug_project = st.session_state.get("phase8_debugging_project")
        if isinstance(current_debug_report, dict) and current_debug_project == str(debugging_selected_path.resolve()):
            st.markdown("### Debugging report")
            status = current_debug_report.get("overall_status")
            if status == "fixed":
                st.success("Debugging status: FIXED — the repair passed a fresh test run.")
            elif status == "no_action":
                st.success("Debugging status: NO ACTION REQUIRED — all tests already pass.")
            elif status == "blocked":
                st.error("Debugging status: BLOCKED — project integrity checks prevent modification.")
            elif status == "diagnosed":
                st.warning("Debugging status: DIAGNOSED — no allow-listed automatic repair matched.")
            else:
                st.error("Debugging status: FAILED — inspect the report and diagnostics.")

            col_initial, col_final, col_attempts = st.columns(3)
            col_initial.metric("Initial testing", str(current_debug_report.get("initial_testing_status", "unknown")).upper())
            col_final.metric("Final testing", str(current_debug_report.get("final_testing_status", "unknown")).upper())
            col_attempts.metric("Repair attempts", current_debug_report.get("attempts", 0))

            if current_debug_report.get("diagnostics"):
                st.markdown("### Diagnoses")
                st.dataframe(
                    [
                        {
                            "Code": item.get("code", ""),
                            "Severity": item.get("severity", "").upper(),
                            "Summary": item.get("summary", ""),
                            "Suggested action": item.get("suggested_action", ""),
                        }
                        for item in current_debug_report.get("diagnostics", [])
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
                for index, item in enumerate(current_debug_report.get("diagnostics", []), start=1):
                    with st.expander(f"Diagnostic {index}: {item.get('code', 'unknown')}"):
                        st.write(item.get("explanation", ""))
                        if item.get("evidence"):
                            st.write("Evidence:")
                            st.code("\n".join(item["evidence"]), language="text")

            if current_debug_report.get("repairs"):
                st.markdown("### Applied repairs")
                st.dataframe(
                    [
                        {
                            "Repair": item.get("repair_id", ""),
                            "File": item.get("file_path", ""),
                            "Status": item.get("status", "").upper(),
                            "Backup": item.get("backup_path", ""),
                        }
                        for item in current_debug_report.get("repairs", [])
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
            if current_debug_report.get("backup_directory"):
                st.caption(f"Original files backed up to: {current_debug_report['backup_directory']}")
            debug_report_path = current_debug_report.get("report_path")
            if debug_report_path and Path(debug_report_path).is_file():
                st.download_button(
                    "Download debugging report",
                    data=Path(debug_report_path).read_bytes(),
                    file_name=Path(debug_report_path).name,
                    mime="application/json",
                    use_container_width=True,
                    key="phase8_download_debug_report",
                )
                st.caption(f"Report saved: {debug_report_path}")



if active_page == "Agentic workflow":
    st.subheader("Complete agentic software development workflow")
    st.write(
        "LangGraph coordinates the existing CodeCraft agents using shared typed state and conditional edges. "
        "The graph can start from a saved architecture, a saved specification, or a new natural-language requirement. "
        "The recommended saved-artifact path avoids Gemini API calls."
    )
    st.info(
        "The graph runs Requirement Analysis (when needed), Architecture (when needed), Code Generation, "
        "Testing, and conditional Debugging/Re-testing. The Debugging Agent only applies reviewed repairs. "
        "A passing test run bypasses debugging. A successful repair is sent through a fresh Testing node."
    )

    workflow_mode = st.selectbox(
        "Choose workflow starting point",
        [
            "Use saved architecture (recommended — no Gemini call)",
            "Use saved specification + offline architecture (no Gemini call)",
            "Start from a new requirement (Gemini required for Requirement Agent)",
        ],
        key="phase9_workflow_mode",
    )

    initial_workflow_state = None
    workflow_input_label = ""

    if workflow_mode == "Use saved architecture (recommended — no Gemini call)":
        workflow_arch_files = sorted(
            ARCHITECTURE_DIR.glob("*.json"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        ) if ARCHITECTURE_DIR.exists() else []
        workflow_latest_plan = st.session_state.get("latest_architecture")
        workflow_arch_options = []
        if workflow_latest_plan:
            workflow_arch_options.append("Latest architecture in this session")
        workflow_arch_options.extend(str(path) for path in workflow_arch_files)
        if workflow_arch_options:
            workflow_arch_choice = st.selectbox(
                "Saved ArchitecturePlan", workflow_arch_options, key="phase9_architecture_choice"
            )
            try:
                if workflow_arch_choice == "Latest architecture in this session":
                    workflow_plan = ArchitecturePlan.model_validate(workflow_latest_plan)
                else:
                    workflow_plan = load_architecture_plan(Path(workflow_arch_choice))
                st.success(
                    f"Loaded {workflow_plan.application_name} ({workflow_plan.generation_mode} architecture)."
                )
                initial_workflow_state = create_initial_state(
                    architecture_plan=workflow_plan.model_dump(mode="json"),
                    architecture_mode="offline_rules",
                    max_debugging_cycles=2,
                )
                workflow_input_label = f"Saved architecture: {workflow_plan.application_name}"
            except Exception as exc:
                st.error(f"Could not load the selected architecture: {exc}")
        else:
            st.info("No saved architecture plans found. Create one in tab 2 first.")

    elif workflow_mode == "Use saved specification + offline architecture (no Gemini call)":
        workflow_spec_files = list_specification_files()
        if workflow_spec_files:
            workflow_spec_choice = st.selectbox(
                "Saved ApplicationSpec",
                [str(path) for path in workflow_spec_files],
                key="phase9_specification_choice",
            )
            try:
                workflow_spec = ApplicationSpec.model_validate_json(
                    Path(workflow_spec_choice).read_text(encoding="utf-8")
                )
                st.success(f"Loaded specification: {workflow_spec.application_name}")
                initial_workflow_state = create_initial_state(
                    application_spec=workflow_spec.model_dump(mode="json"),
                    architecture_mode="offline_rules",
                    max_debugging_cycles=2,
                )
                workflow_input_label = f"Saved specification: {workflow_spec.application_name}"
            except Exception as exc:
                st.error(f"Could not load the selected specification: {exc}")
        else:
            st.info("No saved specifications found. Run Requirement Analysis first.")

    else:
        workflow_requirement = st.text_area(
            "New application requirement",
            placeholder="Describe the small web application you want CodeCraft to build...",
            height=130,
            max_chars=4000,
            key="phase9_new_requirement",
        )
        st.warning("This path calls Gemini for Requirement Analysis. Given your current Free Tier quota, use one of the saved-artifact options instead.")
        if workflow_requirement.strip():
            initial_workflow_state = create_initial_state(
                user_requirement=workflow_requirement.strip(),
                architecture_mode="offline_rules",
                max_debugging_cycles=2,
            )
            workflow_input_label = "New natural-language requirement"

    st.markdown("### Workflow stages")
    st.code(
        "START → Requirement Analysis (if needed) → Architecture (if needed)\n"
        "      → RAG + Code Generation → Testing\n"
        "      → PASS: Finalize\n"
        "      → FAIL: Debugging → (safe repair verified) Re-test → Finalize",
        language="text",
    )

    if st.button(
        "Run Complete Agentic Workflow",
        type="primary",
        use_container_width=True,
        disabled=initial_workflow_state is None,
        key="phase9_run_workflow",
    ):
        try:
            with st.spinner("LangGraph is coordinating the CodeCraft agents..."):
                workflow_result = invoke_codecraft_workflow(initial_workflow_state)
            st.session_state["phase9_workflow_result"] = dict(workflow_result)
            st.session_state["phase9_workflow_input"] = workflow_input_label
        except RuntimeError as exc:
            st.error(str(exc))
            st.code(
                '& ".\\.venv\\Scripts\\python.exe" -m pip install "langgraph>=1.0,<2.0"',
                language="powershell",
            )
        except Exception as exc:
            st.error(f"Agentic workflow failed: {exc}")

    workflow_result = st.session_state.get("phase9_workflow_result")
    if isinstance(workflow_result, dict) and workflow_result:
        st.divider()
        st.markdown("### Workflow result")
        final_status = workflow_result.get("final_status", "failed")
        if final_status == "passed":
            st.success(workflow_result.get("final_summary", "Workflow completed successfully."))
        elif final_status == "needs_attention":
            st.warning(workflow_result.get("final_summary", "Workflow completed with issues to review."))
        else:
            st.error(workflow_result.get("final_summary", "Workflow failed."))

        st.caption(f"Input: {st.session_state.get('phase9_workflow_input', '')}")
        events = workflow_result.get("workflow_events", [])
        if events:
            st.markdown("### Agent execution trace")
            st.dataframe(
                [
                    {
                        "Stage": event.get("stage", ""),
                        "Status": str(event.get("status", "")).upper(),
                        "Details": event.get("detail", ""),
                        "Time": event.get("timestamp", ""),
                    }
                    for event in events
                ],
                use_container_width=True,
                hide_index=True,
            )
        completed = workflow_result.get("completed_stages", [])
        if completed:
            st.write("**Completed stages:** " + " → ".join(completed))
        if workflow_result.get("errors"):
            st.error("Workflow errors: " + " | ".join(workflow_result["errors"]))

        generated_info = workflow_result.get("generated_project") or {}
        if generated_info:
            st.markdown("### Generated application")
            st.write(f"**Application:** {generated_info.get('application_name', '')}")
            st.code(generated_info.get("project_dir", ""), language="text")
            archive_path = Path(generated_info.get("archive_path", ""))
            if archive_path.is_file():
                st.download_button(
                    "Download generated application ZIP",
                    data=archive_path.read_bytes(),
                    file_name=archive_path.name,
                    mime="application/zip",
                    use_container_width=True,
                    key="phase9_download_generated_zip",
                )
            if generated_info.get("rag_sources"):
                st.caption("RAG sources: " + ", ".join(generated_info["rag_sources"]))
            if generated_info.get("rag_policy_ids"):
                st.caption("Applied RAG policies: " + ", ".join(generated_info["rag_policy_ids"]))

        testing_result = workflow_result.get("testing_report") or {}
        if testing_result:
            st.markdown("### Final testing summary")
            t1, t2, t3, t4 = st.columns(4)
            t1.metric("Status", str(testing_result.get("overall_status", "unknown")).upper())
            t2.metric("Total", testing_result.get("total", 0))
            t3.metric("Passed", testing_result.get("passed", 0))
            t4.metric("Failed", testing_result.get("failed", 0))
            if testing_result.get("report_path"):
                st.caption(f"Testing report: {testing_result['report_path']}")

        debug_result = workflow_result.get("debugging_report") or {}
        if debug_result:
            st.markdown("### Debugging summary")
            st.write(f"**Status:** {debug_result.get('overall_status', 'unknown')}")
            st.write(f"**Repair attempts:** {debug_result.get('attempts', 0)}")
            if debug_result.get("diagnostics"):
                st.dataframe(debug_result["diagnostics"], use_container_width=True, hide_index=True)

        with st.expander("View complete LangGraph state"):
            st.json(workflow_result)
        st.download_button(
            "Download workflow execution report",
            data=json.dumps(workflow_result, indent=2, ensure_ascii=False, default=str),
            file_name="codecraft_workflow_report.json",
            mime="application/json",
            use_container_width=True,
            key="phase9_download_workflow_report",
        )

    with st.expander("View LangGraph topology"):
        try:
            st.code(workflow_mermaid(), language="mermaid")
        except RuntimeError as exc:
            st.info(str(exc))



if active_page == "Evaluation":
    st.subheader("Benchmark CodeCraft across supported application types")
    st.write(
        "Run a repeatable offline benchmark across curated Expense Tracker, Library Management, "
        "Student Management, Inventory Management and Quiz Application cases. Each case exercises "
        "the offline architecture planner, local RAG retrieval, template-based code generation, "
        "preflight validation and generated API tests. No Gemini request is required."
    )
    st.info(
        "Interpretation: these curated structured fixtures measure the deterministic application "
        "generation pipeline. They do not measure Gemini Requirement Agent accuracy. Human usability "
        "scores are recorded separately and are never fabricated."
    )

    benchmark_cases = get_benchmark_cases()
    case_labels = {case.case_id: f"{case.title} ({case.case_id})" for case in benchmark_cases}
    selected_case_ids = st.multiselect(
        "Select benchmark applications",
        options=list(case_labels),
        default=list(case_labels),
        format_func=lambda value: case_labels[value],
        key="phase10_benchmark_cases",
    )
    debug_failed_cases = st.checkbox(
        "Run the controlled Debugging Agent if a benchmark case fails",
        value=False,
        help="Only reviewed, allowlisted repairs are attempted. Failed or unknown errors are reported for manual review.",
        key="phase10_debug_failures",
    )

    if st.button("Run Benchmark Suite", type="primary", use_container_width=True, key="phase10_run_benchmarks"):
        if not selected_case_ids:
            st.warning("Select at least one benchmark application.")
        else:
            try:
                with st.spinner("Running architecture, RAG, code generation and API tests for each selected benchmark..."):
                    benchmark_report = BenchmarkRunner().run_suite(
                        selected_case_ids,
                        debug_failures=debug_failed_cases,
                    )
                st.session_state["phase10_evaluation_report"] = benchmark_report.model_dump(mode="json")
                st.success(f"Benchmark completed: {benchmark_report.metrics.cases_passed}/{benchmark_report.metrics.cases_total} cases passed.")
            except Exception as exc:
                st.error(f"Benchmark execution failed: {type(exc).__name__}: {exc}")

    raw_evaluation = st.session_state.get("phase10_evaluation_report")
    if raw_evaluation:
        st.divider()
        st.markdown("### Latest benchmark results")
        metrics = raw_evaluation.get("metrics", {})
        columns = st.columns(4)
        columns[0].metric("Cases passed", f"{metrics.get('cases_passed', 0)}/{metrics.get('cases_total', 0)}")
        columns[1].metric("Generation success", f"{metrics.get('generation_success_rate', 0.0):.1%}")
        api_rate = metrics.get("api_test_pass_rate")
        columns[2].metric("API test pass rate", f"{api_rate:.1%}" if api_rate is not None else "Not measured")
        rag_recall = metrics.get("average_expected_source_recall_at_k")
        columns[3].metric("RAG expected-source recall@k", f"{rag_recall:.2f}" if rag_recall is not None else "Not measured")

        st.dataframe(
            [
                {
                    "Application": item.get("application_name"),
                    "Status": item.get("status", "").upper(),
                    "API tests": f"{item.get('api_tests_passed', 0)}/{item.get('api_tests_total', 0)}",
                    "RAG source recall@k": (
                        f"{item['expected_source_recall_at_k']:.2f}"
                        if item.get("expected_source_recall_at_k") is not None else "N/A"
                    ),
                    "Duration (s)": round(item.get("end_to_end_seconds", 0.0), 2),
                    "Debugging": item.get("debugging_status", "not_attempted"),
                    "Error": item.get("error") or "",
                }
                for item in raw_evaluation.get("cases", [])
            ],
            use_container_width=True,
            hide_index=True,
        )
        st.markdown("### Metric interpretation")
        st.write(f"**End-to-end success rate:** {metrics.get('end_to_end_success_rate', 0.0):.1%}")
        st.write(f"**Average end-to-end time:** {metrics.get('average_end_to_end_seconds') if metrics.get('average_end_to_end_seconds') is not None else 'Not measured'} seconds")
        st.write(f"**Requirement-understanding accuracy:** {metrics.get('requirement_accuracy_status', 'not_measured')} — {metrics.get('requirement_accuracy_note', '')}")
        if metrics.get("debugging_success_rate") is None:
            st.caption("Debugging success rate is not measured when no selected benchmark case enters the debugging path.")
        with st.expander("Benchmark limitations"):
            for limitation in raw_evaluation.get("limitations", []):
                st.write(f"- {limitation}")

        report_dir = PROJECT_ROOT / "data" / "evaluation" / "reports"
        json_path = Path(raw_evaluation.get("json_path", ""))
        csv_path = Path(raw_evaluation.get("csv_path", ""))
        markdown_path = Path(raw_evaluation.get("markdown_path", ""))
        for path, label, mime in [
            (json_path, "Download benchmark JSON", "application/json"),
            (csv_path, "Download benchmark CSV", "text/csv"),
            (markdown_path, "Download benchmark Markdown report", "text/markdown"),
        ]:
            if path.is_file():
                st.download_button(
                    label, data=path.read_bytes(), file_name=path.name, mime=mime,
                    use_container_width=True, key=f"phase10_{path.suffix[1:]}_download",
                )

        st.markdown("### Human evaluation")
        st.caption("After inspecting a generated application, enter human quality scores. Use 1 = poor and 5 = excellent.")
        case_options = {item.get("case_id"): item.get("application_name") for item in raw_evaluation.get("cases", [])}
        if case_options:
            with st.form("phase10_human_review_form"):
                review_case_id = st.selectbox(
                    "Application to review", list(case_options),
                    format_func=lambda value: case_options[value],
                )
                reviewer_name = st.text_input("Reviewer (optional)")
                score_cols = st.columns(5)
                requirement_match = score_cols[0].select_slider("Requirement match", options=[1, 2, 3, 4, 5], value=3)
                functionality = score_cols[1].select_slider("Functionality", options=[1, 2, 3, 4, 5], value=3)
                usability = score_cols[2].select_slider("Usability", options=[1, 2, 3, 4, 5], value=3)
                readability = score_cols[3].select_slider("Code readability", options=[1, 2, 3, 4, 5], value=3)
                documentation = score_cols[4].select_slider("Documentation", options=[1, 2, 3, 4, 5], value=3)
                review_comments = st.text_area("Comments / observed limitations", max_chars=3000)
                review_submitted = st.form_submit_button("Save human evaluation", use_container_width=True)
            if review_submitted:
                try:
                    review = HumanReview(
                        review_id=uuid4().hex[:12],
                        run_id=raw_evaluation.get("run_id", "unknown"),
                        case_id=review_case_id,
                        reviewer=reviewer_name,
                        requirement_match=requirement_match,
                        functional_completeness=functionality,
                        usability=usability,
                        code_readability=readability,
                        documentation_quality=documentation,
                        comments=review_comments,
                    )
                    saved_review = save_human_review(review)
                    st.success(f"Human evaluation saved. Average score: {review.average_score}/5. File: {saved_review}")
                except Exception as exc:
                    st.error(f"Could not save human evaluation: {exc}")

        human_summary = summarize_human_reviews()
        if human_summary["review_count"]:
            st.caption(
                f"Recorded human reviews: {human_summary['review_count']} · "
                f"Mean score: {human_summary['mean_score']}/5 · "
                f"Per-case scores: {human_summary['by_case']}"
            )

    st.divider()
    st.markdown("### Requirement Agent accuracy comparison")
    st.write(
        "This optional evaluation compares a saved Requirement Agent ApplicationSpec against a curated reference case. "
        "Use a specification produced by an actual Gemini run; deterministic offline benchmark fixtures are not evidence of LLM extraction accuracy."
    )
    saved_analysis_files = list_specification_files()
    if saved_analysis_files:
        saved_analysis_labels = {str(path): path.name for path in saved_analysis_files}
        compare_case = st.selectbox(
            "Reference benchmark case",
            options=[case.case_id for case in get_benchmark_cases()],
            format_func=lambda value: next(case.title for case in get_benchmark_cases() if case.case_id == value),
            key="phase10_requirement_reference_case",
        )
        compare_candidate = st.selectbox(
            "Saved Requirement Agent output",
            options=[str(path) for path in saved_analysis_files],
            format_func=lambda value: saved_analysis_labels[value],
            key="phase10_requirement_candidate_file",
        )
        if st.button("Compare Requirement Agent output", use_container_width=True, key="phase10_compare_requirement"):
            try:
                candidate_spec = ApplicationSpec.model_validate_json(Path(compare_candidate).read_text(encoding="utf-8"))
                reference_case = next(case for case in get_benchmark_cases() if case.case_id == compare_case)
                comparison = compare_requirement_specifications(reference_case, candidate_spec)
                comparison_dir = PROJECT_ROOT / "data" / "evaluation" / "requirement_comparisons"
                comparison_path = save_requirement_comparison(comparison, comparison_dir)
                st.session_state["phase10_requirement_comparison"] = comparison.model_dump(mode="json")
                st.session_state["phase10_requirement_comparison_path"] = str(comparison_path)
            except Exception as exc:
                st.error(f"Requirement comparison failed: {exc}")
        comparison_data = st.session_state.get("phase10_requirement_comparison")
        if comparison_data:
            comp_cols = st.columns(4)
            comp_cols[0].metric("Entity precision", f"{comparison_data.get('entity_precision', 0):.1%}")
            comp_cols[1].metric("Entity recall", f"{comparison_data.get('entity_recall', 0):.1%}")
            comp_cols[2].metric("Field recall", f"{comparison_data.get('field_recall', 0):.1%}")
            comp_cols[3].metric("Feature recall", f"{comparison_data.get('feature_recall', 0):.1%}")
            st.write("**Matched entities:** " + ", ".join(comparison_data.get("matched_entities", [])))
            st.write("**Matched features:** " + ", ".join(comparison_data.get("matched_features", [])))
            st.caption(f"Comparison saved: {st.session_state.get('phase10_requirement_comparison_path', '')}")
    else:
        st.info("No saved requirement specifications are available. Run Requirement Analysis after Gemini quota is available, then compare its saved JSON here.")

    with st.expander("Benchmark methodology and metric definitions"):
        st.markdown(
            """
            - **Generation success rate:** generated project directory and ZIP exist / selected cases.
            - **End-to-end success rate:** project generation, preflight validation and generated API suite all pass / selected cases.
            - **API test pass rate:** passed API cases / executed API cases.
            - **Expected-source recall@k:** expected documentation sources found in the top-k retrieved sources / expected sources for that case.
            - **Retrieval score:** mean cosine similarity from CodeCraft's feature-hashed lexical vector baseline; not a semantic-quality score.
            - **Requirement-understanding accuracy:** not measured by this offline suite because reference specifications are supplied directly.
            - **Debugging success rate:** reported only when at least one case enters the debugging path.
            """
        )

if active_page == "Evaluation":
    st.divider()
    st.caption(
        "CodeCraft validates and executes only reviewed template-generated projects under workspaces/generated. "
        "Phase 6 adds local document retrieval; Phase 7 adds structured automated testing; Phase 8 adds controlled debugging; Phase 9 connects them with LangGraph; Phase 10 adds benchmarking and academic evaluation. "
        "The lexical vector baseline does not require a cloud model, and the runner is not a full security sandbox."
    )


if active_page == "Settings & AI":
    st.subheader("Generative AI configuration")
    statuses = provider_status()
    gemini_col, groq_col = st.columns(2)
    with gemini_col:
        st.markdown("#### Google Gemini")
        if statuses["gemini"]:
            st.success(f"Configured · model `{settings.gemini_model}`")
        else:
            st.warning("API key not configured")
        st.markdown("[Get a Gemini API key](https://aistudio.google.com/app/apikey)")
    with groq_col:
        st.markdown("#### Groq fast backup")
        if statuses["groq"]:
            st.success(f"Configured · model `{settings.groq_model}`")
        else:
            st.info("Not configured yet. Add a Groq key to enable automatic failover when Gemini reaches quota or is unavailable.")
        st.markdown("[Create a Groq API key](https://console.groq.com/keys)")

    st.info(
        "CodeCraft tries Gemini first by default. If Gemini returns quota (429), overload (503) or a timeout, "
        "it immediately moves to Groq when a Groq key is configured. Every provider attempt is bounded; "
        "the total model-request budget is capped by the setting below. No provider retries are stacked."
    )
    with st.form("ai_provider_settings_form"):
        st.markdown("#### Add or change provider keys")
        gemini_key_input = st.text_input(
            "Gemini API key (leave blank to keep the saved key)", type="password", value=""
        )
        groq_key_input = st.text_input(
            "Groq API key (recommended as backup; leave blank to keep the saved key)", type="password", value=""
        )
        gemini_model_input = st.text_input("Gemini model", value=settings.gemini_model)
        groq_model_input = st.text_input("Groq model", value=settings.groq_model)
        provider_order_label = st.selectbox(
            "Provider order",
            ["Gemini first, Groq fallback", "Groq first, Gemini fallback"],
            index=0 if settings.ai_provider_order.startswith("gemini") else 1,
        )
        request_budget = st.slider(
            "Maximum total AI request time (seconds)",
            min_value=8, max_value=15,
            value=int(settings.ai_request_timeout_seconds),
            help="This caps the provider-request budget. It cannot guarantee the model will successfully respond within that time.",
        )
        provider_budget = st.slider(
            "Timeout per provider (seconds)",
            min_value=3, max_value=8,
            value=min(int(settings.ai_provider_timeout_seconds), 8),
        )
        save_settings = st.form_submit_button("Save AI settings", type="primary", use_container_width=True)

    if save_settings:
        updates: dict[str, str] = {
            "GEMINI_MODEL": gemini_model_input.strip() or "gemini-3.8-flash",
            "GROQ_MODEL": groq_model_input.strip() or "openai/gpt-oss-20b",
            "AI_PROVIDER_ORDER": "gemini,groq" if provider_order_label.startswith("Gemini") else "groq,gemini",
            "AI_REQUEST_TIMEOUT_SECONDS": str(request_budget),
            "AI_PROVIDER_TIMEOUT_SECONDS": str(provider_budget),
            "GEMINI_MAX_RETRIES": "0",
        }
        if gemini_key_input.strip():
            updates["GEMINI_API_KEY"] = gemini_key_input.strip()
        if groq_key_input.strip():
            updates["GROQ_API_KEY"] = groq_key_input.strip()
        try:
            _save_local_env(updates)
            st.success("Settings saved locally. Provider configuration has been refreshed.")
            st.rerun()
        except OSError as exc:
            st.error(f"Could not save .env: {exc}")

    st.divider()
    st.markdown("#### Response speed and reliability")
    speed_one, speed_two, speed_three = st.columns(3)
    speed_one.metric("Total request budget", f"{settings.ai_request_timeout_seconds:.0f}s")
    speed_two.metric("Per-provider timeout", f"{settings.ai_provider_timeout_seconds:.1f}s")
    speed_three.metric("Sequential retries", "0")
    st.caption(
        "The 10–15 second target applies to the model request budget, not the entire generation, file-writing, "
        "pytest and application-startup workflow. Network, provider quota and model availability remain external dependencies."
    )
    if st.button("Clear local AI response cache", use_container_width=True):
        removed = clear_ai_cache()
        st.success(f"Removed {removed} cached response(s). The next identical request will call the selected model provider.")

    st.divider()
    st.markdown("#### Recommended demo configuration")
    st.code(
        "GEMINI_API_KEY=your_google_key\n"
        "GROQ_API_KEY=your_groq_key\n"
        "AI_PROVIDER_ORDER=gemini,groq\n"
        "AI_REQUEST_TIMEOUT_SECONDS=13\n"
        "AI_PROVIDER_TIMEOUT_SECONDS=6\n"
        "GEMINI_MAX_RETRIES=0",
        language="bash",
    )
