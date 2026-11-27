"""Model registry tests: the active model, the version list, switching and the missing-file case."""

import json
import shutil

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.main import create_app
from app.services.registry import ModelStore


def _entry(vid: str, file: str, status: str = "passed") -> dict:
    """A registry entry with just the fields the app reads."""
    return {"id": vid, "file": file, "model_name": "LogisticRegression", "created": "2026-11-01",
            "n_features": 38, "status": status, "reasons": [] if status == "passed" else ["too weak"], "scores": {}}


def _app_client(registry_path) -> TestClient:
    """A client whose app reads the given registry file."""
    settings = Settings(database_url="sqlite+pysqlite:///:memory:", registry_path=registry_path)
    app = create_app(settings, engine_kwargs={"poolclass": StaticPool, "connect_args": {"check_same_thread": False}})
    return TestClient(app)


def _login(c: TestClient, username: str = "demo", password: str = "spamsentinel-demo") -> dict:
    """Auth header for the demo admin (default) or a given user."""
    r = c.post("/api/login", json={"username": username, "password": password})
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def two_version_client(tmp_path):
    """Registry with the real bundle as a2-final plus a rejected copy."""
    from pathlib import Path
    real = Path(__file__).resolve().parents[2] / "models" / "spamsentinel_final.joblib"
    shutil.copy(real, tmp_path / "a.joblib")
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"versions": [_entry("a2-final", "a.joblib"), _entry("bad", "a.joblib", "rejected")]}))
    with _app_client(reg) as c:
        yield c


def test_final_bundle_meets_contract():
    """The shipped A2 bundle satisfies the registry contract (also covered in ml/tests)."""
    from pathlib import Path
    from spamsentinel_ml.export import load_bundle
    from spamsentinel_ml.registry import contract_problems
    root = Path(__file__).resolve().parents[2]
    assert contract_problems(load_bundle(root / "models" / "spamsentinel_final.joblib")) == []


def test_get_model_lists_38_features_and_default_band(client):
    """/api/model describes the active model: 38 features and the 0.35-0.65 review band."""
    r = client.get("/api/model", headers=_login(client))
    assert r.status_code == 200
    body = r.json()
    assert len(body["features"]) == 38
    assert body["review_band"] == {"low": 0.35, "high": 0.65}
    assert body["version"] == "a2-final"
    assert body["user_cutoff"] is None


def test_get_model_exposes_per_class_reference_quartiles(client):
    """/api/model carries the reference quartiles per feature and class, for the comparison box plot."""
    body = client.get("/api/model", headers=_login(client)).json()
    assert set(body["reference"]) == {f["name"] for f in body["features"]}
    ref = body["reference"]["followers_count"]
    for cls in ("spam", "genuine"):
        assert {"p10", "q1", "median", "q3", "p90"} <= set(ref[cls])


def test_models_lists_a2_final_active(client):
    """/api/models lists a2-final as passed and active."""
    r = client.get("/api/models", headers=_login(client))
    assert r.status_code == 200
    row = next(v for v in r.json() if v["id"] == "a2-final")
    assert row["status"] == "passed" and row["active"] is True


def test_switch_to_rejected_version_is_409(two_version_client):
    """A rejected version cannot become active."""
    c = two_version_client
    r = c.put("/api/models/active", json={"version": "bad"}, headers=_login(c))
    assert r.status_code == 409
    assert c.get("/api/model", headers=_login(c)).json()["version"] == "a2-final"


def test_switch_needs_admin_403(client):
    """A normal user cannot switch the active model."""
    client.post("/api/register", json={"username": "alice", "password": "secret123"})
    r = client.put("/api/models/active", json={"version": "a2-final"}, headers=_login(client, "alice", "secret123"))
    assert r.status_code == 403


def test_missing_model_file_gives_503_and_health_says_not_loaded(tmp_path):
    """A registry pointing at a missing file still starts; the model route is 503 and health says not loaded."""
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"versions": [_entry("ghost", "nope.joblib")]}))
    with _app_client(reg) as c:
        assert c.get("/api/health").json() == {"status": "ok", "model_loaded": False}
        r = c.get("/api/model", headers=_login(c))
        assert r.status_code == 503
        assert set(r.json()) == {"detail", "field", "rows"}


def test_switch_persists_in_database(two_version_client):
    """After a switch, a brand-new ModelStore on the same database sees the new active id."""
    c = two_version_client
    shutil.copy(c.app.state.settings.registry_path.parent / "a.joblib", c.app.state.settings.registry_path.parent / "b.joblib")
    reg = c.app.state.settings.registry_path
    reg.write_text(json.dumps({"versions": [_entry("a2-final", "a.joblib"), _entry("second", "b.joblib")]}))
    r = c.put("/api/models/active", json={"version": "second"}, headers=_login(c))
    assert r.status_code == 200
    with Session(c.app.state.engine) as db:
        assert ModelStore(c.app.state.settings).active(db).version.id == "second"


def test_active_model_env_pointing_at_rejected_version_is_503(tmp_path):
    """ACTIVE_MODEL naming a rejected version is not served."""
    from pathlib import Path
    shutil.copy(Path(__file__).resolve().parents[2] / "models" / "spamsentinel_final.joblib", tmp_path / "a.joblib")
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"versions": [_entry("a2-final", "a.joblib"), _entry("bad", "a.joblib", "rejected")]}))
    settings = Settings(database_url="sqlite+pysqlite:///:memory:", registry_path=reg, active_model="bad")
    app = create_app(settings, engine_kwargs={"poolclass": StaticPool, "connect_args": {"check_same_thread": False}})
    with TestClient(app) as c:
        assert c.get("/api/health").json()["model_loaded"] is False
        assert c.get("/api/model", headers=_login(c)).status_code == 503


def test_bundle_missing_required_key_is_503_naming_the_key(tmp_path):
    """A bundle without review_band is refused at load: 503, health not loaded."""
    import joblib
    from pathlib import Path
    from spamsentinel_ml.export import load_bundle
    bundle = load_bundle(Path(__file__).resolve().parents[2] / "models" / "spamsentinel_final.joblib")
    del bundle["review_band"]
    joblib.dump(bundle, tmp_path / "broken.joblib")
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"versions": [_entry("broken", "broken.joblib")]}))
    with _app_client(reg) as c:
        assert c.get("/api/health").json()["model_loaded"] is False
        r = c.get("/api/model", headers=_login(c))
        assert r.status_code == 503
        assert "review_band" in r.json()["detail"]
