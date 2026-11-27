"""Pool all sources into one dataset per tier, for cross-dataset experiments.

Accounts appearing in several sources are kept once. fox8's humans were drawn from other
benchmarks, so without this a model could be tested on accounts it trained on. The copy with
tweets wins, and an account labelled differently by two sources is dropped.

Cresci keeps its existing train/test split so the earlier results remain comparable; other
sources get a new stratified split by group.

Usage:  python ml/scripts/build_pooled.py
Outputs (data/processed/):
  pooled_content.csv   Cresci + Social Honeypot + fox8-23 (profile and tweet features)
  pooled_profile.csv   every source, profile features only
  pooled_report.json   counts, duplicates removed, and which feature each source can provide
(data/interim/): tweets_honeypot.parquet, tweets_fox8.parquet, for the text models
"""

from __future__ import annotations

import _common  # noqa: F401
import numpy as np
import pandas as pd

from _common import log, write_json
from spamsentinel_ml.config import INTERIM_DIR, PROCESSED_DIR
from spamsentinel_ml.data.sources import (CRESCI_PROFILE_ONLY, PROFILE_SETS, honeypot_features, load_cresci_profile_group,
                                          load_fox8, load_honeypot, load_profile_set)
from spamsentinel_ml.features import FEATURE_NAMES, build_account_features
from spamsentinel_ml.preprocess import clean, split

# Profile features, in registry order: everything not derived from the tweets themselves.
PROFILE_FEATURES = ["followers_count", "followees_count", "follower_followee_ratio", "statuses_count",
                    "favourites_count", "listed_count", "account_age_days", "tweets_per_day_lifetime",
                    "default_profile", "default_profile_image", "has_description", "description_length",
                    "name_length", "screen_name_length", "screen_name_digits", "has_url", "geo_enabled", "verified"]
SPAM_RELEVANT_CONTENT = {"cresci", "honeypot", "fox8"}


def split_new(df: pd.DataFrame) -> pd.DataFrame:
    train, test = split(df)
    return pd.concat([train.assign(split="train"), test.assign(split="test")])


def build_content() -> tuple[pd.DataFrame, dict]:
    report: dict = {}
    train = pd.read_csv(PROCESSED_DIR / "train.csv", index_col="user_id", dtype={"user_id": str}).assign(split="train")
    test = pd.read_csv(PROCESSED_DIR / "test.csv", index_col="user_id", dtype={"user_id": str}).assign(split="test")
    cresci = pd.concat([train, test]).assign(source="cresci")
    log(f"cresci: {len(cresci):,} accounts")

    users, tweets = load_honeypot()
    log(f"honeypot: {len(users):,} users, {len(tweets):,} tweets kept")
    tweets[["user_id", "id", "text", "time"]].to_parquet(INTERIM_DIR / "tweets_honeypot.parquet")
    hp, report["honeypot_cleaning"] = clean(honeypot_features(users, tweets).drop(columns="screen_name", errors="ignore"))
    hp = split_new(hp).assign(source="honeypot")

    users, tweets, removed = load_fox8()
    report["fox8_self_disclosing_tweets_removed"] = removed
    log(f"fox8: {len(users):,} users, {len(tweets):,} tweets kept, {removed:,} self-disclosing tweets removed")
    tweets[["user_id", "id", "text", "time"]].to_parquet(INTERIM_DIR / "tweets_fox8.parquet")
    fx, report["fox8_cleaning"] = clean(build_account_features(users, tweets).drop(columns="screen_name", errors="ignore"))
    fx = split_new(fx).assign(source="fox8")

    # Earlier sources win; Cresci is first so its established split never changes.
    pooled = dedupe([cresci, hp, fx], report, "content_duplicates")
    pooled["spam_relevant"] = pooled["source"].isin(SPAM_RELEVANT_CONTENT)
    return pooled, report


def dedupe(frames: list[pd.DataFrame], report: dict, key: str) -> pd.DataFrame:
    df = pd.concat(frames)
    df.index = df.index.astype(str)
    df.index.name = "user_id"
    conflict = df.groupby(level=0)["label"].transform("nunique") > 1
    repeated = df.index.duplicated(keep="first")
    report[key] = {"accounts_with_conflicting_labels": int(df[conflict].index.nunique()),
                   "duplicate_rows_removed": int((repeated & ~conflict.to_numpy()).sum())}
    return df[~conflict.to_numpy() & ~repeated]


def build_profile(content: pd.DataFrame, report: dict) -> pd.DataFrame:
    # Content-tier accounts come first so they win: the two tiers must agree on those accounts.
    frames = [content.reindex(columns=["group", "label", "source", "spam_relevant", "split", *PROFILE_FEATURES])]
    extra = []
    for name in PROFILE_SETS:
        df = load_profile_set(name)
        log(f"{name}: {len(df):,} accounts, {int(df['label'].sum()):,} bots")
        extra.append(df)
    for group in CRESCI_PROFILE_ONLY:
        df = load_cresci_profile_group(group)
        log(f"{group}: {len(df):,} accounts")
        extra.append(df)
    for df in extra:
        df.index = df.index.astype(str)
        df[PROFILE_FEATURES] = df[PROFILE_FEATURES].replace([np.inf, -np.inf], np.nan).astype(float)
    new = pd.concat(extra)
    new = new[new[["followers_count", "followees_count", "statuses_count"]].notna().all(axis=1)]
    # Split per group, so each set stays represented on both sides of the split.
    new = pd.concat([split_new(g) for _, g in new.groupby("group") if len(g) >= 10])
    frames.append(new.reindex(columns=frames[0].columns))
    return dedupe(frames, report, "profile_duplicates")


def availability(df: pd.DataFrame, features: list[str]) -> dict:
    """Share of each source's accounts with a value, per feature."""
    return df.groupby("source")[features].apply(lambda g: g.notna().mean().round(3)).to_dict(orient="index")


def main() -> None:
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    content, report = build_content()
    profile = build_profile(content, report)
    content.to_csv(PROCESSED_DIR / "pooled_content.csv")
    profile.to_csv(PROCESSED_DIR / "pooled_profile.csv")

    for name, df in [("content", content), ("profile", profile)]:
        report[f"{name}_counts"] = (df.groupby(["source", "group", "label"]).size().rename("accounts")
                                    .reset_index().to_dict(orient="records"))
        report[f"{name}_total"] = len(df)
    report["content_feature_availability"] = availability(content, FEATURE_NAMES)
    report["profile_feature_availability"] = availability(profile, PROFILE_FEATURES)
    write_json(PROCESSED_DIR / "pooled_report.json", report)
    log(f"done: content tier {len(content):,} accounts, profile tier {len(profile):,}; "
        f"duplicates {report['content_duplicates']} / {report['profile_duplicates']}")


if __name__ == "__main__":
    main()
