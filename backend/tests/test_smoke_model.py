"""Model-agnostic smoke test run by the promotion check against whichever model is active.

Everything is read from the active bundle (features, medians, typical ranges), so a new model
needs no edits here. The app starts from REGISTRY_PATH and ACTIVE_MODEL like a real deployment.
"""

import random

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.main import create_app

LABELS = {"likely_spam", "needs_review", "likely_genuine"}


@pytest.fixture(scope="module")
def smoke():
    """A client on an in-memory database, with registry and active model taken from the environment."""
    settings = get_settings()
    settings.database_url = "sqlite+pysqlite:///:memory:"
    app = create_app(settings, engine_kwargs={"poolclass": StaticPool, "connect_args": {"check_same_thread": False}})
    with TestClient(app) as c:
        token = c.post("/api/login", json={"username": "demo", "password": settings.demo_password}).json()["token"]
        with Session(app.state.engine) as db:
            bundle = app.state.models.active(db).bundle
        yield c, {"Authorization": f"Bearer {token}"}, bundle


def test_health_reports_model_loaded(smoke):
    """The active bundle loaded and met the contract."""
    c, _, _ = smoke
    assert c.get("/api/health").json()["model_loaded"] is True


def test_model_endpoint_returns_the_bundles_features(smoke):
    """GET /api/model lists exactly the active bundle's features."""
    c, h, bundle = smoke
    body = c.get("/api/model", headers=h).json()
    assert [m["name"] for m in body["features"]] == list(bundle["features"])


def test_features_mode_check_with_train_medians_gets_a_label(smoke):
    """One check built from the bundle's train medians returns one of the three labels."""
    c, h, bundle = smoke
    values = {m["name"]: m["train_median"] for m in bundle["feature_meta"]}
    r = c.post("/api/predictions", json={"mode": "features", "features": values}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["label"] in LABELS


def test_small_batch_of_synthetic_rows_scores(smoke):
    """Five synthetic rows inside the typical ranges upload and score."""
    c, h, bundle = smoke
    rnd = random.Random(7)
    meta = bundle["feature_meta"]
    lines = [",".join(m["name"] for m in meta)]
    for _ in range(5):
        cells = []
        for m in meta:
            lo, hi = m["typical_range"]["p01"], m["typical_range"]["p99"]
            v = float(rnd.randint(0, 1)) if m["binary"] else rnd.uniform(lo, hi)
            cells.append(str(round(v) if m["integer"] and not m["binary"] else v))
        lines.append(",".join(cells))
    up = c.post("/api/batches", files={"file": ("smoke.csv", "\n".join(lines).encode(), "text/csv")}, headers=h)
    assert up.status_code == 200, up.text
    bid = up.json()["id"]
    with c.stream("GET", f"/api/batches/{bid}/events", headers=h) as r:
        assert "event: done" in "".join(r.iter_text())
    summary = c.get(f"/api/batches/{bid}", headers=h).json()["summary"]
    assert summary["scored"] == 5 and sum(summary["counts"].values()) == 5
