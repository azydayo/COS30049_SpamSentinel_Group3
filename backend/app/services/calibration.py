"""Calibration: suggest a cutoff from labelled accounts, and read or save a user's own cutoff."""

from __future__ import annotations

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..tables import Setting
from .explainer import band_for

MIN_ROWS = 50
CUTOFFS = [round(0.05 + i * 0.01, 2) for i in range(91)]  # 0.05 to 0.95 in steps of 0.01


def _rates(flagged: np.ndarray, neg: np.ndarray, pos: np.ndarray) -> tuple[float, float]:
    """False-alarm rate (share of genuine flagged) and TPR (share of spam flagged)."""
    far = float((flagged & neg).sum() / neg.sum()) if neg.any() else 0.0
    tpr = float((flagged & pos).sum() / pos.sum()) if pos.any() else 0.0
    return far, tpr


def suggest_cutoff(scores: np.ndarray, labels: np.ndarray, max_far: float = 0.10) -> dict:
    """Lowest cutoff whose false-alarm rate (genuine scored at or above it) is at most max_far, with the full curve.

    meets_target is about the cutoff itself and is False when even 0.95 stays above max_far. Saving a cutoff labels by
    the band cutoff +/- 0.15 (explainer.band_for), so the same rule is also measured at both band edges:
    labelled_spam counts scores above the top edge (Likely spam), flagged_or_review scores at or above the bottom edge
    (Likely spam or Needs review). warnings name a label the band makes unreachable."""
    scores, labels = np.asarray(scores, dtype=float), np.asarray(labels)
    neg, pos = labels == 0, labels == 1
    curve = []
    for c in CUTOFFS:
        far, tpr = _rates(scores >= c, neg, pos)
        curve.append({"cutoff": c, "false_alarm_rate": far, "tpr": tpr})
    pick = next((p for p in curve if p["false_alarm_rate"] <= max_far), curve[-1])
    low, high = band_for(pick["cutoff"], [0.0, 1.0])  # clipped to [0, 1], exactly as a saved cutoff's band
    spam_far, spam_tpr = _rates(scores > high, neg, pos)  # label_for: likely_spam is strictly above the band
    any_far, any_tpr = _rates(scores >= low, neg, pos)  # below the band is likely_genuine
    warnings = []
    if high >= 1.0 - 1e-9:  # tolerance: 0.85 + 0.15 may land a hair under 1 in floating point
        warnings.append("No account can be labelled likely spam at this cutoff.")
    if low <= 1e-9:
        warnings.append("No account can be labelled likely genuine at this cutoff.")
    return {"suggested_cutoff": pick["cutoff"], "false_alarm_rate": pick["false_alarm_rate"], "tpr": pick["tpr"],
            "n": int(len(scores)), "meets_target": pick["false_alarm_rate"] <= max_far,
            "review_band": {"low": low, "high": high},
            "labelled_spam": {"threshold": high, "false_alarm_rate": spam_far, "tpr": spam_tpr},
            "flagged_or_review": {"threshold": low, "false_alarm_rate": any_far, "tpr": any_tpr},
            "warnings": warnings, "curve": curve}


def calibrate(raw: bytes, bundle: dict) -> dict:
    """Parse a labelled CSV, score it with the bundle and suggest a cutoff; 422 below 50 rows or with one label."""
    from .batches import parse_csv  # here, not at the top: batches imports user_cutoff from this module

    names = list(bundle["features"])
    parsed = parse_csv(raw, names, bundle["feature_meta"], need_label=True)
    labels = np.array(parsed.labels or [])
    if len(labels) < MIN_ROWS:
        raise ApiError(422, f"Calibration needs at least {MIN_ROWS} valid rows (found {len(labels)}).",
                       rows=parsed.row_errors or None)
    if len(set(labels.tolist())) < 2:
        raise ApiError(422, "Calibration needs both genuine (0) and spam (1) rows.", field="label")
    scores = bundle["model"].predict_proba(parsed.rows[names])[:, 1]
    return {**suggest_cutoff(scores, labels), "rejected_rows": parsed.row_errors,
            "rejected_total": parsed.rejected_total}


def user_cutoff(db: Session, user_id: int) -> float | None:
    """The user's saved cutoff, or None when they use the model's own band."""
    row = db.scalar(select(Setting).where(Setting.key == "cutoff", Setting.user_id == user_id))
    return float(row.value) if row is not None else None


def set_user_cutoff(db: Session, user_id: int, cutoff: float | None) -> None:
    """Save the user's cutoff, or remove it when None."""
    row = db.scalar(select(Setting).where(Setting.key == "cutoff", Setting.user_id == user_id))
    if cutoff is None:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(Setting(key="cutoff", user_id=user_id, value=repr(float(cutoff))))
    else:
        row.value = repr(float(cutoff))
    db.commit()
