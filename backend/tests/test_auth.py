"""Sign-in tests: register, login, token expiry, demo user and the admin guard."""

from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends

from app.security import CurrentUser, current_user, require_admin

CREDS = {"username": "alice", "password": "secret123"}


def test_register_returns_token_not_admin(client):
    """A new account gets a token and is a normal (non-admin) user."""
    r = client.post("/api/register", json=CREDS)
    assert r.status_code == 200
    body = r.json()
    assert body["username"] == "alice"
    assert body["is_admin"] is False
    assert body["token"]


def test_duplicate_username_is_409(client):
    """Registering the same username twice is refused with a clear message."""
    client.post("/api/register", json=CREDS)
    r = client.post("/api/register", json=CREDS)
    assert r.status_code == 409
    assert r.json()["detail"] == "That username is taken."


def test_wrong_password_is_401(client):
    """A wrong password does not sign in."""
    client.post("/api/register", json=CREDS)
    r = client.post("/api/login", json={**CREDS, "password": "nope-nope"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Wrong username or password."


def test_short_password_is_422_with_field_password(client):
    """Validation errors name the offending field."""
    r = client.post("/api/register", json={"username": "alice", "password": "123"})
    assert r.status_code == 422
    assert r.json()["field"] == "password"


def test_expired_token_is_401(client):
    """A token whose exp is in the past is rejected by current_user."""
    settings = client.app.state.settings

    @client.app.get("/api/_whoami")
    def whoami(user: CurrentUser = Depends(current_user)):
        return {"username": user.username}

    expired = jwt.encode(
        {"sub": "1", "name": "alice", "admin": False, "exp": datetime.now(timezone.utc) - timedelta(hours=1)},
        settings.jwt_secret,
        "HS256",
    )
    r = client.get("/api/_whoami", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Session expired. Please sign in again."


def test_demo_user_is_admin_and_can_log_in(client):
    """The seeded demo user signs in with the configured password and is admin."""
    settings = client.app.state.settings
    r = client.post("/api/login", json={"username": "demo", "password": settings.demo_password})
    assert r.status_code == 200
    assert r.json()["is_admin"] is True


def test_require_admin_refuses_normal_user_403(client):
    """A normal user is refused on an admin-only route; the demo admin is allowed."""
    settings = client.app.state.settings

    @client.app.get("/api/_admin_only")
    def admin_only(user: CurrentUser = Depends(require_admin)):
        return {"ok": True}

    token = client.post("/api/register", json=CREDS).json()["token"]
    r = client.get("/api/_admin_only", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403
    admin = client.post("/api/login", json={"username": "demo", "password": settings.demo_password}).json()["token"]
    assert client.get("/api/_admin_only", headers={"Authorization": f"Bearer {admin}"}).status_code == 200
