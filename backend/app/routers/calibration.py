"""Calibration route: a labelled CSV in, a suggested cutoff out."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from ..db import get_db
from ..security import CurrentUser, current_user
from ..services import batches as batch_svc
from ..services.calibration import calibrate

router = APIRouter(prefix="/api")


@router.post("/calibration")
def post_calibration(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db),
                     _: CurrentUser = Depends(current_user)) -> dict:
    """Score a labelled CSV with the active model and suggest the cutoff keeping false alarms at or under 10%."""
    raw = file.file.read(batch_svc.MAX_BYTES + 1)
    return calibrate(raw, request.app.state.models.active(db).bundle)
