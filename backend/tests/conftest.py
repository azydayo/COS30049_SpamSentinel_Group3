"""Shared pytest fixtures: an app wired to a throwaway in-memory database."""

import os

# Before app.main is imported: its module-level app reads the environment, and the tests must never start
# loading the real LLM in the background (test_llm.py builds its own LLM services with a fake model).
os.environ["LLM"] = "off"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture
def client():
    """TestClient on a fresh app; StaticPool keeps one in-memory SQLite shared across threads."""
    settings = Settings(database_url="sqlite+pysqlite:///:memory:")
    app = create_app(settings, engine_kwargs={"poolclass": StaticPool, "connect_args": {"check_same_thread": False}})
    with TestClient(app) as c:
        yield c
