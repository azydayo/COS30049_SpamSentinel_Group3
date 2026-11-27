"""Request bodies shared by the scoring routes."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ProfileBody(BaseModel):
    """Profile fields typed in for the account being checked."""

    screen_name: str = Field(min_length=1, max_length=50)
    followers: int = Field(ge=0)
    following: int = Field(ge=0)
    posts: int = Field(ge=0)
    bio: str = Field(default="", max_length=160)


class TweetBody(BaseModel):
    """One pasted tweet; length is checked in the route so the error names "tweets"."""

    text: str
    repost: bool = False


class PredictionBody(BaseModel):
    """A single check, either from a profile with tweets or from raw feature values."""

    mode: Literal["profile", "features"]
    profile: ProfileBody | None = None
    tweets: list[TweetBody] | None = None
    features: dict[str, Any] | None = None


class ReviewBody(BaseModel):
    """A moderator's decision on one batch account, with optional notes (500 characters at most)."""

    decision: Literal["spam", "genuine", "escalate"]
    notes: str = Field(default="", max_length=500)
