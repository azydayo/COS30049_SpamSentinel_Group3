"""Metrics route: the active model's recorded scores for the Insights page."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..security import CurrentUser, current_user

router = APIRouter(prefix="/api")


@router.get("/metrics")
def get_metrics(request: Request, db: Session = Depends(get_db), _: CurrentUser = Depends(current_user)) -> dict:
    """Version id and held-out / leave-one-dataset-out scores of the active registry entry."""
    v = request.app.state.models.active(db).version
    return {"version": v.id, "scores": v.scores}
