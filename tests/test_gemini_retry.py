"""Tests for bounded multi-provider AI routing and response caching."""

from types import SimpleNamespace

import pytest
from pydantic import BaseModel

import app.llm.gemini_provider as provider


class MiniSpec(BaseModel):
    title: str
    count: int


def make_settings(**overrides):
    values = {
        "gemini_api_key": "gemini-test-key",
        "gemini_model": "gemini-test-model",
        "groq_api_key": "groq-test-key",
        "groq_model": "groq-test-model",
        "ai_provider_order": "gemini,groq",
        "ai_request_timeout_seconds": 12.0,
        "ai_provider_timeout_seconds": 6.0,
        "ai_max_output_tokens": 1024,
        "ai_cache_enabled": False,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_provider_order_uses_configured_keys(monkeypatch):
    monkeypatch.setattr(provider, "settings", make_settings(groq_api_key=""))
    assert provider.configured_providers() == ["gemini"]

    monkeypatch.setattr(provider, "settings", make_settings(ai_provider_order="groq,gemini"))
    assert provider.configured_providers() == ["groq", "gemini"]


def test_gemini_quota_error_fails_over_to_groq(monkeypatch, tmp_path):
    monkeypatch.setattr(provider, "settings", make_settings())
    monkeypatch.setattr(provider, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(provider, "_call_gemini", lambda *args: (_ for _ in ()).throw(RuntimeError("429 too_many_requests")))
    observed = {}

    def fake_groq(prompt, model, system, timeout):
        observed["timeout"] = timeout
        return MiniSpec(title="Expense Tracker", count=3)

    monkeypatch.setattr(provider, "_call_groq", fake_groq)
    result = provider.generate_structured_output("build expenses", MiniSpec, "system")

    assert result.title == "Expense Tracker"
    assert 0 < observed["timeout"] <= 6.0
    assert provider.get_last_ai_info()["provider"] == "groq"
    assert provider.get_last_ai_info()["fallback_used"] is True


def test_cache_prevents_repeated_provider_requests(monkeypatch, tmp_path):
    monkeypatch.setattr(provider, "settings", make_settings(ai_cache_enabled=True))
    monkeypatch.setattr(provider, "CACHE_DIR", tmp_path)
    calls = {"count": 0}

    def fake_gemini(*args):
        calls["count"] += 1
        return MiniSpec(title="Library", count=4)

    monkeypatch.setattr(provider, "_call_gemini", fake_gemini)
    first = provider.generate_structured_output("build library", MiniSpec, "system")
    second = provider.generate_structured_output("build library", MiniSpec, "system")

    assert first == second
    assert calls["count"] == 1
    assert provider.get_last_ai_info()["provider"] == "cache"

    # A model/provider configuration change must not reuse a stale result.
    provider.settings.gemini_model = "another-gemini-model"
    provider.generate_structured_output("build library", MiniSpec, "system")
    assert calls["count"] == 2


def test_no_provider_configured_returns_actionable_error(monkeypatch):
    monkeypatch.setattr(
        provider,
        "settings",
        make_settings(gemini_api_key="", groq_api_key=""),
    )
    with pytest.raises(provider.GeminiConfigurationError, match="No AI provider is configured"):
        provider.generate_structured_output("prompt", MiniSpec, "system")


def test_gemini_quota_error_message_is_not_mislabelled_as_overload():
    message = provider._friendly_provider_error(
        "Gemini", RuntimeError("429 rate limit exceeded; too_many_requests")
    )
    assert "quota/rate limit reached" in message
    assert "429" in message


def test_groq_uses_bounded_completion_tokens_and_validates_json(monkeypatch):
    import sys
    import types

    monkeypatch.setattr(provider, "settings", make_settings(ai_max_output_tokens=777))
    observed = {}

    class FakeGroqClient:
        def __init__(self, **kwargs):
            observed["client_kwargs"] = kwargs
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            observed["request_kwargs"] = kwargs
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"title":"Generated","count":2}')
                    )
                ]
            )

        def close(self):
            observed["closed"] = True

    fake_module = types.ModuleType("groq")
    fake_module.Groq = FakeGroqClient
    monkeypatch.setitem(sys.modules, "groq", fake_module)

    result = provider._call_groq("create a small app", MiniSpec, "system", 4.0)

    assert result == MiniSpec(title="Generated", count=2)
    assert observed["request_kwargs"]["max_completion_tokens"] == 777
    assert "max_tokens" not in observed["request_kwargs"]
    assert observed["client_kwargs"]["timeout"] == 4.0
    assert observed["client_kwargs"]["max_retries"] == 0
    assert observed["closed"] is True
