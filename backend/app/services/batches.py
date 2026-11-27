"""Batches: CSV reading and validation, scoring, triage queries, expiry and the two CSV exports."""

from __future__ import annotations

import csv
import io
import json
import math
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from ..errors import ApiError
from .calibration import user_cutoff
from .explainer import band_for, explain, label_for
from .registry import LoadedModel, ModelStore
from .scoring import check_feature_value
from ..tables import Batch, BatchAccount, Review

MAX_BYTES = 4 * 1024 * 1024
CHUNK = 100  # rows scored (and one progress event sent) at a time
MAX_REJECTED = 100  # row errors kept and returned; the full count is rejected_total
STALE_CLAIM_SECONDS = 60  # a scoring claim older than this may be taken over
STREAM_WAIT_SECONDS = 120  # how long a losing stream waits for the winner
POLL_SECONDS = 0.2
GROUPED = re.compile(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$")  # thousands grouping, e.g. 1,234.5
LABELS = ("likely_spam", "needs_review", "likely_genuine")
DECISIONS = ("spam", "genuine", "escalate")


@dataclass
class ParsedCsv:
    """Valid rows (index = 1-based data row number), their account_refs and one error per bad cell."""

    rows: pd.DataFrame
    account_refs: list[str | None]
    row_errors: list[dict]  # capped at MAX_REJECTED
    rejected_total: int = 0
    labels: list[int] | None = None  # 0/1 per valid row, only when a label column was required


def _number(cell: str, delim: str) -> float:
    """Parse a cell: a comma is a decimal point in ';' files and a thousands separator in ',' files."""
    s = cell.strip()
    if "," in s:
        if delim == ";" and s.count(",") == 1 and "." not in s:
            s = s.replace(",", ".")
        elif delim == "," and GROUPED.match(s):
            s = s.replace(",", "")
        else:
            raise ValueError("misplaced comma")
    if not s or "_" in s:
        raise ValueError("empty or not a number")
    v = float(s)
    if not math.isfinite(v):
        raise ValueError("not finite")
    return v


def parse_csv(raw: bytes, model_features: list[str], feature_meta: list[dict] | None = None,
              need_label: bool = False) -> ParsedCsv:
    """Read an uploaded CSV (BOM, comma or semicolon, blank lines, extra columns); 413 too big, 422 missing columns.

    need_label also requires a `label` column of 0 or 1 (calibration files); a bad label rejects that row."""
    if len(raw) > MAX_BYTES:
        raise ApiError(413, "The file is larger than 4 MB.", field="file")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ApiError(422, "The file is not UTF-8 text. Save it as CSV (UTF-8) and try again.", field="file")
    first = text.split("\n", 1)[0]
    delim = ";" if first.count(";") > first.count(",") else ","
    try:
        records = list(csv.reader(io.StringIO(text), delimiter=delim))
    except csv.Error:  # e.g. a quoted cell over the csv module's 131,072-character limit
        raise ApiError(422, "The file could not be read as CSV: a cell is too long or a quote is not closed. "
                            "Check the file and try again.", field="file")
    if not records or not any(c.strip() for c in records[0]):
        raise ApiError(422, "The file has no header row.", field="file")
    header = [c.strip() for c in records[0]]
    missing = next((f for f in model_features if f not in header), None)
    if missing is not None:
        raise ApiError(422, f"The file has no '{missing}' column.", field=missing)
    if need_label and "label" not in header:
        raise ApiError(422, "The file has no 'label' column (0 = genuine, 1 = spam).", field="label")
    pos = {f: header.index(f) for f in model_features}
    label_pos = header.index("label") if need_label else None
    ref_pos = header.index("account_ref") if "account_ref" in header else None
    meta = {m["name"]: m for m in feature_meta or []}
    good, refs, errors, labels = {}, [], [], []
    for n, rec in enumerate(records[1:], start=1):  # n counts every line, so it matches the spreadsheet row
        if not any(c.strip() for c in rec):
            continue
        values, bad = {}, False
        for f, i in pos.items():
            cell = rec[i] if i < len(rec) else ""
            try:
                v = _number(cell, delim)
                values[f] = check_feature_value(meta[f], v) if f in meta else v
                if meta.get(f, {}).get("integer") and values[f] != int(values[f]):
                    raise ApiError(422, f"Feature '{f}' must be a whole number.", field=f)
            except ValueError:
                bad = True
                errors.append({"row": n, "field": f, "detail": f"'{f}' must be a number (got '{cell.strip()[:50]}')."})
            except ApiError as exc:
                bad = True
                errors.append({"row": n, "field": f, "detail": exc.detail})
        label = None
        if label_pos is not None:
            cell = rec[label_pos].strip() if label_pos < len(rec) else ""
            if cell in ("0", "1"):
                label = int(cell)
            else:
                bad = True
                errors.append({"row": n, "field": "label", "detail": f"'label' must be 0 or 1 (got '{cell[:50]}')."})
        if not bad:
            good[n] = values
            labels.append(label)
            ref = rec[ref_pos].strip() if ref_pos is not None and ref_pos < len(rec) else ""
            refs.append(ref or None)
    frame = pd.DataFrame.from_dict(good, orient="index", columns=model_features).astype(float)
    return ParsedCsv(frame, refs, errors[:MAX_REJECTED], len(errors), labels if need_label else None)


def _naive(dt: datetime) -> datetime:
    """UTC wall time without tzinfo, as the database stores it."""
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def iso(dt: datetime) -> str:
    """A stored UTC time as a timezone-aware ISO string ending +00:00."""
    return dt.replace(tzinfo=timezone.utc).isoformat()


def expiry_for(created: datetime) -> datetime:
    """Batches live for 24 hours after upload."""
    return created + timedelta(hours=24)


def purge_expired(db: Session, now: datetime | None = None) -> None:
    """Delete batches past expires_at together with their accounts and reviews."""
    cutoff = _naive(now or datetime.now(timezone.utc))
    for b in db.scalars(select(Batch).where(Batch.expires_at <= cutoff)).all():
        db.delete(b)
    db.commit()


def resolve_model(store: ModelStore, db: Session, batch: Batch) -> LoadedModel:
    """The model that scores this batch: the one already used for it, otherwise the active one."""
    return store.get(batch.model_version) if batch.model_version else store.active(db)


def _now() -> datetime:
    """Current UTC time without tzinfo, as the database stores it."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def owner_band(db: Session, batch_id: int, loaded: LoadedModel) -> tuple[float, float]:
    """The band a claim would fix on the batch: from the owner's cutoff now, or the model's own band."""
    user_id = db.scalar(select(Batch.user_id).where(Batch.id == batch_id))
    return band_for(user_cutoff(db, user_id) if user_id is not None else None, loaded.bundle["review_band"])


def claim(db: Session, batch_id: int, version: str, band: tuple[float, float]) -> bool:
    """Compare-and-set to scoring: from pending, or from a stale scoring claim.

    The first model version and review band stick: a takeover keeps them, so every row of a batch is labelled alike."""
    stale = _now() - timedelta(seconds=STALE_CLAIM_SECONDS)
    free = (Batch.status == "pending") | ((Batch.status == "scoring") & (Batch.claimed_at < stale))
    res = db.execute(update(Batch).where(Batch.id == batch_id, free).values(
        status="scoring", claimed_at=_now(), model_version=func.coalesce(Batch.model_version, version),
        band_low=func.coalesce(Batch.band_low, band[0]), band_high=func.coalesce(Batch.band_high, band[1])))
    db.commit()
    db.expire_all()
    return res.rowcount == 1


def run_claimed(db: Session, store: ModelStore, batch_id: int):
    """Score a batch we hold the claim on, always with the model version recorded on the batch."""
    batch = db.get(Batch, batch_id)
    return score_pending(db, batch, store.get(batch.model_version))


def score_pending(db: Session, batch: Batch, loaded: LoadedModel):
    """Score unscored rows of a claimed batch 100 at a time, yielding the scored count after each chunk."""
    bundle, names = loaded.bundle, list(loaded.bundle["features"])
    # The band fixed on the batch by its claim; a batch scored without one falls back to the owner's band now.
    band = (batch.band_low, batch.band_high) if batch.band_low is not None else owner_band(db, batch.id, loaded)
    pending = [a for a in batch.accounts if a.spam_score is None]
    done = len(batch.accounts) - len(pending)
    finished = False
    try:
        for i in range(0, len(pending), CHUNK):
            part = pending[i:i + CHUNK]
            frame = pd.DataFrame([json.loads(a.features_json) for a in part], columns=names).astype(float)
            scores = bundle["model"].predict_proba(frame)[:, 1]
            for j, acct in enumerate(part):
                _, contribs = explain(bundle, frame.iloc[[j]])
                acct.spam_score = float(scores[j])
                acct.label = label_for(acct.spam_score, band)
                acct.top_feature = contribs[0].feature
                acct.model_version = loaded.version.id
            done += len(part)
            batch.claimed_at = _now()
            db.commit()
            yield done
        batch.status = "done"
        db.commit()
        finished = True
    finally:
        if not finished:  # stopped early: hand the batch back so a later request can finish it
            db.rollback()
            db.execute(update(Batch).where(Batch.id == batch.id, Batch.status == "scoring").values(status="pending"))
            db.commit()


def scoring_events(engine, batch_id: int, store: ModelStore, loaded: LoadedModel):
    """(event, data) pairs for the stream: score if we win the claim, otherwise watch the winner; error if purged."""
    with Session(engine) as s:
        try:
            if claim(s, batch_id, loaded.version.id, owner_band(s, batch_id, loaded)):
                total = s.get(Batch, batch_id).total
                for scored in run_claimed(s, store, batch_id):
                    yield "progress", {"scored": scored, "total": total}
            else:
                last, start = -1, time.monotonic()
                while True:
                    s.expire_all()
                    b = s.get(Batch, batch_id)
                    if b is None:
                        raise LookupError("The batch no longer exists.")
                    n = s.scalar(select(func.count()).select_from(BatchAccount).where(
                        BatchAccount.batch_id == batch_id, BatchAccount.spam_score.is_not(None)))
                    if n != last:
                        last = n
                        yield "progress", {"scored": n, "total": b.total}
                    if b.status == "done":
                        break
                    if claim(s, batch_id, loaded.version.id, owner_band(s, batch_id, loaded)):  # the winner finished early or went stale
                        for scored in run_claimed(s, store, batch_id):
                            yield "progress", {"scored": scored, "total": b.total}
                        break
                    if time.monotonic() - start > STREAM_WAIT_SECONDS:
                        yield "error", {"detail": "Scoring is taking longer than expected. Reload the page to continue."}
                        return
                    time.sleep(POLL_SECONDS)
            s.expire_all()
            yield "done", summary(s, s.get(Batch, batch_id))
        except Exception:  # most likely the batch expired or was deleted while scoring
            s.rollback()
            yield "error", {"detail": "Scoring stopped because the batch was deleted or expired."}


def summary(db: Session, batch: Batch) -> dict:
    """Totals, label counts, reviewed count (and per-decision counts), model version, review band, expiry and upload rejects.

    review_band is the band the batch was labelled with (fixed when scoring was claimed), or None before that."""
    counts = dict(db.execute(select(BatchAccount.label, func.count()).where(
        BatchAccount.batch_id == batch.id, BatchAccount.label.is_not(None)).group_by(BatchAccount.label)).all())
    reviewed = db.scalar(select(func.count()).select_from(Review).where(Review.batch_id == batch.id))
    decided = dict(db.execute(select(Review.decision, func.count()).where(Review.batch_id == batch.id).group_by(Review.decision)).all())
    return {"total": batch.total, "scored": sum(counts.values()), "counts": {k: counts.get(k, 0) for k in LABELS},
            "reviewed": reviewed, "decisions": {d: decided.get(d, 0) for d in DECISIONS},
            "model_version": batch.model_version, "expires_at": iso(batch.expires_at),
            "review_band": ({"low": batch.band_low, "high": batch.band_high} if batch.band_low is not None else None),
            "status": batch.status, **json.loads(batch.rejected_json)}


def query_accounts(db: Session, batch: Batch, label, min_score, max_score, reviewed, sort, page, page_size,
                   q_text: str | None = None, max_exclusive: bool = False,
                   decision: str | None = None):
    """One page of scored accounts with their reviews, plus how many scored accounts match the filters.

    Rows still waiting for a score (another request holds the claim) are left out until they are scored.
    q_text is a case-insensitive substring of account_ref; max_exclusive makes max_score a strict bound (histogram bars)."""
    q = select(BatchAccount).where(BatchAccount.batch_id == batch.id, BatchAccount.spam_score.is_not(None))
    if label:
        q = q.where(BatchAccount.label == label)
    if min_score is not None:
        q = q.where(BatchAccount.spam_score >= min_score)
    if max_score is not None:
        q = q.where(BatchAccount.spam_score < max_score if max_exclusive else BatchAccount.spam_score <= max_score)
    if q_text:
        escaped = q_text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        q = q.where(BatchAccount.account_ref.ilike(f"%{escaped}%", escape="\\"))
    if reviewed is not None:
        has = select(Review.id).where(Review.batch_id == batch.id, Review.row == BatchAccount.row).exists()
        q = q.where(has if reviewed else ~has)
    if decision:
        q = q.where(select(Review.id).where(Review.batch_id == batch.id, Review.row == BatchAccount.row, Review.decision == decision).exists())
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    order = {"score_desc": BatchAccount.spam_score.desc(), "score_asc": BatchAccount.spam_score.asc()}.get(sort, BatchAccount.row)
    rows = db.scalars(q.order_by(order, BatchAccount.row).offset((page - 1) * page_size).limit(page_size)).all()
    reviews = {r.row: r for r in db.scalars(select(Review).where(Review.batch_id == batch.id))}
    out = [{"row": a.row, "account_ref": a.account_ref, "spam_score": a.spam_score, "label": a.label,
            "top_feature": a.top_feature,
            "review": ({"decision": reviews[a.row].decision, "notes": reviews[a.row].notes} if a.row in reviews else None)}
           for a in rows]
    return out, total


def histogram(db: Session, batch: Batch, bins: int) -> dict:
    """Scores of every scored row in equal bins over 0..1, split by label. A bin holds low <= score < high; the last also holds 1.0."""
    edges = [i / bins for i in range(bins + 1)]
    score = BatchAccount.spam_score
    index = case(*[(score < edges[i + 1], i) for i in range(bins - 1)], else_=bins - 1)
    got: dict[tuple[int, str], int] = {}
    for i, label, n in db.execute(select(index, BatchAccount.label, func.count()).where(
            BatchAccount.batch_id == batch.id, score.is_not(None)).group_by(index, BatchAccount.label)).all():
        got[(i, label)] = n
    out = [{"low": edges[i], "high": edges[i + 1], **{k: got.get((i, k), 0) for k in LABELS}} for i in range(bins)]
    return {"bins": out, "total": sum(sum(b[k] for k in LABELS) for b in out)}


def _safe(text) -> str:
    """Text cell that a spreadsheet could run as a formula gets an apostrophe in front."""
    text = "" if text is None else str(text)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def _csv_text(header: list[str], rows: list[list]) -> str:
    """CSV text with a header line."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def export_review(batch: Batch) -> str:
    """Every account with score, label, decision, notes, model version and features; keeps account_ref."""
    reviews = {r.row: r for r in batch.reviews}
    names = list(json.loads(batch.accounts[0].features_json)) if batch.accounts else []
    rows = []
    for a in batch.accounts:
        r = reviews.get(a.row)
        feats = json.loads(a.features_json)
        rows.append([_safe(a.account_ref), a.row, a.spam_score, a.label, r.decision if r else "",
                     _safe(r.notes if r else ""), a.model_version] + [feats[n] for n in names])
    return _csv_text(["account_ref", "row", "spam_score", "label", "decision", "notes", "model_version"] + names, rows)


def export_retraining(batch: Batch) -> str:
    """Rows decided spam or genuine as new training data with m000001.. ids; account_ref is never written."""
    reviews = {r.row: r.decision for r in batch.reviews if r.decision in ("spam", "genuine")}
    names = list(json.loads(batch.accounts[0].features_json)) if batch.accounts else []
    rows = []
    for a in (a for a in batch.accounts if a.row in reviews):
        feats = json.loads(a.features_json)
        rows.append([f"m{len(rows) + 1:06d}", "moderator", "moderator_review", 1 if reviews[a.row] == "spam" else 0,
                     "train"] + [feats[n] for n in names])
    return _csv_text(["user_id", "source", "group", "label", "split"] + names, rows)
