"""Settings route: save or clear the signed-in user's cutoff."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..security import CurrentUser, current_user
from ..services.calibration import set_user_cutoff
from ..services.explainer import band_for

router = APIRouter(prefix="/api")


class SettingsBody(BaseModel):
    """The cutoff, 0.05 to 0.95, or null to go back to the model's own band."""

    cutoff: float | None = Field(ge=0.05, le=0.95)


@router.put("/settings")
def put_settings(body: SettingsBody, request: Request, db: Session = Depends(get_db),
                 user: CurrentUser = Depends(current_user)) -> dict:
    """Save the user's cutoff and return it with the review band it gives."""
    set_user_cutoff(db, user.id, body.cutoff)
    low, high = band_for(body.cutoff, request.app.state.models.active(db).bundle["review_band"])
    return {"cutoff": body.cutoff, "review_band": {"low": low, "high": high}}
