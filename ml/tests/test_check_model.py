"""Promotion check tests on small synthetic data: three sources, two labels, 80 accounts each."""

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_model import check, heldout_scores, lodo_scores  # noqa: E402

GOOD = ["x0", "x1", "x2", "x3"]


def make_data(seed: int = 0) -> pd.DataFrame:
    """3 sources x 2 labels x 80 rows; x0-x3 separate the classes everywhere, x4 only inside a source."""
    rng = np.random.default_rng(seed)
    rows = []
    for k, source in enumerate(["cresci", "fox8", "honeypot"]):
        for label in (0, 1):
            n = 80
            feats = rng.normal(label * 3.0, 1.0, size=(n, 4))
            x4 = label * 2.0 + 10.0 * k + rng.normal(0, 0.1, n)
            split = ["train"] * 60 + ["test"] * 20
            rows.append(pd.DataFrame(feats, columns=GOOD).assign(x4=x4, source=source, group=source, label=label, split=split))
    df = pd.concat(rows, ignore_index=True)
    df.index = pd.Index([f"u{i}" for i in range(len(df))], name="user_id")
    return df


def bundle(model, features) -> dict:
    """A minimal bundle with every contract key."""
    return {"model": model, "features": features, "feature_meta": [], "reference": {}, "review_band": [0.35, 0.65],
            "threshold": 0.5, "metrics": {}, "model_name": type(model).__name__}


def save(tmp_path, name, model, features, data) -> Path:
    """Fit on the training rows, then save as a bundle file."""
    train = data[data["split"] == "train"]
    model.fit(train[features], train["label"])
    p = tmp_path / f"{name}.joblib"
    joblib.dump(bundle(model, features), p)
    return p


def lr():
    return make_pipeline(StandardScaler(), LogisticRegression())


def setup(tmp_path):
    data = make_data()
    data_path = tmp_path / "data.csv"
    data.to_csv(data_path)
    return data, data_path


def test_good_model_passes(tmp_path):
    data, data_path = setup(tmp_path)
    active = save(tmp_path, "active", lr(), GOOD, data)
    cand = save(tmp_path, "cand", lr(), GOOD, data)
    r = check(cand, active, data_path)
    assert r.passed and r.reasons == []
    assert set(r.scores) == {"heldout", "lodo"} and set(r.scores["heldout"]) == {"cresci", "fox8", "honeypot"}
    assert set(r.scores["lodo"]["fox8"]) == {"accuracy", "tpr", "tnr", "f1_macro", "roc_auc"}


def test_scores_helpers_use_the_bundles_features(tmp_path):
    data, _ = setup(tmp_path)
    model = lr()
    save(tmp_path, "m", model, GOOD, data)
    h = heldout_scores(model, data, GOOD)
    lo = lodo_scores(model, data, GOOD)
    assert min(v["f1_macro"] for v in h.values()) > 0.9 and min(v["f1_macro"] for v in lo.values()) > 0.9


def test_heldout_below_085_rejected(tmp_path):
    data, data_path = setup(tmp_path)
    active = save(tmp_path, "active", lr(), GOOD, data)
    cand = save(tmp_path, "cand", DummyClassifier(strategy="prior"), GOOD, data)
    r = check(cand, active, data_path)
    assert not r.passed
    assert any("cresci" in s and "0.85" in s for s in r.reasons)


def test_lodo_mean_below_active_minus_001_rejected(tmp_path):
    data, data_path = setup(tmp_path)
    active = save(tmp_path, "active", lr(), GOOD, data)
    # x4 separates classes only through each source's offset, so it works inside a source but not on a new one.
    cand = save(tmp_path, "cand", DecisionTreeClassifier(random_state=0), ["x4"], data)
    r = check(cand, active, data_path)
    assert not r.passed
    assert all(v["f1_macro"] >= 0.85 for v in r.scores["heldout"].values())
    assert any("unseen-source mean" in s for s in r.reasons)


def test_contract_failure_rejected_without_scoring(tmp_path):
    data, data_path = setup(tmp_path)
    active = save(tmp_path, "active", lr(), GOOD, data)
    broken = tmp_path / "broken.joblib"
    b = bundle(lr(), GOOD)
    del b["review_band"]
    joblib.dump(b, broken)
    r = check(broken, active, data_path)
    assert not r.passed and r.scores == {}
    assert any("review_band" in s for s in r.reasons)


def test_candidate_same_as_active_passes_against_itself(tmp_path):
    data, data_path = setup(tmp_path)
    active = save(tmp_path, "active", lr(), GOOD, data)
    assert check(active, active, data_path).passed
