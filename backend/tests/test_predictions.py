"""Single checks: exact explanations, validation, privacy of stored rows, history and samples."""

import json
import math
import time
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.services.explainer import band_for, explain, label_for
from app.services.features import to_model_frame
from app.tables import Prediction

SAMPLES = json.loads((Path(__file__).resolve().parents[2] / "models" / "sample_accounts.json").read_text("utf-8"))

TWEETS = [{"text": f"Walked the dog by the river number {i}, lovely weather today", "repost": False} for i in range(12)]
PROFILE = {"screen_name": "river_walker", "followers": 120, "following": 150, "posts": 900, "bio": "Dog person."}


def _login(c, username="demo", password="spamsentinel-demo"):
    """Auth header for the demo user or a given one."""
    r = c.post("/api/login", json={"username": username, "password": password})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _profile_body(tweets=None):
    """A valid profile-mode body."""
    return {"mode": "profile", "profile": PROFILE, "tweets": TWEETS if tweets is None else tweets}


def _sample_features(client, h):
    """Model-only features of the first sample, as the API serves them."""
    return client.get("/api/samples", headers=h).json()[0]["features"]


def test_band_and_label_helpers():
    assert band_for(None, [0.35, 0.65]) == (0.35, 0.65)
    assert band_for(0.1, [0.35, 0.65]) == (0.0, pytest.approx(0.25))
    assert band_for(0.95, [0.35, 0.65]) == (pytest.approx(0.8), 1.0)
    band = (0.35, 0.65)
    assert label_for(0.66, band) == "likely_spam" and label_for(0.34, band) == "likely_genuine"
    assert label_for(0.65, band) == "needs_review" and label_for(0.35, band) == "needs_review"


def test_contributions_sum_to_model_log_odds(client):
    with Session(client.app.state.engine) as db:
        bundle = client.app.state.models.active(db).bundle
    for s in SAMPLES:
        row = to_model_frame(s["features"], bundle["features"])
        p = float(bundle["model"].predict_proba(row)[0, 1])
        intercept, contribs = explain(bundle, row)
        assert intercept + sum(c.contribution for c in contribs) == pytest.approx(math.log(p / (1 - p)))
        sizes = [abs(c.contribution) for c in contribs]
        assert sizes == sorted(sizes, reverse=True)
        assert "typical genuine" in contribs[0].note


def test_profile_check_returns_score_label_and_reasons(client):
    h = _login(client)
    r = client.post("/api/predictions", json=_profile_body(), headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert 0 <= d["spam_score"] <= 1
    assert d["label"] in ("likely_spam", "likely_genuine", "needs_review")
    assert d["needs_review"] == (d["label"] == "needs_review")
    assert d["review_band"] == {"low": 0.35, "high": 0.65}
    assert len(d["contributions"]) == 38 and len(d["features"]) == 38
    assert d["model_version"] and d["warnings"] == []
    assert {"feature", "value", "contribution", "toward", "note"} <= set(d["contributions"][0])


def test_few_tweets_warns(client):
    r = client.post("/api/predictions", json=_profile_body(TWEETS[:3]), headers=_login(client))
    assert r.status_code == 200 and r.json()["warnings"]


def test_features_mode_scores_a_sample(client):
    h = _login(client)
    r = client.post("/api/predictions", json={"mode": "features", "features": _sample_features(client, h)}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["spam_score"] == pytest.approx(SAMPLES[0]["model_spam_score"], abs=1e-6)


def test_features_mode_rejects_missing_feature_422_naming_it(client):
    h = _login(client)
    f = _sample_features(client, h)
    gone = next(iter(f))
    del f[gone]
    r = client.post("/api/predictions", json={"mode": "features", "features": f}, headers=h)
    assert r.status_code == 422 and r.json()["field"] == gone
    f[gone] = 1
    f["not_a_feature"] = 1
    r = client.post("/api/predictions", json={"mode": "features", "features": f}, headers=h)
    assert r.status_code == 422 and r.json()["field"] == "not_a_feature"


def test_features_mode_rejects_out_of_range_value_422(client):
    h = _login(client)
    meta = client.get("/api/model", headers=h).json()["features"]
    count = next(m["name"] for m in meta if m["valid_range"]["min"] == 0 and m["valid_range"]["max"] is None
                 and not m["binary"])
    frac = next(m["name"] for m in meta if m["name"].startswith("frac_"))
    for name, bad in ((count, -1), (frac, 1.5)):
        f = _sample_features(client, h)
        f[name] = bad
        r = client.post("/api/predictions", json={"mode": "features", "features": f}, headers=h)
        assert r.status_code == 422 and r.json()["field"] == name


def test_more_than_200_tweets_is_422(client):
    r = client.post("/api/predictions", json=_profile_body(TWEETS[:1] * 201), headers=_login(client))
    assert r.status_code == 422 and r.json()["field"] == "tweets"


def test_empty_tweet_list_is_422(client):
    r = client.post("/api/predictions", json=_profile_body([]), headers=_login(client))
    assert r.status_code == 422 and r.json()["field"] == "tweets"


def test_tweet_over_1000_chars_is_422(client):
    r = client.post("/api/predictions", json=_profile_body([{"text": "a" * 1001, "repost": False}]),
                    headers=_login(client))
    assert r.status_code == 422 and r.json()["field"] == "tweets"


def test_stored_check_has_no_text(client):
    h = _login(client)
    body = _profile_body([{"text": "zebra-marmalade-unique-phrase", "repost": False}])
    assert client.post("/api/predictions", json=body, headers=h).status_code == 200
    with Session(client.app.state.engine) as db:
        rows = db.query(Prediction).all()
        assert len(rows) == 1
        blob = " ".join(str(getattr(rows[0], c.name)) for c in Prediction.__table__.columns)
    assert "zebra" not in blob and "river_walker" not in blob and "Dog person" not in blob
    assert {c.name for c in Prediction.__table__.columns} == {
        "id", "user_id", "created", "model_version", "input_mode", "spam_score", "label", "needs_review",
        "contributions_json"}


def test_history_only_shows_own_checks(client):
    demo = _login(client)
    client.post("/api/register", json={"username": "other", "password": "other-pass-123"})
    other = _login(client, "other", "other-pass-123")
    client.post("/api/predictions", json=_profile_body(), headers=demo)
    assert len(client.get("/api/predictions", headers=demo).json()) == 1
    assert client.get("/api/predictions", headers=other).json() == []
    label = client.get("/api/predictions", headers=demo).json()[0]["label"]
    assert len(client.get(f"/api/predictions?label={label}", headers=demo).json()) == 1


def test_delete_other_users_check_is_404(client):
    demo = _login(client)
    client.post("/api/register", json={"username": "other", "password": "other-pass-123"})
    other = _login(client, "other", "other-pass-123")
    pid = client.post("/api/predictions", json=_profile_body(), headers=demo).json()["id"]
    assert client.delete(f"/api/predictions/{pid}", headers=other).status_code == 404
    assert client.delete(f"/api/predictions/{pid}", headers=demo).status_code == 204
    assert client.get("/api/predictions", headers=demo).json() == []


def test_requires_sign_in(client):
    assert client.post("/api/predictions", json=_profile_body()).status_code == 401
    assert client.get("/api/samples").status_code == 401


def test_samples_have_model_features_only(client):
    h = _login(client)
    names = {m["name"] for m in client.get("/api/model", headers=h).json()["features"]}
    samples = client.get("/api/samples", headers=h).json()
    assert len(samples) == 12 and len(names) == 38
    for s in samples:
        assert set(s) == {"sample_id", "kind", "source", "true_label", "features"}
        assert set(s["features"]) == names


def test_single_check_under_2_seconds(client):
    h = _login(client)
    client.post("/api/predictions", json=_profile_body(), headers=h)  # warm
    t = time.perf_counter()
    r = client.post("/api/predictions", json=_profile_body(), headers=h)
    assert r.status_code == 200 and time.perf_counter() - t < 2


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_features_mode_rejects_non_finite_422(client, bad):
    h = _login(client)
    f = _sample_features(client, h)
    name = next(iter(f))
    f[name] = 0
    raw = json.dumps({"mode": "features", "features": f}).replace(f'"{name}": 0,', f'"{name}": {bad},', 1)
    r = client.post("/api/predictions", content=raw, headers={**h, "Content-Type": "application/json"})
    assert r.status_code == 422 and r.json()["field"] == name


def test_note_numbers_have_no_exponent():
    from app.services.explainer import _g
    assert _g(1234) == "1,200" and _g(0.0456) == "0.046" and _g(3) == "3" and _g(None) == "n/a"
    assert _g(150) == "150" and _g(1234567) == "1,200,000" and _g(12.34) == "12"


def test_whitespace_only_tweet_is_422(client):
    r = client.post("/api/predictions", json=_profile_body([{"text": "   	 ", "repost": False}]),
                    headers=_login(client))
    assert r.status_code == 422 and r.json()["field"] == "tweets"


def test_created_is_utc_aware(client):
    h = _login(client)
    client.post("/api/predictions", json=_profile_body(), headers=h)
    assert client.get("/api/predictions", headers=h).json()[0]["created"].endswith("+00:00")
