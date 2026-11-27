"""Loaders for the additional datasets used for cross-dataset testing.

Every loader returns tables in the same layout as data/cresci.py, so the existing feature
code (features.py) works unchanged. Two tiers exist because the datasets differ in what
they contain:
  * content tier: profile + recent tweets (Social Honeypot, fox8-23), giving the 64 features
  * profile tier: one profile per account, no tweet text (the Bot Repository sets)

A feature a dataset cannot provide must stay missing (NaN). features.py defaults absent
fields to 0, which would silently state, for example, that no Honeypot account is verified,
so each loader lists what it lacks and that is blanked after the features are computed.
"""

from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import MAX_TWEETS_PER_ACCOUNT, RAW_ROOT
from ..features import build_account_features, user_level
from .cresci import _read_csv, USER_COLS, parse_time

# Profile sets: dataset -> does the label mean spam, or some other kind of automation?
# Results are reported separately for the spam-relevant ones, because a harmless poetry bot
# (botwiki) or a bought follower (vendor-purchased) is not what a spam moderator looks for.
PROFILE_SETS: dict[str, bool] = {
    "pronbots-2019": True,  # bots promoting adult sites
    "cresci-stock-2018": True,  # coordinated cashtag promotion
    "gilani-2017": False,
    "midterm-2018": False,
    "botwiki-2019": False,
    "verified-2019": False,  # humans only
    "celebrity-2019": False,  # humans only
    "cresci-rtbust-2019": False,
    "political-bots-2019": False,
    "botometer-feedback-2019": False,
    "vendor-purchased-2019": False,
}
# Cresci groups not used for training on tweets: spambots shipped without tweets, and fake
# followers (label 1 in the profile tier as fake accounts, but they do not spam).
CRESCI_PROFILE_ONLY: dict[str, bool] = {
    "traditional_spambots_2": True,
    "traditional_spambots_3": True,
    "traditional_spambots_4": True,
    "fake_followers": False,
}

# The Honeypot files hold only counts and lengths, so the rest cannot be computed.
HONEYPOT_MISSING = [
    "favourites_count", "listed_count", "default_profile", "default_profile_image", "name_length",
    "screen_name_digits", "has_url", "geo_enabled", "verified", "frac_replies", "frac_third_party_client",
    "n_distinct_sources", "retweets_received_per_tweet_max", "retweets_received_per_tweet_min",
    "retweets_received_per_tweet_mean", "retweets_received_per_tweet_median",
]

# fox8's bots were found by searching for ChatGPT's self-disclosure. Left in, a text model
# would just learn this phrase and look far better than it is. The filter is applied to every
# account so that it cannot itself separate the classes.
# Yang & Menczer (2023) then took every account linking to three websites, so naming those
# sites gives the label away in the same way.
SELF_REVEAL_RE = re.compile(r"\bas an ai\b|\bai language model\b|\bi'?m sorry,? but i cannot\b"
                            r"|fox8\.news|cryptnomics|globaleconomics", re.I)

HONEYPOT_DIR = RAW_ROOT / "caverlee-2011" / "social_honeypot_icwsm_2011"


def _cap_recent(tweets: pd.DataFrame) -> pd.DataFrame:
    """Keep each account's most recent tweets, the same limit as the Cresci loader."""
    tweets = tweets.sort_values(["user_id", "time"], ascending=[True, False])
    return tweets.groupby("user_id", sort=False).head(MAX_TWEETS_PER_ACCOUNT).reset_index(drop=True)


# ---------------------------------------------------------------- Social Honeypot
def _read_honeypot_users(name: str, group: str, label: int) -> pd.DataFrame:
    cols = ["id", "created_at", "collected_at", "friends_count", "followers_count", "statuses_count",
            "screen_name_length", "description_length"]
    df = pd.read_csv(HONEYPOT_DIR / name, sep="\t", header=None, names=cols, dtype=str)
    df["group"], df["label"] = group, label
    return df


def _read_honeypot_tweets(name: str) -> pd.DataFrame:
    # quoting=3: tweets contain unbalanced quotes that would otherwise swallow following lines.
    df = pd.read_csv(HONEYPOT_DIR / name, sep="\t", header=None, names=["user_id", "id", "text", "created_at"],
                     dtype=str, quoting=3, on_bad_lines="skip", encoding="utf-8", encoding_errors="replace")
    df = df.dropna(subset=["user_id"])
    df["time"] = pd.to_datetime(df["created_at"], errors="coerce", utc=True)
    return _cap_recent(df.drop(columns="created_at"))


def load_honeypot() -> tuple[pd.DataFrame, pd.DataFrame]:
    users = pd.concat([
        _read_honeypot_users("content_polluters.txt", "honeypot_polluters", 1),
        _read_honeypot_users("legitimate_users.txt", "honeypot_legitimate", 0),
    ], ignore_index=True)
    tweets = pd.concat([
        _read_honeypot_tweets("content_polluters_tweets.txt"),
        _read_honeypot_tweets("legitimate_users_tweets.txt"),
    ], ignore_index=True)
    return users, tweets


def honeypot_features(users: pd.DataFrame, tweets: pd.DataFrame) -> pd.DataFrame:
    # user_level expects Twitter's column names; dates arrive as plain timestamps.
    u = users.assign(screen_name="", timestamp=users["created_at"], created_at=None)
    df = build_account_features(u, tweets)
    lengths = users.set_index(users["id"].astype(str))[["screen_name_length", "description_length"]].astype(float)
    # Some IDs are listed twice; clean() later resolves those rows, including conflicting labels.
    lengths = lengths[~lengths.index.duplicated()]
    df["screen_name_length"] = lengths["screen_name_length"].reindex(df.index)
    df["description_length"] = lengths["description_length"].reindex(df.index)
    df["has_description"] = (df["description_length"] > 0).astype(float)
    df[HONEYPOT_MISSING] = np.nan
    return df


# ---------------------------------------------------------------- fox8-23
def load_fox8(path: Path = RAW_ROOT / "fox8-23" / "fox8_23_dataset.ndjson.gz") -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Users, tweets and the number of self-disclosing tweets removed."""
    user_rows, tweet_rows, removed = [], [], 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            uid, tweets = str(rec["user_id"]), rec["user_tweets"]
            if not tweets:
                continue
            # Each tweet embeds the profile as it was when collected; the first one is enough.
            profile = tweets[0]["user"]
            bot = rec["label"] == "bot"
            user_rows.append({
                "id": uid, "group": "fox8_bots" if bot else "fox8_humans", "label": int(bot),
                **{k: profile.get(k) for k in USER_COLS if k in profile and k != "id"},
            })
            for t in tweets:
                text = t.get("text") or ""
                if SELF_REVEAL_RE.search(text):
                    removed += 1
                    continue
                tweet_rows.append({
                    "user_id": uid, "id": str(t["id"]), "text": text, "source": t.get("source"),
                    "in_reply_to_status_id": t.get("in_reply_to_status_id"),
                    "retweeted_status_id": (t.get("retweeted_status") or {}).get("id"),
                    "retweet_count": t.get("retweet_count"), "created_at": t.get("created_at"),
                })
    tweets = pd.DataFrame(tweet_rows)
    tweets["time"] = parse_time(tweets["created_at"])
    return pd.DataFrame(user_rows), _cap_recent(tweets), removed


# ---------------------------------------------------------------- profile tier
def _finish_profiles(u: pd.DataFrame, source: str, spam_relevant: bool) -> pd.DataFrame:
    """Profile features for the accounts in `u`; `probe` is when the profile was collected."""
    out = user_level(u)
    created = parse_time(u["created_at"]).set_axis(out.index)
    probe = pd.to_datetime(u["probe"], errors="coerce", utc=True, format="mixed").set_axis(out.index)
    out["account_age_days"] = ((probe - created).dt.total_seconds() / 86400.0).clip(lower=1.0)
    out["tweets_per_day_lifetime"] = out["statuses_count"] / out["account_age_days"]
    out["source"], out["spam_relevant"] = source, spam_relevant
    return out.drop(columns=["_created_at", "screen_name"], errors="ignore")


def load_profile_set(name: str) -> pd.DataFrame:
    """One Bot Repository set. Accounts without a label are dropped (celebrity-2019 has many)."""
    folder = RAW_ROOT / name
    labels = pd.read_csv(folder / f"{name}.tsv", sep="\t", header=None, names=["id", "bot"], dtype=str)
    labels = labels.drop_duplicates("id").set_index("id")["bot"]
    rows = []
    if name == "midterm-2018":
        for r in json.loads((folder / "midterm-2018_processed_user_objects.json").read_text(encoding="utf-8")):
            rows.append({**r, "id": str(r["user_id"]), "created_at": r["user_created_at"], "probe": r["probe_timestamp"]})
    else:
        for r in json.loads((folder / f"{name}_tweets.json").read_text(encoding="utf-8")):
            # The record's own created_at is the tweet seen when the profile was collected.
            rows.append({**r["user"], "id": str(r["user"]["id"]), "probe": r["created_at"]})
    u = pd.DataFrame(rows).drop_duplicates("id")
    u = u[u["id"].isin(labels.index)].reset_index(drop=True)
    u["label"] = (u["id"].map(labels) == "bot").astype(int)
    u["group"] = name
    return _finish_profiles(u, name, PROFILE_SETS[name])


def load_cresci_profile_group(group: str) -> pd.DataFrame:
    """A Cresci-2017 group that is used in the profile tier only."""
    path = next(p for p in (RAW_ROOT / "cresci-2017").rglob("users.csv") if p.parent.name in (group, group + ".csv"))
    u = _read_csv(path, USER_COLS)
    u["label"], u["group"] = 1, group
    # `crawled_at` and `updated` are the collection date; which one is filled varies by group.
    probe = u["crawled_at"] if "crawled_at" in u else pd.Series(index=u.index, dtype=object)
    u["probe"] = probe.fillna(u["updated"]) if "updated" in u else probe
    return _finish_profiles(u, "cresci-2017-profile", CRESCI_PROFILE_ONLY[group])
