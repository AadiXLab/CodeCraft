"""Runtime settings for CodeCraft. Values are refreshed after local settings edits."""

import os
from dataclasses import dataclass, fields
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / ".env"
load_dotenv(ENV_PATH, override=True)


def _bounded_float(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


@dataclass
class Settings:
    """Small mutable settings object so the local Settings screen can refresh it."""

    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
    groq_api_key: str = os.getenv("GROQ_API_KEY", "").strip()
    groq_model: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
    ai_provider_order: str = os.getenv("AI_PROVIDER_ORDER", "gemini,groq").strip().lower()
    ai_request_timeout_seconds: float = _bounded_float("AI_REQUEST_TIMEOUT_SECONDS", 13.0, 3.0, 15.0)
    ai_provider_timeout_seconds: float = _bounded_float("AI_PROVIDER_TIMEOUT_SECONDS", 6.0, 2.0, 8.0)
    ai_max_output_tokens: int = max(512, min(8192, int(os.getenv("AI_MAX_OUTPUT_TOKENS", "4096"))))
    ai_cache_enabled: bool = os.getenv("AI_CACHE_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
    gemini_max_retries: int = 0  # No sequential retries: keep AI calls bounded and fail over instead.
    gemini_retry_base_seconds: float = 0.1


settings = Settings()


def reload_settings() -> Settings:
    """Reload .env into the same settings object so existing imports see updates."""
    load_dotenv(ENV_PATH, override=True)
    fresh = Settings()
    for field in fields(Settings):
        setattr(settings, field.name, getattr(fresh, field.name))
    return settings
