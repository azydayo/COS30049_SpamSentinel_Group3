"""Build the 64 A2 account features from a typed-in profile and pasted tweets.

The A2 code in ml/ stays the only place the feature maths lives; this module only
shapes web-form input into the frames those functions expect.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd
from spamsentinel_ml.features import FEATURE_NAMES, content_and_activity, user_level

MIN_RELIABLE_TWEETS = 10

# A word of dot-separated labels ending in a 2-6 letter TLD, with an optional path.
# Not preceded by @ # / . - or a word character, so emails, existing URLs and the
# tail of longer hostnames are skipped.
_BARE_LINK = re.compile(r"(?<![@/#.\-\w])((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,6})(?![\w@-])(/\S*)?")


# TLDs trusted to mean a link when no path follows (R8); stops "file.txt" or "Dr.Smith".
_LINK_TLDS = {"com", "org", "net", "edu", "gov", "io", "co", "ly", "me", "gl", "to", "tv", "info",
              "biz", "app", "dev", "news", "uk", "au", "us", "ca", "de", "fr", "jp", "vn"}


@dataclass(frozen=True)
class ProfileInput:
    """Profile fields a user types in for the account being checked."""
    screen_name: str
    followers: int
    following: int
    posts: int
    bio: str


@dataclass(frozen=True)
class TweetInput:
    """One pasted tweet and whether it is a repost."""
    text: str
    repost: bool


def _add_scheme(m: re.Match) -> str:
    # A2's URL regex already counts "www." links, so leave those untouched.
    if m.group(1).lower().startswith("www."):
        return m.group(0)
    # Without a path, only well-known TLDs count; otherwise "file.txt" or "Dr.Smith" would look like links.
    if not m.group(2) and m.group(1).rsplit(".", 1)[1].lower() not in _LINK_TLDS:
        return m.group(0)
    return "https://" + m.group(0)


def normalise_tweet(t: TweetInput) -> str:
    """Make text copied from X's website look like the API text A2 trained on.

    The website shows links without a scheme and reposts without the "RT @user:"
    prefix, so A2's URL and retweet detection would miss both.
    """
    text = _BARE_LINK.sub(_add_scheme, t.text)
    if t.repost and not re.match(r"^RT @\w+", text):
        text = "RT @someone: " + text
    return text


def build_features(profile: ProfileInput, tweets: list[TweetInput]) -> dict[str, float | None]:
    """Run A2's feature functions on one account; None where a feature is missing.

    Dates are not available from pasted text, so created_at and tweet time are
    missing and the date-based features come out as None.
    """
    # The caller must reject an empty tweet list before calling this.
    users = pd.DataFrame([{
        "id": "1", "screen_name": profile.screen_name, "followers_count": profile.followers,
        "friends_count": profile.following, "statuses_count": profile.posts,
        "description": profile.bio, "created_at": None,
    }])
    raw = pd.DataFrame({"user_id": "1", "text": [normalise_tweet(t) for t in tweets], "time": pd.NaT})
    row = user_level(users).join(content_and_activity(raw))
    # Joined as build_account_features does, minus the date-based account-age columns.
    row["account_age_days"] = np.nan
    row["tweets_per_day_lifetime"] = np.nan
    vals = row.iloc[0]
    out: dict[str, float | None] = {}
    for name in FEATURE_NAMES:
        v = vals.get(name, np.nan)
        out[name] = None if pd.isna(v) or np.isinf(v) else float(v)
    return out


def feature_warnings(tweets: list[TweetInput]) -> list[str]:
    """Tell the user when too few tweets were pasted for stable features."""
    if len(tweets) < MIN_RELIABLE_TWEETS:
        return ["Fewer than 10 tweets: features from so few tweets are unreliable."]
    return []


def to_model_frame(features: dict, model_features: list[str]) -> pd.DataFrame:
    """One-row frame in the model's column order (None becomes NaN for the imputer)."""
    return pd.DataFrame([{f: features.get(f) for f in model_features}], columns=model_features).astype(float)
