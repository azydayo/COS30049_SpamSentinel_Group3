"""Cleaning and splitting (spamsentinel_ml/preprocess.py)."""

import numpy as np
import pandas as pd
import pytest

from spamsentinel_ml.config import MIN_TWEETS_PER_ACCOUNT
from spamsentinel_ml.features import FEATURE_NAMES
from spamsentinel_ml.preprocess import clean, split, xy


def _accounts(ids: list[str], label: int = 0) -> pd.DataFrame:
    """Accounts that pass every cleaning rule unless a test changes them."""
    df = pd.DataFrame(1.0, index=pd.Index(ids, name="user_id"), columns=FEATURE_NAMES)
    df["label"] = label
    df["group"] = "genuine" if label == 0 else "social_spambots_1"
    df["n_tweets_collected"] = MIN_TWEETS_PER_ACCOUNT + 5
    return df


def test_clean_reports_what_it_dropped():
    good = _accounts(["u0", "u1"])
    conflicting = pd.concat([_accounts(["u2"], 0), _accounts(["u2"], 1)])  # labelled both ways
    twice = _accounts(["u3", "u3"])                                         # same label in two groups
    no_tweets = _accounts(["u4"]).assign(n_tweets_collected=0)
    no_followers = _accounts(["u5"]).assign(followers_count=np.nan)
    infinite = _accounts(["u6"])
    ratio = FEATURE_NAMES[0]
    infinite[ratio] = np.inf
    df = pd.concat([good, conflicting, twice, no_tweets, no_followers, infinite])

    out, report = clean(df)

    assert sorted(out.index) == ["u0", "u1", "u3", "u6"]
    assert out.index.is_unique
    assert report == {
        "accounts_in": 9,
        "accounts_in_several_groups": 2,
        "accounts_with_conflicting_labels": 1,
        "accounts_without_tweets": 1,
        "accounts_missing_core_counts": 1,
        "accounts_out": 4,
        "missing_values_remaining": 1,  # the infinity, now missing for the imputer
    }
    assert np.isnan(out.loc["u6", ratio])


def test_split_is_stratified_and_disjoint():
    df = pd.concat([_accounts([f"g{i}" for i in range(120)], 0), _accounts([f"s{i}" for i in range(80)], 1)])

    train, test = split(df, test_size=0.25, seed=0)

    assert not set(train.index) & set(test.index)
    assert len(train) + len(test) == len(df)
    assert (test["label"].mean() - df["label"].mean()) == pytest.approx(0, abs=0.02)
    assert list(train.index) == sorted(train.index) and list(test.index) == sorted(test.index)


def test_xy_uses_given_features_in_order():
    df = _accounts(["u0", "u1"])
    df.loc["u1", "label"] = 1
    a, b = FEATURE_NAMES[3], FEATURE_NAMES[1]

    X, y = xy(df, [a, b])

    assert list(X.columns) == [a, b]
    assert y.tolist() == [0, 1] and y.dtype.kind == "i"


def test_xy_defaults_to_every_feature():
    X, _ = xy(_accounts(["u0"]))
    assert list(X.columns) == FEATURE_NAMES
