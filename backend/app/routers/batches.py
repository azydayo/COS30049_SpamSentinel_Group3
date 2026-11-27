"""Batch routes: upload, live scoring stream, triage list, reviews, exports and deletion."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import ApiError
from ..schemas import ReviewBody
from ..security import CurrentUser, current_user
from ..services import batches as svc
from ..services.demo import ensure_demo_batch
from ..tables import Batch, BatchAccount, Review

router = APIRouter(prefix="/api")


def _own_batch(db: Session, batch_id: int, user: CurrentUser) -> Batch:
    """Purge expired batches, then fetch the user's batch; someone else's looks like it does not exist."""
    svc.purge_expired(db)
    batch = db.get(Batch, batch_id)
    if batch is None or batch.user_id != user.id:
        raise ApiError(404, "Batch not found.")
    return batch


def _score_all(db: Session, request: Request, batch: Batch) -> None:
    """Score any unscored rows (the fallback when no event stream was opened)."""
    if batch.status != "done":
        store = request.app.state.models
        loaded = svc.resolve_model(store, db, batch)
        if svc.claim(db, batch.id, loaded.version.id, svc.owner_band(db, batch.id, loaded)):  # a losing caller just returns the current state
            for _ in svc.run_claimed(db, store, batch.id):
                pass


@router.post("/batches")
def upload_batch(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db),
                 user: CurrentUser = Depends(current_user)) -> dict:
    """Validate a CSV and store its good rows unscored; bad rows are listed in rejected_rows."""
    svc.purge_expired(db)
    raw = file.file.read(svc.MAX_BYTES + 1)
    loaded = request.app.state.models.active(db)
    bundle = loaded.bundle
    names = list(bundle["features"])
    parsed = svc.parse_csv(raw, names, bundle["feature_meta"])
    if parsed.rows.empty:
        raise ApiError(422, "No valid rows were found in the file.", rows=parsed.row_errors or None)
    created = datetime.now(timezone.utc).replace(tzinfo=None)
    # The version whose features validated the file scores it too, even if the active model changes before scoring.
    batch = Batch(user_id=user.id, created=created, expires_at=svc.expiry_for(created), total=len(parsed.rows),
                  model_version=loaded.version.id,
                  rejected_json=json.dumps({"rejected_rows": parsed.row_errors, "rejected_total": parsed.rejected_total}))
    batch.accounts = [BatchAccount(row=int(row), account_ref=ref, features_json=json.dumps(vals.to_dict()))
                      for (row, vals), ref in zip(parsed.rows.iterrows(), parsed.account_refs)]
    db.add(batch)
    db.commit()
    return {"id": batch.id, "status": "pending", "total": batch.total, "rejected_rows": parsed.row_errors,
            "rejected_total": parsed.rejected_total, "expires_at": svc.iso(batch.expires_at)}


@router.get("/batches")
def list_batches(request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)) -> list[dict]:
    """The user's batches, newest first, with their progress and counts; the demo user always has the demo batch."""
    svc.purge_expired(db)
    if user.username == "demo":
        try:
            ensure_demo_batch(db, request.app.state.models, request.app.state.settings)
        except ApiError:
            pass  # no model available: list what exists rather than fail the listing
    rows = db.scalars(select(Batch).where(Batch.user_id == user.id).order_by(Batch.created.desc(), Batch.id.desc())).all()
    return [{"id": b.id, "name": b.name, "created": svc.iso(b.created), "status": b.status, **svc.summary(db, b)} for b in rows]


@router.get("/batches/{batch_id}/events")
def batch_events(batch_id: int, request: Request, db: Session = Depends(get_db),
                 user: CurrentUser = Depends(current_user)) -> StreamingResponse:
    """Score the batch and stream `progress` events every 100 rows, then `done` with the summary."""
    batch = _own_batch(db, batch_id, user)
    loaded = svc.resolve_model(request.app.state.models, db, batch)  # a missing model is a 503 before streaming
    engine = request.app.state.engine

    def stream():
        """Format the service's events; it opens its own session since the request's may close early."""
        for event, data in svc.scoring_events(engine, batch_id, request.app.state.models, loaded):
            yield f"event: {event}\ndata: {json.dumps(data)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/batches/{batch_id}/export")
def export_batch(batch_id: int, request: Request, format: Literal["review", "retraining"] = "review",
                 db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)) -> Response:
    """Download the review CSV (default) or the retraining CSV."""
    batch = _own_batch(db, batch_id, user)
    _score_all(db, request, batch)
    text = svc.export_review(batch) if format == "review" else svc.export_retraining(batch)
    return Response(text, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="batch-{batch.id}-{format}.csv"'})


@router.get("/batches/{batch_id}/histogram")
def batch_histogram(batch_id: int, bins: int = Query(20, ge=5, le=50), db: Session = Depends(get_db),
                    user: CurrentUser = Depends(current_user)) -> dict:
    """Score counts per bin and label over every scored row of the batch (no paging)."""
    return svc.histogram(db, _own_batch(db, batch_id, user), bins)


@router.get("/batches/{batch_id}")
def get_batch(batch_id: int, request: Request, label: Literal["likely_spam", "needs_review", "likely_genuine"] | None = None,
              min_score: float | None = None, max_score: float | None = None, max_exclusive: bool = False,
              q: str | None = Query(None, max_length=100), reviewed: bool | None = None,
              decision: Literal["spam", "genuine", "escalate"] | None = None,
              sort: Literal["score_desc", "score_asc", "row"] = "score_desc", page: int = Query(1, ge=1),
              page_size: int = Query(50, ge=1, le=200), db: Session = Depends(get_db),
              user: CurrentUser = Depends(current_user)) -> dict:
    """Scores any unscored rows, then returns the summary and one filtered, sorted page of accounts."""
    batch = _own_batch(db, batch_id, user)
    _score_all(db, request, batch)
    accounts, total = svc.query_accounts(db, batch, label, min_score, max_score, reviewed, sort, page, page_size, q, max_exclusive, decision)
    return {"summary": svc.summary(db, batch), "accounts": accounts, "total_matching": total}


@router.put("/batches/{batch_id}/accounts/{row}/review")
def save_review(batch_id: int, row: int, body: ReviewBody, db: Session = Depends(get_db),
                user: CurrentUser = Depends(current_user)) -> dict:
    """Save or change the decision and notes for one account."""
    batch = _own_batch(db, batch_id, user)
    if not any(a.row == row for a in batch.accounts):
        raise ApiError(404, "Account not found in this batch.")
    review = db.scalar(select(Review).where(Review.batch_id == batch.id, Review.row == row))
    if review is None:
        db.add(Review(batch_id=batch.id, row=row, decision=body.decision, notes=body.notes))
    else:
        review.decision, review.notes = body.decision, body.notes
    db.commit()
    return {"row": row, "decision": body.decision, "notes": body.notes}


@router.delete("/batches/{batch_id}", status_code=204)
def delete_batch(batch_id: int, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)) -> Response:
    """Delete a batch with its accounts and reviews."""
    db.delete(_own_batch(db, batch_id, user))
    db.commit()
    return Response(status_code=204)
