"""Model endpoints: the active model's description, the version list and the admin switch."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..services.calibration import user_cutoff
from ..services.explainer import band_for
from ..security import CurrentUser, current_user, require_admin

router = APIRouter(prefix="/api")


class SwitchBody(BaseModel):
    """Request body for switching the active model."""

    version: str


@router.get("/model")
def get_model(request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)) -> dict:
    """Describe the active model: features, per-class reference quartiles, the user's effective review band, threshold and the user's cutoff."""
    loaded = request.app.state.models.active(db)
    b = loaded.bundle
    cutoff = user_cutoff(db, user.id)
    low, high = band_for(cutoff, b["review_band"])
    return {
        "version": loaded.version.id,
        "model_name": b["model_name"],
        "features": b["feature_meta"],
        "reference": b["reference"],
        "review_band": {"low": low, "high": high},
        "threshold": b["threshold"],
        "user_cutoff": cutoff,
    }


@router.get("/models")
def list_models(request: Request, db: Session = Depends(get_db), _: CurrentUser = Depends(current_user)) -> list[dict]:
    """Every registry version with its status, reasons, scores and whether it is active."""
    store = request.app.state.models
    active = store.active_id(db)
    return [{**asdict(v), "active": v.id == active} for v in store.versions()]


@router.put("/models/active")
def switch_active(body: SwitchBody, request: Request, db: Session = Depends(get_db),
                  _: CurrentUser = Depends(require_admin)) -> dict:
    """Admin only: make a passed version the active one."""
    request.app.state.models.set_active(db, body.version)
    return {"active": body.version}
