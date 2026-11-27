"""Register and login routes, ported from the prototype onto SQLAlchemy."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import ApiError
from ..security import hash_pw, make_token
from ..tables import User

router = APIRouter(prefix="/api")


class Creds(BaseModel):
    """Request body for register and login."""

    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=6, max_length=128)


def _session(user: User, request: Request) -> dict:
    """The response shared by register and login."""
    return {"token": make_token(user, request.app.state.settings), "username": user.username, "is_admin": user.is_admin}


@router.post("/register")
def register(c: Creds, request: Request, db: Session = Depends(get_db)) -> dict:
    """Create a normal account and sign it in; 409 if the username exists."""
    salt = secrets.token_bytes(16)
    user = User(username=c.username, pw=hash_pw(c.password, salt), salt=salt.hex(), is_admin=False)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "That username is taken.", field="username")
    return _session(user, request)


@router.post("/login")
def login(c: Creds, request: Request, db: Session = Depends(get_db)) -> dict:
    """Check the password in constant time and return a token, else 401."""
    user = db.scalar(select(User).where(User.username == c.username))
    if user is None or not secrets.compare_digest(user.pw, hash_pw(c.password, bytes.fromhex(user.salt))):
        raise ApiError(401, "Wrong username or password.")
    return _session(user, request)
