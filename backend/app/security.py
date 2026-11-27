# Adapted from Hai Dang Nguyen's prototype (loronerol/cos30049_assignment3), spamguard/auth.py.
"""Password hashing, JWT tokens and the current_user / require_admin dependencies."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import Settings
from .errors import ApiError
from .tables import User

# auto_error=False so a missing header gives our own 401 body instead of FastAPI's.
bearer = HTTPBearer(auto_error=False)


@dataclass
class CurrentUser:
    """The signed-in user as read from a valid token."""

    id: int
    username: str
    is_admin: bool


def hash_pw(pw: str, salt: bytes) -> str:
    """PBKDF2-SHA256, 200,000 rounds, returned as hex (as the prototype)."""
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000).hex()


def make_token(user: User, settings: Settings) -> str:
    """Sign a 12-hour HS256 token carrying sub, name and admin."""
    exp = datetime.now(timezone.utc) + timedelta(hours=12)
    claims = {"sub": str(user.id), "name": user.username, "admin": bool(user.is_admin), "exp": exp}
    return jwt.encode(claims, settings.jwt_secret, "HS256")


def current_user(request: Request, cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> CurrentUser:
    """Dependency: decode the bearer token or answer 401."""
    expired = ApiError(401, "Session expired. Please sign in again.")
    if cred is None:
        raise expired
    try:
        p = jwt.decode(cred.credentials, request.app.state.settings.jwt_secret, algorithms=["HS256"])
        return CurrentUser(id=int(p["sub"]), username=p["name"], is_admin=bool(p.get("admin", False)))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise expired


def require_admin(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    """Dependency: like current_user but 403 unless the user is an admin."""
    if not user.is_admin:
        raise ApiError(403, "Admin access required.")
    return user
