"""Exact explanations for the logistic model: band and label helpers plus per-feature contributions."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

from ..errors import ApiError

BAND_HALF_WIDTH = 0.15


@dataclass
class Contribution:
    """One feature's share of the log-odds (coefficient times its preprocessed value)."""

    feature: str
    value: float | None
    contribution: float
    toward: Literal["spam", "genuine"]
    note: str


def band_for(cutoff: float | None, bundle_band: list[float]) -> tuple[float, float]:
    """Review band: the bundle's own band, or cutoff +/- 0.15 clipped to [0, 1] when a cutoff is set."""
    if cutoff is None:
        return float(bundle_band[0]), float(bundle_band[1])
    return max(0.0, cutoff - BAND_HALF_WIDTH), min(1.0, cutoff + BAND_HALF_WIDTH)


def label_for(score: float, band) -> str:
    """likely_spam above the band, likely_genuine below it, otherwise needs_review (as A2's label_from_prob)."""
    low, high = band
    if score > high:
        return "likely_spam"
    if score < low:
        return "likely_genuine"
    return "needs_review"


def _g(x: float | None) -> str:
    """Two significant figures without exponents (1234 -> 1,200; 0.0456 -> 0.046); n/a when missing."""
    if x is None or not math.isfinite(x):
        return "n/a"
    if x == 0:
        return "0"
    r = round(x, 1 - math.floor(math.log10(abs(x))))
    if abs(r) >= 100:
        return f"{r:,.0f}"
    out = f"{r:.{max(0, 1 - math.floor(math.log10(abs(r))))}f}"
    return out.rstrip("0").rstrip(".") if "." in out else out


def explain(bundle: dict, row: pd.DataFrame) -> tuple[float, list[Contribution]]:
    """Intercept and contributions (largest absolute first); they sum with the intercept to the log-odds."""
    pipe = bundle["model"]
    clf = pipe[-1]
    z = np.asarray(pipe[:-1].transform(row))[0]
    if len(z) != len(row.columns) or len(clf.coef_[0]) != len(row.columns):
        raise ApiError(503, "The model file does not match its feature list.")
    contribs = clf.coef_[0] * z
    meta = {m["name"]: m for m in bundle["feature_meta"]}
    out: list[Contribution] = []
    for name, raw, c in zip(row.columns, row.iloc[0], contribs):
        value = None if pd.isna(raw) else float(raw)
        ref = bundle["reference"].get(name) or {}
        shown = _g(value)
        note = (f"{meta[name]['description']}: {shown} "
                f"(typical genuine {_g((ref.get('genuine') or {}).get('median'))}, typical spam {_g((ref.get('spam') or {}).get('median'))})")
        out.append(Contribution(name, value, float(c), "spam" if c > 0 else "genuine", note))
    out.sort(key=lambda x: abs(x.contribution), reverse=True)
    return float(clf.intercept_[0]), out
