"""Liveness endpoint, also reports whether a model bundle is loaded."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import ApiError

router = APIRouter(prefix="/api")


@router.get("/health")
def health(request: Request, db: Session = Depends(get_db)) -> dict:
    """Return ok; model_loaded is true when the active model loads."""
    try:
        request.app.state.models.active(db)
        loaded = True
    except ApiError:
        loaded = False
    return {"status": "ok", "model_loaded": loaded}
