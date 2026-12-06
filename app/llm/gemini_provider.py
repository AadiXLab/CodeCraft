"""Fast, bounded multi-provider structured LLM access for CodeCraft.

Gemini remains the primary provider. Groq is an optional failover provider.
Every response is parsed and validated with the requested Pydantic schema.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.config.settings import PROJECT_ROOT, settings


class GeminiConfigurationError(RuntimeError):
    """Raised when no usable AI provider is configured."""


class GeminiServiceError(RuntimeError):
    """Raised when all configured providers fail or return invalid data."""


ModelT = TypeVar("ModelT", bound=BaseModel)
CACHE_DIR = PROJECT_ROOT / "data" / "ai_cache"
_LAST_INFO: dict[str, Any] = {}
_INFO_LOCK = threading.Lock()


def get_last_ai_info() -> dict[str, Any]:
    """Return non-secret metadata about the most recent AI request."""
    with _INFO_LOCK:
        return dict(_LAST_INFO)


def _record_info(**values: Any) -> None:
    with _INFO_LOCK:
        _LAST_INFO.clear()
        _LAST_INFO.update(values)


def configured_providers() -> list[str]:
    """Return providers in configured order, including only providers with keys."""
    configured = {
        "gemini": bool(settings.gemini_api_key),
        "groq": bool(settings.groq_api_key),
    }
    requested = [part.strip() for part in settings.ai_provider_order.split(",") if part.strip()]
    order = [name for name in requested if name in configured]
    order.extend(name for name in ("gemini", "groq") if name not in order)
    return [name for name in order if configured[name]]


def provider_status() -> dict[str, bool]:
    return {"gemini": bool(settings.gemini_api_key), "groq": bool(settings.groq_api_key)}


def _cache_key(prompt: str, response_model: type[BaseModel], system_instruction: str) -> str:
    payload = {
        "prompt": prompt,
        "system": system_instruction,
        "schema": response_model.model_json_schema(),
        "response_model": response_model.__name__,
        "provider_order": settings.ai_provider_order,
        "gemini_model": settings.gemini_model,
        "groq_model": settings.groq_model,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _read_cache(key: str, response_model: type[ModelT]) -> ModelT | None:
    if not settings.ai_cache_enabled:
        return None
    path = CACHE_DIR / f"{key}.json"
    try:
        return response_model.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError):
        return None


def _write_cache(key: str, result: BaseModel) -> None:
    if not settings.ai_cache_enabled:
        return
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    target = CACHE_DIR / f"{key}.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    temporary.replace(target)


def clear_ai_cache() -> int:
    """Delete locally cached structured model results; return deleted file count."""
    if not CACHE_DIR.exists():
        return 0
    files = list(CACHE_DIR.glob("*.json"))
    for path in files:
        path.unlink(missing_ok=True)
    return len(files)


def _parse_model_output(text: str, response_model: type[ModelT], provider: str) -> ModelT:
    if not text or not text.strip():
        raise GeminiServiceError(f"{provider} returned an empty response.")
    cleaned = text.strip()
    # Tolerate a model wrapping JSON in a markdown code fence.
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    try:
        return response_model.model_validate_json(cleaned)
    except ValidationError as exc:
        raise GeminiServiceError(
            f"{provider} returned JSON that did not pass the CodeCraft schema: {exc}"
        ) from exc


def _call_gemini(
    prompt: str,
    response_model: type[ModelT],
    system_instruction: str,
    timeout_seconds: float,
) -> ModelT:
    if not settings.gemini_api_key:
        raise GeminiConfigurationError("GEMINI_API_KEY is not configured.")
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise GeminiConfigurationError(
            "Google Gen AI SDK is missing. Install requirements.txt to enable Gemini."
        ) from exc

    timeout_ms = max(1000, int(timeout_seconds * 1000))
    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=timeout_ms,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    try:
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=response_model,
                temperature=0.1,
                max_output_tokens=settings.ai_max_output_tokens,
            ),
        )
        return _parse_model_output(response.text or "", response_model, "Gemini")
    finally:
        client.close()


def _call_groq(
    prompt: str,
    response_model: type[ModelT],
    system_instruction: str,
    timeout_seconds: float,
) -> ModelT:
    if not settings.groq_api_key:
        raise GeminiConfigurationError("GROQ_API_KEY is not configured.")
    try:
        from groq import Groq
    except ImportError as exc:
        raise GeminiConfigurationError(
            "Groq SDK is missing. Install it with: python -m pip install groq"
        ) from exc

    client = Groq(
        api_key=settings.groq_api_key,
        timeout=max(1.0, timeout_seconds),
        max_retries=0,
    )
    schema_text = json.dumps(response_model.model_json_schema(), ensure_ascii=False)
    system_text = (
        f"{system_instruction}\n\n"
        "Return exactly one JSON object. Do not use markdown fences or prose. "
        "The JSON must conform to this schema:\n"
        f"{schema_text}"
    )
    try:
        completion = client.chat.completions.create(
            model=settings.groq_model,
            messages=[
                {"role": "system", "content": system_text},
                {"role": "user", "content": prompt + "\n\nReturn only the JSON object."},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_completion_tokens=settings.ai_max_output_tokens,
        )
        content = completion.choices[0].message.content or ""
        return _parse_model_output(content, response_model, "Groq")
    finally:
        client.close()


def _friendly_provider_error(provider: str, exc: Exception) -> str:
    message = str(exc)
    lowered = message.lower()
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if str(status).strip() == "429" or "too_many_requests" in lowered or "rate limit" in lowered:
        return f"{provider} quota/rate limit reached (HTTP 429): {message}"
    if "timeout" in lowered or "timed out" in lowered:
        return f"{provider} request exceeded its time budget: {message}"
    if str(status).strip() == "503" or any(term in lowered for term in ("overloaded", "high demand", "unavailable")):
        return f"{provider} is temporarily unavailable: {message}"
    return f"{provider} request failed: {message}"


def _run_provider(
    provider: str,
    prompt: str,
    response_model: type[ModelT],
    system_instruction: str,
    timeout_seconds: float,
) -> ModelT:
    if provider == "gemini":
        return _call_gemini(prompt, response_model, system_instruction, timeout_seconds)
    if provider == "groq":
        return _call_groq(prompt, response_model, system_instruction, timeout_seconds)
    raise GeminiConfigurationError(f"Unsupported AI provider: {provider}")


def generate_structured_output(
    prompt: str,
    response_model: type[ModelT],
    system_instruction: str,
) -> ModelT:
    """Generate validated JSON with fast failover and a strict total time budget.

    Gemini is tried first by default. If it is out of quota or unavailable, Groq
    is attempted when GROQ_API_KEY is configured. No provider is retried in-loop.
    """
    cache_key = _cache_key(prompt, response_model, system_instruction)
    cached = _read_cache(cache_key, response_model)
    if cached is not None:
        _record_info(provider="cache", model="local-json-cache", elapsed_seconds=0.0, fallback_used=False)
        return cached

    providers = configured_providers()
    if not providers:
        raise GeminiConfigurationError(
            "No AI provider is configured. Add GEMINI_API_KEY or GROQ_API_KEY in CodeCraft Settings."
        )

    started = time.monotonic()
    deadline = started + settings.ai_request_timeout_seconds
    failures: list[str] = []
    attempted: list[str] = []

    for provider in providers:
        remaining = deadline - time.monotonic()
        if remaining <= 0.25:
            failures.append("The total AI request time budget was exhausted.")
            break
        timeout = min(settings.ai_provider_timeout_seconds, remaining)
        attempted.append(provider)
        provider_started = time.monotonic()
        try:
            result = _run_provider(
                provider,
                prompt,
                response_model,
                system_instruction,
                timeout,
            )
            elapsed = time.monotonic() - started
            _write_cache(cache_key, result)
            model_name = settings.gemini_model if provider == "gemini" else settings.groq_model
            _record_info(
                provider=provider,
                model=model_name,
                elapsed_seconds=round(elapsed, 3),
                provider_seconds=round(time.monotonic() - provider_started, 3),
                fallback_used=len(attempted) > 1,
                attempted=attempted,
            )
            return result
        except Exception as exc:
            failures.append(_friendly_provider_error(provider.title(), exc))

    elapsed = time.monotonic() - started
    _record_info(
        provider="unavailable",
        model="",
        elapsed_seconds=round(elapsed, 3),
        fallback_used=len(attempted) > 1,
        attempted=attempted,
    )
    details = "\n".join(f"• {item}" for item in failures)
    has_groq = bool(settings.groq_api_key)
    setup_tip = ""
    if not has_groq:
        setup_tip = (
            "\n\nTo keep Generative AI available when Gemini quota is exhausted, configure a Groq API key "
            "in Settings → AI Providers. Create one at https://console.groq.com/keys."
        )
    raise GeminiServiceError(
        f"AI generation stopped after {elapsed:.1f}s (budget: {settings.ai_request_timeout_seconds:.0f}s).\n{details}{setup_tip}"
    )


def _create_gemini_text_client():
    """Create a small Gemini client for the manual connectivity check."""
    if not settings.gemini_api_key:
        raise GeminiConfigurationError("GEMINI_API_KEY is not configured.")
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise GeminiConfigurationError("Install google-genai to enable Gemini.") from exc
    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=int(settings.ai_provider_timeout_seconds * 1000),
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    return client


def test_ai_connection() -> dict[str, Any]:
    """Test configured providers in order, bounded by the global time budget."""
    started = time.monotonic()
    deadline = started + settings.ai_request_timeout_seconds
    failures: list[str] = []
    for provider in configured_providers():
        remaining = deadline - time.monotonic()
        if remaining <= 0.25:
            break
        timeout = min(settings.ai_provider_timeout_seconds, remaining)
        provider_started = time.monotonic()
        try:
            if provider == "gemini":
                client = _create_gemini_text_client()
                try:
                    response = client.models.generate_content(
                        model=settings.gemini_model,
                        contents="Reply with exactly: CODECRAFT_AI_OK",
                        config={"temperature": 0.0, "max_output_tokens": 16},
                    )
                    output = (response.text or "").strip()
                finally:
                    client.close()
            else:
                if not settings.groq_api_key:
                    raise GeminiConfigurationError("GROQ_API_KEY is not configured.")
                try:
                    from groq import Groq
                except ImportError as exc:
                    raise GeminiConfigurationError("Install groq to enable the Groq backup provider.") from exc
                client = Groq(api_key=settings.groq_api_key, timeout=timeout, max_retries=0)
                try:
                    response = client.chat.completions.create(
                        model=settings.groq_model,
                        messages=[{"role": "user", "content": "Reply with exactly: CODECRAFT_AI_OK"}],
                        max_completion_tokens=16,
                    )
                    output = (response.choices[0].message.content or "").strip()
                finally:
                    client.close()
            elapsed = time.monotonic() - started
            _record_info(
                provider=provider,
                model=settings.gemini_model if provider == "gemini" else settings.groq_model,
                elapsed_seconds=round(elapsed, 3),
                provider_seconds=round(time.monotonic() - provider_started, 3),
                fallback_used=bool(failures),
            )
            return {"ok": bool(output), "provider": provider, "model": settings.gemini_model if provider == "gemini" else settings.groq_model, "elapsed_seconds": round(elapsed, 2), "message": output}
        except Exception as exc:
            failures.append(_friendly_provider_error(provider.title(), exc))
    elapsed = time.monotonic() - started
    _record_info(provider="unavailable", elapsed_seconds=round(elapsed, 3), fallback_used=bool(failures))
    raise GeminiServiceError(
        f"No configured AI provider responded within {elapsed:.1f}s.\n" + "\n".join(failures)
    )


def test_gemini_connection() -> str:
    """Backward-compatible Gemini-only connection test."""
    client = _create_gemini_text_client()
    try:
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents="Reply with exactly: CODECRAFT_GEMINI_OK",
            config={"temperature": 0.0, "max_output_tokens": 16},
        )
        text = (response.text or "").strip()
        if not text:
            raise GeminiServiceError("Gemini returned an empty response.")
        return text
    except Exception as exc:
        raise GeminiServiceError(_friendly_provider_error("Gemini", exc)) from exc
    finally:
        client.close()


def analyze_requirements(user_requirement: str):
    """Backward-compatible Phase 1 entry point (delegates to the agent)."""
    from app.agents.requirement_agent import RequirementAnalysisAgent

    return RequirementAnalysisAgent().run(user_requirement)
