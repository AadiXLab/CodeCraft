"""CodeCraft Requirement Analysis Agent.

This is a real agent component: it has a defined responsibility, instructions,
input validation, a structured LLM call, post-processing, and a typed output.
It is intentionally independent of LangGraph so it can be tested and reused.
"""

from collections.abc import Callable

from pydantic import BaseModel

from app.llm.gemini_provider import generate_structured_output
from app.schemas.requirement_analysis import ApplicationSpec


SYSTEM_INSTRUCTION = """
You are CodeCraft's Requirement Analysis Agent.

Your task is to analyze a user's natural-language description of a SMALL web
application and convert it into a complete, implementation-ready requirement
specification. The application will later be generated using Python, FastAPI,
HTML/CSS/JavaScript and SQLite.

Rules:
1. Keep the proposal feasible for one undergraduate developer and a small CRUD app.
2. Extract only requirements supported by the user's description or clearly
   necessary for the stated purpose.
3. Do not silently invent features, user roles, authentication, integrations,
   payments, deployment or complex business rules.
4. Put uncertain details in assumptions and open_questions.
5. Give each functional requirement a stable ID such as FR-01 and add observable
   acceptance criteria that can later be used by an automated testing agent.
6. Model stored data as entities with typed fields. Use only these field types:
   string, text, integer, number, boolean, date, datetime.
7. Use snake_case field names. Avoid duplicate entity or field names.
8. Relationships and page related_entities must refer to entities that exist
   in data_entities.
9. Keep page definitions simple and tie them to the relevant data entities.
10. If the user did not request login, authentication.required must be false.
11. Do not produce source code, SQL, API implementations or a full architecture.
    Those are responsibilities of later CodeCraft stages.
12. Use concise, clear language suitable for a student project and viva.
""".strip()


class RequirementAnalysisAgent:
    """Analyze natural-language requirements into a validated ApplicationSpec."""

    def __init__(
        self,
        llm_call: Callable[[str, type[BaseModel], str], BaseModel] | None = None,
    ) -> None:
        # Dependency injection lets us test the agent without making API calls.
        self._llm_call = llm_call or generate_structured_output

    def run(self, user_requirement: str) -> ApplicationSpec:
        """Run requirement analysis and return a validated application spec."""
        requirement = user_requirement.strip()
        if len(requirement) < 20:
            raise ValueError("Please describe the application in at least 20 characters.")
        if len(requirement) > 4000:
            raise ValueError("Please keep the requirement below 4,000 characters.")

        prompt = self._build_prompt(requirement)
        result = self._llm_call(prompt, ApplicationSpec, SYSTEM_INSTRUCTION)

        # The original request must come from the user, not from generated text.
        # This gives later workflow nodes a trustworthy source requirement.
        result.source_requirement = requirement

        # Fill functional requirements from concise features if Gemini omits them.
        if not result.functional_requirements and result.core_features:
            from app.schemas.requirement_analysis import FunctionalRequirement

            result.functional_requirements = [
                FunctionalRequirement(
                    requirement_id=f"FR-{index:02d}",
                    description=feature,
                    priority="must",
                    acceptance_criteria=[feature],
                )
                for index, feature in enumerate(result.core_features, start=1)
            ]

        return result

    @staticmethod
    def _build_prompt(requirement: str) -> str:
        return (
            "Analyze the following application request and populate every field "
            "in the supplied ApplicationSpec JSON schema. Use empty lists when "
            "there is no supported information; do not guess.\n\n"
            "USER APPLICATION REQUIREMENT:\n"
            f"{requirement}\n\n"
            "Return a specification only. Do not write code or SQL."
        )


def analyze_requirements(user_requirement: str) -> ApplicationSpec:
    """Backwards-compatible function used by the Phase 1 Streamlit page."""
    return RequirementAnalysisAgent().run(user_requirement)
