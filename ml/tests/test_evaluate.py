"""Metric and review-band helpers (spamsentinel_ml/evaluate.py), beyond the cases in test_models.py."""

import math

import numpy as np
import pandas as pd
import pytest

from spamsentinel_ml.evaluate import METRICS, classification_metrics, review_band_stats, summarise_cv


def test_metrics_on_perfect_predictions():
    m = classification_metrics([0, 0, 1, 1], [0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9])
    for name in ("accuracy", "tpr", "tnr", "precision", "f1_spam", "f1_macro", "roc_auc"):
        assert m[name] == 1.0, name


def test_auc_is_missing_without_probabilities():
    assert math.isnan(classification_metrics([0, 1], [0, 1])["roc_auc"])


def test_auc_is_missing_when_only_one_class_is_present():
    # Some sources hold bots only; AUC is undefined there and must not crash the run.
    m = classification_metrics([1, 1, 1], [1, 0, 1], [0.9, 0.2, 0.8])
    assert math.isnan(m["roc_auc"])
    assert m["tpr"] == pytest.approx(2 / 3)
    assert m["tnr"] == 0.0  # no genuine accounts: reported as 0, not a division error


def test_review_band_edges_count_as_inside():
    stats = review_band_stats([0, 1, 0, 1], [0.35, 0.65, 0.349, 0.651], (0.35, 0.65))
    assert stats["n_in_band"] == 2
    assert stats["errors_total"] == 0


def test_review_band_counts_errors_inside_band():
    # Two wrong predictions, both inside the band; two right ones outside it.
    stats = review_band_stats([1, 0, 1, 0], [0.4, 0.6, 0.9, 0.1], (0.35, 0.65))
    assert stats["share_in_band"] == 0.5
    assert stats["errors_caught_by_band"] == 2
    assert stats["errors_total"] == 2
    assert stats["accuracy_in_band"] == 0.0
    assert stats["accuracy_outside_band"] == 1.0


def test_review_band_with_nothing_inside_reports_missing_accuracy():
    stats = review_band_stats([0, 1], [0.1, 0.9], (0.35, 0.65))
    assert stats["n_in_band"] == 0
    assert math.isnan(stats["accuracy_in_band"])


def test_summarise_cv_reports_mean_and_sample_sd():
    folds = pd.DataFrame({m: [1.0, 2.0, 3.0] for m in METRICS})
    summary = summarise_cv(folds)
    for m in METRICS:
        assert summary[f"{m}_mean"] == 2.0
        assert summary[f"{m}_sd"] == pytest.approx(1.0)  # ddof=1, not the population SD (0.816)
    assert np.isfinite(list(summary.values())).all()
