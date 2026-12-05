"""Single checks: create, list own history and delete."""

from __future__ import annotations

import json
from datetime import timezone

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import ApiError
from ..schemas import PredictionBody
from ..security import CurrentUser, current_user
from ..services.calibration import user_cutoff
from ..services.features import ProfileInput, TweetInput, build_features, feature_warnings, to_model_frame
from ..services.scoring import score_row, validate_features
from ..tables import Prediction

router = APIRouter(prefix="/api")

MAX_TWEETS = 200
MAX_TWEET_CHARS = 1000


def check_tweets(body: PredictionBody) -> list:
    """The pasted tweets, refused with a 422 naming `tweets` when there are none, too many, or any is blank or too long.

    Shared with the LLM second opinion, so both endpoints accept exactly the same input.
    """
    tweets = body.tweets or []
    if not 1 <= len(tweets) <= MAX_TWEETS:
        raise ApiError(422, f"Paste between 1 and {MAX_TWEETS} tweets.", field="tweets")
    if any(not t.text.strip() or len(t.text) > MAX_TWEET_CHARS for t in tweets):
        raise ApiError(422, f"Each tweet must be 1 to {MAX_TWEET_CHARS} characters.", field="tweets")
    return tweets


def _profile_features(body: PredictionBody) -> tuple[dict, list[str]]:
    """Validate profile-mode input and build the 64 features plus warnings."""
    if body.profile is None:
        raise ApiError(422, "A profile is required.", field="profile")
    tweets = check_tweets(body)
    p = body.profile
    profile = ProfileInput(p.screen_name, p.followers, p.following, p.posts, p.bio)
    inputs = [TweetInput(t.text, t.repost) for t in tweets]
    return build_features(profile, inputs), feature_warnings(inputs)


@router.post("/predictions")
def create_prediction(body: PredictionBody, request: Request, db: Session = Depends(get_db),
                      user: CurrentUser = Depends(current_user)) -> dict:
    """Score one account with the active model, store the result (no text) and explain it."""
    loaded = request.app.state.models.active(db)
    bundle = loaded.bundle
    names = list(bundle["features"])
    if body.mode == "features":
        if body.features is None:
            raise ApiError(422, "Feature values are required.", field="features")
        values, warnings = validate_features(bundle, body.features), []
    else:
        values, warnings = _profile_features(body)
    row = to_model_frame(values, names)
    result = score_row(bundle, row, cutoff=user_cutoff(db, user.id))
    row_db = Prediction(
        user_id=user.id, model_version=loaded.version.id, input_mode=body.mode,
        spam_score=result["spam_score"], label=result["label"], needs_review=result["needs_review"],
        contributions_json=json.dumps(result["contributions"]),
    )
    db.add(row_db)
    db.commit()
    return {
        "id": row_db.id, "model_version": loaded.version.id, **result,
        "features": {n: (None if row.iloc[0][n] != row.iloc[0][n] else float(row.iloc[0][n])) for n in names},
        "warnings": warnings,
    }


@router.get("/predictions")
def list_predictions(label: str | None = None, db: Session = Depends(get_db),
                     user: CurrentUser = Depends(current_user)) -> list[dict]:
    """The signed-in user's own checks, newest first, optionally filtered by label."""
    q = select(Prediction).where(Prediction.user_id == user.id)
    if label:
        q = q.where(Prediction.label == label)
    rows = db.scalars(q.order_by(Prediction.created.desc(), Prediction.id.desc())).all()
    return [{"id": r.id, "created": r.created.replace(tzinfo=timezone.utc).isoformat(), "model_version": r.model_version,
             "input_mode": r.input_mode, "spam_score": r.spam_score, "label": r.label} for r in rows]


@router.delete("/predictions/{pid}", status_code=204)
def delete_prediction(pid: int, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)) -> Response:
    """Delete one of the user's own checks; someone else's looks like it does not exist."""
    row = db.get(Prediction, pid)
    if row is None or row.user_id != user.id:
        raise ApiError(404, "Check not found.")
    db.delete(row)
    db.commit()
    return Response(status_code=204)
