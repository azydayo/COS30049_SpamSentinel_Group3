"""Ready-made example accounts for trying the checker."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import ApiError
from ..security import CurrentUser, current_user

router = APIRouter(prefix="/api")


def _clean(v):
    """NaN is not valid JSON, so a missing value goes out as null."""
    return None if isinstance(v, float) and v != v else v


@router.get("/samples")
def list_samples(request: Request, db: Session = Depends(get_db), _: CurrentUser = Depends(current_user)) -> list[dict]:
    """Sample accounts with only the active model's features."""
    loaded = request.app.state.models.active(db)
    path = request.app.state.settings.registry_path.parent / "sample_accounts.json"
    try:
        samples = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ApiError(503, "The sample accounts are not available right now.")
    names = list(loaded.bundle["features"])
    return [{"sample_id": s["sample_id"], "kind": s["kind"], "source": s["source"], "true_label": s["true_label"],
             "features": {n: _clean(s["features"].get(n)) for n in names}} for s in samples]
