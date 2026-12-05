"""The optional LLM second opinion: its status, and a score for one account from its bio and tweets."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import ApiError
from ..schemas import PredictionBody
from ..security import CurrentUser, current_user
from ..services.calibration import user_cutoff
from ..services.explainer import band_for, label_for
from .predictions import check_tweets

router = APIRouter(prefix="/api")


@router.get("/llm")
def llm_status(request: Request, _: CurrentUser = Depends(current_user)) -> dict:
    """Whether the LLM can give a second opinion on this server, and if not, why."""
    return request.app.state.llm.status()


@router.post("/llm/score")
def llm_score(body: PredictionBody, request: Request, db: Session = Depends(get_db),
              user: CurrentUser = Depends(current_user)) -> dict:
    """The LLM's P(spam) for one account, labelled with the same band as the main model. Nothing is stored."""
    if body.mode != "profile":
        raise ApiError(422, "The LLM reads the bio and tweets, so it needs the Profile and tweets input.", field="mode")
    if body.profile is None:
        raise ApiError(422, "A profile is required.", field="profile")
    tweets = check_tweets(body)
    result = request.app.state.llm.score(body.profile.bio, [t.text for t in tweets])
    # The same band as a check by this user, so the two labels can be compared directly.
    bundle = request.app.state.models.active(db).bundle
    band = band_for(user_cutoff(db, user.id), bundle["review_band"])
    return {**result, "label": label_for(result["spam_score"], band),
            "review_band": {"low": band[0], "high": band[1]}}
