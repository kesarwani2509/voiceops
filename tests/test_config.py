import pytest

from app.config import Settings, check_gemini_model


@pytest.mark.parametrize(
    "name", ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-4.0-pro"]
)
def test_gemini_35_and_newer_allowed(name):
    assert check_gemini_model(name) == name


@pytest.mark.parametrize(
    "name", ["gemini-2.5-flash", "gemini-3.1-flash-lite", "gemini-flash-latest", "gpt-4o", ""]
)
def test_older_or_unknown_models_rejected(name):
    with pytest.raises(ValueError):
        check_gemini_model(name)


def test_default_model_is_35_flash(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert Settings().gemini_model == "gemini-3.5-flash"


def test_bad_model_stops_startup(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    with pytest.raises(ValueError):
        Settings()
