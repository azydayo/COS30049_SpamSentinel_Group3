"""Scoring helpers: validate feature-mode input, score one row and describe it for the API."""

from __future__ import annotations

from dataclasses import asdict

import math

import pandas as pd

from ..errors import ApiError
from .explainer import band_for, explain, label_for


def check_feature_value(m: dict, v) -> float:
    """One feature value against its feature_meta entry (number, finite, binary, range); 422 naming it."""
    name = m["name"]
    if v is None or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ApiError(422, f"Feature '{name}' is missing or not a number.", field=name)
    rng = m.get("valid_range") or {}
    lo, hi = rng.get("min"), rng.get("max")
    if m.get("binary") and v not in (0, 1):
        raise ApiError(422, f"Feature '{name}' must be 0 or 1.", field=name)
    if lo is not None and v < lo:
        raise ApiError(422, f"Feature '{name}' must be at least {lo}.", field=name)
    if hi is not None and v > hi:
        raise ApiError(422, f"Feature '{name}' must be at most {hi}.", field=name)
    return float(v)


def validate_features(bundle: dict, features: dict) -> dict[str, float]:
    """Check names and ranges against feature_meta; 422 naming the offending feature."""
    meta = {m["name"]: m for m in bundle["feature_meta"]}
    for name in features:
        if name not in meta:
            raise ApiError(422, f"Unknown feature '{name}'.", field=name)
    return {name: check_feature_value(m, features.get(name)) for name, m in meta.items()}


def score_row(bundle: dict, row: pd.DataFrame, cutoff: float | None = None) -> dict:
    """Score one model-ordered row: spam score, label, band, intercept and contributions."""
    score = float(bundle["model"].predict_proba(row)[0, 1])
    band = band_for(cutoff, bundle["review_band"])
    label = label_for(score, band)
    intercept, contribs = explain(bundle, row)
    return {
        "spam_score": score, "label": label, "needs_review": label == "needs_review",
        "review_band": {"low": band[0], "high": band[1]},
        "intercept": intercept, "contributions": [asdict(c) for c in contribs],
    }
