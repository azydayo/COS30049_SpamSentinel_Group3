"""Health endpoint, shared error shape and ml/ import path checks."""


def test_health_reports_ok(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_unknown_route_uses_error_shape(client):
    r = client.get("/api/nope")
    assert r.status_code == 404
    assert set(r.json()) == {"detail", "field", "rows"}


def test_spamsentinel_ml_importable():
    import app  # noqa: F401  (puts ml/ on the path)
    from spamsentinel_ml.features import FEATURE_NAMES

    assert len(FEATURE_NAMES) == 64
