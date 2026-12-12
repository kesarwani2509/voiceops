import pytest
from google.genai import errors

from app import agent as agent_module
from app.config import settings


@pytest.fixture(autouse=True)
def reset_blocks(monkeypatch):
    agent_module._blocked_until.clear()
    monkeypatch.setattr(settings, "gemini_model", "gemini-3.6-flash")
    monkeypatch.setattr(settings, "gemini_fallback_models", "gemini-3.5-flash")


def quota_error():
    return errors.ClientError(429, {"error": {"message": "quota"}})


def test_falls_back_to_next_model_on_429():
    def call(model):
        if model == "gemini-3.6-flash":
            raise quota_error()
        return model

    assert agent_module.call_with_fallback(call) == "gemini-3.5-flash"


def test_blocked_model_is_skipped_next_time():
    calls = []

    def call(model):
        calls.append(model)
        if model == "gemini-3.6-flash":
            raise quota_error()
        return model

    agent_module.call_with_fallback(call)
    agent_module.call_with_fallback(call)
    assert calls == ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash"]


def test_all_models_exhausted_raises_friendly_error():
    def call(model):
        raise quota_error()

    with pytest.raises(agent_module.QuotaExceededError):
        agent_module.call_with_fallback(call)


def test_other_api_errors_are_not_swallowed():
    def call(model):
        raise errors.ClientError(400, {"error": {"message": "bad"}})

    with pytest.raises(errors.ClientError):
        agent_module.call_with_fallback(call)


def test_model_chain_has_no_duplicates(monkeypatch):
    monkeypatch.setattr(settings, "gemini_model", "gemini-3.5-flash")
    assert settings.model_chain() == ["gemini-3.5-flash"]
