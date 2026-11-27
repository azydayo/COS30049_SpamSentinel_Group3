"""Tests for the profile/pasted-tweet feature builder (parity with A2 code)."""
from pathlib import Path

import pandas as pd
import pytest
from spamsentinel_ml.export import load_bundle
from spamsentinel_ml.features import content_and_activity, user_level

from app.services.features import (
    ProfileInput, TweetInput, build_features, feature_warnings, normalise_tweet,
)

FINAL_BUNDLE = Path(__file__).resolve().parents[2] / "models" / "spamsentinel_final.joblib"


def test_bare_link_gets_scheme():
    assert normalise_tweet(TweetInput("see example.com/page now", False)) == "see https://example.com/page now"
    assert normalise_tweet(TweetInput("bit.ly/x", False)) == "https://bit.ly/x"


def test_not_links_are_left_alone():
    for text in ["e.g. this", "mail me at a@b.com", "it costs 3.5", "https://x.com/a", "www.site.org"]:
        assert normalise_tweet(TweetInput(text, False)) == text


def test_dotted_words_that_are_not_links_are_unchanged():  # R8
    for text in ["file.txt", "node.js rocks", "Dr.Smith", "mid-sentence.Next one", "#tag.com"]:
        assert normalise_tweet(TweetInput(text, False)) == text


def test_known_link_shapes_are_rewritten():  # R8
    for text in ["pic.twitter.com/abc", "t.co/abc", "News.COM.au"]:
        assert normalise_tweet(TweetInput(text, False)) == "https://" + text


def test_repost_gets_rt_prefix_once():
    assert normalise_tweet(TweetInput("hello", True)).startswith("RT @")
    assert normalise_tweet(TweetInput("RT @a: hi", True)) == "RT @a: hi"


def test_matches_a2_code_on_the_same_text():
    tweets = [TweetInput("Win a prize at example.com/win #deal", False), TweetInput("hi @friend", True)]
    profile = ProfileInput("deals4u", 12, 900, 3400, "Best deals")
    ours = build_features(profile, tweets)
    users = pd.DataFrame([{"id": "1", "screen_name": "deals4u", "followers_count": 12, "friends_count": 900,
                           "statuses_count": 3400, "description": "Best deals", "created_at": None}])
    raw = pd.DataFrame({"user_id": "1", "text": [normalise_tweet(t) for t in tweets], "time": pd.NaT})
    a2 = user_level(users).join(content_and_activity(raw)).iloc[0]
    bundle = load_bundle(FINAL_BUNDLE)
    for f in bundle["features"]:
        assert ours[f] == pytest.approx(a2[f], nan_ok=True) or (ours[f] is None and pd.isna(a2[f])), f


def test_unusual_text_does_not_break():  # Review Focus 3
    tweets = [TweetInput(t, False) for t in ["🔥🔥 deal", "日本語のツイート", "example.com", "line one\r\nline two"]]
    feats = build_features(ProfileInput("x", 1, 2, 3, ""), tweets)
    assert feats["urls_per_tweet_mean"] > 0 and feats["frac_tweets_with_url"] == 0.25


def test_few_tweets_warns():
    assert feature_warnings([TweetInput("a", False)] * 9) and not feature_warnings([TweetInput("a", False)] * 10)
