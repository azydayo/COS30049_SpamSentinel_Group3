"""Shared pytest fixtures: an app wired to a throwaway in-memory database."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.main import create_app


@pytest.fixture
def client():
    """TestClient on a fresh app; StaticPool keeps one in-memory SQLite shared across threads."""
    settings = Settings(database_url="sqlite+pysqlite:///:memory:")
    app = create_app(settings, engine_kwargs={"poolclass": StaticPool, "connect_args": {"check_same_thread": False}})
    with TestClient(app) as c:
        yield c
