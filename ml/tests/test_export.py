"""Model bundle export and prediction (spamsentinel_ml/export.py), the format the back end loads."""

import numpy as np
import pandas as pd
import pytest
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from spamsentinel_ml.config import REVIEW_BAND
from spamsentinel_ml.export import (LABELS, build_bundle, feature_meta, label_from_prob, load_bundle,
                                    predict, reference_stats, save_bundle)
from spamsentinel_ml.features import FEATURE_INFO


@pytest.fixture
def fitted(small_accounts):
    """A small logistic regression shaped like the final model: median imputer, then the classifier."""
    features = [c for c in small_accounts.columns if c in FEATURE_INFO][:8]
    train = small_accounts[small_accounts["split"] == "train"]
    test = small_accounts[small_accounts["split"] == "test"]
    model = Pipeline([("impute", SimpleImputer(strategy="median")),
                      ("model", LogisticRegression(max_iter=2000))])
    model.fit(train[features], train["label"])
    bundle = build_bundle(model, "LogisticRegression", "test", features, train, metrics={})
    return bundle, train, test, features


def test_bundle_round_trip_predicts_same_scores(fitted, tmp_path):
    bundle, _, test, features = fitted
    path = tmp_path / "nested" / "bundle.joblib"  # save_bundle must create missing folders

    save_bundle(bundle, path)
    out = predict(load_bundle(path), test)

    expected = bundle["model"].predict_proba(test[features])[:, 1]
    np.testing.assert_allclose(out["spam_score"].to_numpy(), expected, rtol=0, atol=1e-12)
    assert set(out["label"]) <= set(LABELS)
    assert (out["needs_review"] == (out["label"] == "needs_review")).all()
    assert list(out.index) == list(test.index)


def test_predict_reorders_columns_by_name(fitted):
    bundle, _, test, features = fitted
    shuffled = test[list(reversed(features))]
    pd.testing.assert_frame_equal(predict(bundle, shuffled), predict(bundle, test[features]))


def test_label_from_prob_band_edges():
    labels = label_from_prob(np.array([0.349, 0.35, 0.5, 0.65, 0.651]), (0.35, 0.65))
    assert labels.tolist() == ["likely_genuine", "needs_review", "needs_review", "needs_review", "likely_spam"]


def test_predict_fills_a_missing_value_with_the_training_median(fitted):
    bundle, _, test, features = fitted
    row = test.iloc[[0]][features].copy()
    f = features[0]
    median = next(m["train_median"] for m in bundle["feature_meta"] if m["name"] == f)
    missing, filled = row.copy(), row.copy()
    missing[f] = np.nan
    filled[f] = median
    assert predict(bundle, missing)["spam_score"].iloc[0] == pytest.approx(predict(bundle, filled)["spam_score"].iloc[0])


def test_predict_without_a_feature_column_raises(fitted):
    bundle, _, test, features = fitted
    with pytest.raises(KeyError):
        predict(bundle, test.drop(columns=features[0]))


def test_feature_meta_has_ranges_for_every_feature(fitted):
    _, train, _, features = fitted
    meta = feature_meta(features, train)
    assert [m["name"] for m in meta] == features
    for m in meta:
        assert m["typical_range"]["p01"] <= m["typical_range"]["p99"]
        assert np.isfinite(m["train_median"])
        assert m["valid_range"]["min"] == 0
        if m["binary"]:
            assert m["valid_range"]["max"] == 1


def test_reference_stats_quartiles_are_ordered(fitted):
    _, train, _, features = fitted
    ref = reference_stats(train, features)
    for f in features:
        for cls in ("genuine", "spam"):
            q = ref[f][cls]
            assert q["p10"] <= q["q1"] <= q["median"] <= q["q3"] <= q["p90"], (f, cls)


def test_build_bundle_records_band_versions_and_training_size(fitted):
    bundle, train, _, features = fitted
    assert bundle["review_band"] == list(REVIEW_BAND)
    assert bundle["threshold"] == 0.5
    assert bundle["labels"] == list(LABELS)
    assert bundle["train_accounts"] == len(train)
    assert bundle["features"] == features
    assert {"spamsentinel_ml", "sklearn", "python"} <= set(bundle["versions"])
