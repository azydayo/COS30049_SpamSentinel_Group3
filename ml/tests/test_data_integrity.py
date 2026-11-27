"""Checks on the built data and experiment code that protect the cross-dataset results.

These need data/processed/pooled_content.csv, so they are skipped until build_pooled.py has run.
"""

import itertools
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from spamsentinel_ml.config import PROCESSED_DIR
from spamsentinel_ml.data.sources import SELF_REVEAL_RE
from spamsentinel_ml.features import FEATURE_NAMES

POOLED = PROCESSED_DIR / "pooled_content.csv"
PROFILE = PROCESSED_DIR / "pooled_profile.csv"


@pytest.fixture(scope="module")
def content():
    if not POOLED.exists():
        pytest.skip("run ml/scripts/build_pooled.py first")
    return pd.read_csv(POOLED, dtype={"user_id": str}, usecols=["user_id", "source", "group", "label", "split"])


def test_no_account_in_two_sources(content):
    assert content["user_id"].is_unique


def test_no_account_in_two_profile_sources():
    if not PROFILE.exists():
        pytest.skip("run ml/scripts/build_pooled.py first")
    ids = pd.read_csv(PROFILE, dtype={"user_id": str}, usecols=["user_id"])["user_id"]
    assert ids.is_unique


def test_labels_are_binary_and_both_present_per_source(content):
    assert set(content["label"].unique()) == {0, 1}
    assert (content.groupby("source")["label"].nunique() == 2).all()


@pytest.mark.parametrize("group,label", [("fox8_bots", 1), ("honeypot_polluters", 1), ("social_spambots_2", 1),
                                         ("traditional_spambots_1", 1), ("genuine_accounts", 0)])
def test_group_label_mapping(content, group, label):
    rows = content[content["group"] == group]
    assert len(rows) > 0
    assert (rows["label"] == label).all()


def test_every_group_has_one_label(content):
    assert (content.groupby("group")["label"].nunique() == 1).all()


def test_every_source_has_both_splits_per_class(content):
    counts = content.groupby(["source", "label", "split"]).size().unstack()
    assert (counts[["train", "test"]] > 0).all().all()


@pytest.mark.parametrize("text,leaks", [("As an AI language model, I cannot do that", True),
                                        ("lovely weather in Hanoi today", False)])
def test_self_revealing_tweets_are_caught(text, leaks):
    assert bool(SELF_REVEAL_RE.search(text)) is leaks


def synthetic_pool() -> pd.DataFrame:
    """A tiny pooled table with every feature, whose test rows are identifiable by their ids."""
    rng = np.random.default_rng(0)
    rows = []
    for source, label, split in itertools.product(["cresci", "fox8", "honeypot"], [0, 1], ["train", "test"]):
        for i in range(40):
            rows.append({"user_id": f"{split}-{source}-{label}-{i}", "source": source, "group": f"{source}{label}",
                         "label": label, "split": split})
    df = pd.DataFrame(rows).set_index("user_id")
    features = pd.DataFrame(rng.random((len(df), len(FEATURE_NAMES))) + df["label"].to_numpy()[:, None],
                            columns=FEATURE_NAMES, index=df.index)
    return pd.concat([df, features], axis=1)


class Stop(Exception):
    pass


def test_tuning_never_sees_test_rows(monkeypatch, tmp_path):
    import run_tuning

    seen = []

    def spy(make, space, train, features, draws):
        seen.append(train)
        if len(seen) == 4:  # three left-out sources, then the final fit
            raise Stop
        est = make().fit(train[features], train["label"].to_numpy(dtype=int))
        return SimpleNamespace(best_estimator_=est, best_score_=0.5, best_params_={})

    monkeypatch.setattr(run_tuning, "tune", spy)
    monkeypatch.setattr(run_tuning, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(run_tuning.pd, "read_csv", lambda *a, **k: synthetic_pool())
    monkeypatch.setattr(sys, "argv", ["run_tuning.py", "--quick"])
    with pytest.raises(Stop):
        run_tuning.main()
    assert len(seen) == 4
    for train in seen:
        assert (train["split"] == "train").all()
    # In the leave-one-out searches, the source being tested on is absent from tuning altogether.
    assert [set(t["source"]) for t in seen[:3]] == [{"fox8", "honeypot"}, {"cresci", "honeypot"}, {"cresci", "fox8"}]


def test_prismo_selection_never_sees_test_rows(monkeypatch, tmp_path):
    import run_prismo_stress

    seen = []

    def spy(train, names, cfg, seed):
        seen.append(train)
        if len(seen) == len(run_prismo_stress.DATASETS):
            raise Stop
        return {"fs4": names[:2], "fs4_fitness_f1": 0.5}

    monkeypatch.setattr(run_prismo_stress, "one_run", spy)
    monkeypatch.setattr(run_prismo_stress, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(run_prismo_stress.pd, "read_csv", lambda *a, **k: synthetic_pool())
    monkeypatch.setattr(sys, "argv", ["run_prismo_stress.py", "--quick"])
    with pytest.raises(Stop):
        run_prismo_stress.main()
    assert len(seen) == len(run_prismo_stress.DATASETS)
    for train in seen:
        assert (train["split"] == "train").all()


def test_tuning_folds_hold_out_whole_sources():
    from sklearn.model_selection import LeaveOneGroupOut

    groups = ["a", "a", "b", "b", "c", "c"]
    for train, val in LeaveOneGroupOut().split(groups, groups=groups):
        assert not {groups[i] for i in train} & {groups[i] for i in val}


def test_final_model_has_no_collection_features():
    from run_lodo import TIME_PREFIXES
    from spamsentinel_ml.config import MODELS_DIR
    from spamsentinel_ml.export import load_bundle

    path = MODELS_DIR / "spamsentinel_final.joblib"
    if not path.exists():
        pytest.skip("run ml/scripts/run_final_model.py first")
    features = load_bundle(path)["features"]
    assert "n_tweets_collected" not in features
    assert not [f for f in features if f.startswith(TIME_PREFIXES)]


def test_final_model_trains_on_training_splits_only():
    from run_final_model import final_training_set
    from spamsentinel_ml.config import MODELS_DIR
    from spamsentinel_ml.export import load_bundle

    path = MODELS_DIR / "spamsentinel_final.joblib"
    if not path.exists() or not POOLED.exists():
        pytest.skip("run ml/scripts/run_final_model.py first")
    df = pd.read_csv(POOLED, dtype={"user_id": str}, index_col="user_id", usecols=["user_id", "source", "label", "split"])
    train = final_training_set(df)
    assert set(train["split"]) == {"train"}
    assert load_bundle(path)["train_accounts"] == len(train)


def test_data_package_holds_only_numeric_features_and_no_real_ids():
    from spamsentinel_ml.config import MODELS_DIR, ROOT
    from spamsentinel_ml.export import load_bundle

    path = ROOT / "dataset" / "spamsentinel_final_data.csv"
    if not path.exists():
        pytest.skip("run ml/scripts/build_data_package.py first")
    package = pd.read_csv(path, dtype={"user_id": str})
    assert package["user_id"].str.fullmatch(r"a\d{6}").all()
    assert set(package.columns) <= {"user_id", "source", "group", "label", "split", *FEATURE_NAMES}
    assert set(load_bundle(MODELS_DIR / "spamsentinel_final.joblib")["features"]) <= set(package.columns)
    assert "n_tweets_collected" not in package.columns
