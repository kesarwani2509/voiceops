"""Shared test setup: a fresh SQLite file per test and a fake SOP search (no model download)."""

import pytest

from app import sop_store
from app.config import settings
from app.seed import seed


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "db_path", str(tmp_path / "test.db"))
    monkeypatch.setattr(settings, "gemini_api_key", "")  # never call real Gemini in tests
    monkeypatch.setattr(
        sop_store,
        "search",
        lambda query, k=3: [
            {"chunk_id": "01_warranty_and_amc_sla#1", "section": "SLA", "text": ""}
        ],
    )
    seed()
