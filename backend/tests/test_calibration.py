"""Calibration, per-user cutoff, metrics: suggestion maths, CSV rules, band use and active scores."""

import numpy as np
import pytest

from app.services.calibration import suggest_cutoff
from app.services.explainer import band_for

from test_batches import _csv, _meta, _values
from test_model import _login


def _labelled(meta, rows, labels) -> bytes:
    """A model CSV with a trailing label column."""
    raw = _csv(meta, rows).decode().rstrip("\n").split("\n")
    out = [raw[0] + ",label"] + [f"{line},{lab}" for line, lab in zip(raw[1:], labels)]
    return ("\n".join(out) + "\n").encode()


def _post(c, h, raw):
    """POST a labelled CSV to /api/calibration."""
    return c.post("/api/calibration", files={"file": ("labelled.csv", raw, "text/csv")}, headers=h)


def test_cutoff_keeps_false_alarms_at_most_10_percent():
    """The suggested cutoff is the lowest one whose false-alarm rate is within 10%."""
    rng = np.random.default_rng(0)
    scores = np.concatenate([rng.beta(2, 6, 500), rng.beta(6, 2, 500)])
    labels = np.concatenate([np.zeros(500), np.ones(500)])
    out = suggest_cutoff(scores, labels)
    assert out["false_alarm_rate"] <= 0.10 and out["n"] == 1000
    assert len(out["curve"]) == 91 and out["curve"][0]["cutoff"] == 0.05 and out["curve"][-1]["cutoff"] == 0.95
    lower = [p for p in out["curve"] if p["cutoff"] < out["suggested_cutoff"]]
    assert all(p["false_alarm_rate"] > 0.10 for p in lower)
    assert out["tpr"] > 0.5 and out["meets_target"] is True


def test_calibration_needs_50_rows_and_both_labels(client):
    """Fewer than 50 rows, one label only, or no label column are 422s."""
    h = _login(client)
    meta = _meta(client, h)
    few = _post(client, h, _labelled(meta, _values(meta, 49), [i % 2 for i in range(49)]))
    assert few.status_code == 422
    one = _post(client, h, _labelled(meta, _values(meta, 60), [1] * 60))
    assert one.status_code == 422
    nolab = _post(client, h, _csv(meta, _values(meta, 60)))
    assert nolab.status_code == 422 and nolab.json()["field"] == "label"
    ok = _post(client, h, _labelled(meta, _values(meta, 60), [i % 2 for i in range(60)]))
    assert ok.status_code == 200
    body = ok.json()
    assert body["n"] == 60 and 0.05 <= body["suggested_cutoff"] <= 0.95 and body["rejected_total"] == 0


def test_calibration_skips_bad_rows(client):
    """A bad label skips that row and is reported with row and field."""
    h = _login(client)
    meta = _meta(client, h)
    labels = [i % 2 for i in range(60)]
    labels[3] = 7
    body = _post(client, h, _labelled(meta, _values(meta, 60), labels)).json()
    assert body["n"] == 59 and body["rejected_total"] == 1
    assert body["rejected_rows"][0]["row"] == 4 and body["rejected_rows"][0]["field"] == "label"


def test_user_cutoff_moves_band_plus_minus_0_15_clipped(client):
    """PUT /api/settings sets the cutoff; the band is cutoff +/- 0.15 clipped; null resets; range checked."""
    assert band_for(0.9, [0.35, 0.65]) == (pytest.approx(0.75), 1.0)
    h = _login(client)
    r = client.put("/api/settings", json={"cutoff": 0.9}, headers=h)
    assert r.json() == {"cutoff": 0.9, "review_band": {"low": pytest.approx(0.75), "high": 1.0}}
    m = client.get("/api/model", headers=h).json()
    assert m["user_cutoff"] == 0.9 and m["review_band"]["high"] == 1.0
    assert client.put("/api/settings", json={"cutoff": 0.99}, headers=h).status_code == 422
    assert client.put("/api/settings", json={"cutoff": 0.01}, headers=h).status_code == 422
    r = client.put("/api/settings", json={"cutoff": None}, headers=h)
    assert r.json() == {"cutoff": None, "review_band": {"low": 0.35, "high": 0.65}}
    assert client.get("/api/model", headers=h).json()["user_cutoff"] is None


def test_check_uses_user_band(client):
    """The same check is labelled by the user's band; other users keep the default band."""
    h = _login(client)
    meta = _meta(client, h)
    feats = dict(zip([m["name"] for m in meta], _values(meta, 1)[0]))
    body = {"mode": "features", "features": feats}
    score = client.post("/api/predictions", json=body, headers=h).json()["spam_score"]
    client.put("/api/settings", json={"cutoff": 0.95 if score < 0.8 else 0.05}, headers=h)
    second = client.post("/api/predictions", json=body, headers=h).json()
    band = band_for(0.95 if score < 0.8 else 0.05, [0.35, 0.65])
    assert second["review_band"] == {"low": pytest.approx(band[0]), "high": pytest.approx(band[1])}
    assert second["label"] == ("likely_genuine" if score < band[0] else "likely_spam" if score > band[1] else "needs_review")
    client.post("/api/register", json={"username": "other", "password": "password123"})
    h2 = _login(client, "other", "password123")
    assert client.get("/api/model", headers=h2).json()["user_cutoff"] is None


def test_metrics_returns_active_scores(client):
    """/api/metrics gives the active entry's version and scores shape."""
    h = _login(client)
    r = client.get("/api/metrics", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["version"] == "a2-final" and set(body["scores"]) >= {"heldout", "lodo"}
    assert client.get("/api/metrics").status_code == 401


def test_no_cutoff_meets_target_is_flagged():
    """When genuine and spam scores fully overlap high, the fallback 0.95 is reported with meets_target False."""
    scores = np.full(100, 0.99)
    labels = np.array([0, 1] * 50)
    out = suggest_cutoff(scores, labels)
    assert out["suggested_cutoff"] == 0.95 and out["false_alarm_rate"] > 0.10 and out["meets_target"] is False


def _own_rows(client, h, meta, n=60):
    """Upload n synthetic rows; return the batch id."""
    raw = _csv(meta, _values(meta, n, seed=3))
    return client.post("/api/batches", files={"file": ("a.csv", raw, "text/csv")}, headers=h).json()["id"]


def test_batch_scoring_uses_user_band_and_keeps_old_labels(client):
    """A score between 0.2 and 0.65 is likely_spam under cutoff 0.05 but not under the default band; old batches keep labels."""
    h = _login(client)
    meta = _meta(client, h)
    old = _own_rows(client, h, meta)
    before = client.get(f"/api/batches/{old}", params={"sort": "row"}, headers=h).json()["accounts"]
    client.put("/api/settings", json={"cutoff": 0.05}, headers=h)  # band 0 to 0.2
    assert client.get(f"/api/batches/{old}", params={"sort": "row"}, headers=h).json()["accounts"] == before
    new = client.get(f"/api/batches/{_own_rows(client, h, meta)}", params={"sort": "row"}, headers=h).json()["accounts"]
    mid_old = [a for a in before if 0.2 < a["spam_score"] <= 0.65]
    mid_new = [a for a in new if 0.2 < a["spam_score"] <= 0.65]
    assert mid_old and mid_new
    assert all(a["label"] != "likely_spam" for a in mid_old)  # default band
    assert all(a["label"] == "likely_spam" for a in mid_new)  # user band



def test_score_pending_follows_user_band(client):
    """Scoring through claim and score_pending (the stream and takeover path) uses the owner's cutoff."""
    from sqlalchemy.orm import Session
    from app.services.batches import claim, owner_band, score_pending
    from app.services.calibration import set_user_cutoff
    from app.tables import Batch, User
    h = _login(client)
    meta = _meta(client, h)
    bid = _own_rows(client, h, meta)
    with Session(client.app.state.engine) as db:
        uid = db.get(Batch, bid).user_id
        set_user_cutoff(db, uid, 0.05)
        loaded = client.app.state.models.active(db)
        assert claim(db, bid, loaded.version.id, owner_band(db, bid, loaded))
        for _ in score_pending(db, db.get(Batch, bid), loaded):
            pass
        accts = db.get(Batch, bid).accounts
        mid = [a for a in accts if 0.2 < a.spam_score <= 0.65]
        assert mid and all(a.label == "likely_spam" for a in mid)
        assert all(a.label == ("likely_spam" if a.spam_score > 0.2 else "needs_review") for a in accts)


def test_batch_keeps_its_band_after_a_cutoff_change(client):
    """A batch scored before a new cutoff keeps the band and labels it was scored with; summary.review_band says which."""
    h = _login(client)
    meta = _meta(client, h)
    bid = _own_rows(client, h, meta)
    first = client.get(f"/api/batches/{bid}", params={"sort": "row", "page_size": 200}, headers=h).json()
    assert first["summary"]["review_band"] == {"low": 0.35, "high": 0.65}
    client.put("/api/settings", json={"cutoff": 0.9}, headers=h)
    again = client.get(f"/api/batches/{bid}", params={"sort": "row", "page_size": 200}, headers=h).json()
    assert again["summary"]["review_band"] == {"low": 0.35, "high": 0.65} and again["accounts"] == first["accounts"]
    listed = next(b for b in client.get("/api/batches", headers=h).json() if b["id"] == bid)
    assert listed["review_band"] == {"low": 0.35, "high": 0.65}
    newer = client.get(f"/api/batches/{_own_rows(client, h, meta)}", headers=h).json()["summary"]
    assert newer["review_band"] == {"low": pytest.approx(0.75), "high": 1.0}


def test_pending_batch_has_no_band_yet(client):
    """Before scoring is claimed, the listing reports review_band null (clients fall back to /api/model)."""
    h = _login(client)
    meta = _meta(client, h)
    bid = _own_rows(client, h, meta)
    listed = next(b for b in client.get("/api/batches", headers=h).json() if b["id"] == bid)
    assert listed["status"] == "pending" and listed["review_band"] is None


def test_calibration_reports_rates_at_both_band_edges():
    """Likely spam counts scores above cutoff + 0.15; spam or review counts scores at or above cutoff - 0.15."""
    rng = np.random.default_rng(1)
    scores = np.concatenate([rng.beta(2, 6, 400), rng.beta(6, 2, 400)])
    labels = np.concatenate([np.zeros(400), np.ones(400)])
    out = suggest_cutoff(scores, labels)
    low, high = band_for(out["suggested_cutoff"], [0, 1])
    assert out["review_band"] == {"low": pytest.approx(low), "high": pytest.approx(high)}
    neg, pos = scores[labels == 0], scores[labels == 1]
    assert out["labelled_spam"] == {"threshold": pytest.approx(high), "false_alarm_rate": pytest.approx((neg > high).mean()),
                                    "tpr": pytest.approx((pos > high).mean())}
    assert out["flagged_or_review"] == {"threshold": pytest.approx(low), "false_alarm_rate": pytest.approx((neg >= low).mean()),
                                        "tpr": pytest.approx((pos >= low).mean())}
    # The labelled-spam pair is never looser than the cutoff itself, the review pair never tighter.
    assert out["labelled_spam"]["false_alarm_rate"] <= out["false_alarm_rate"] <= out["flagged_or_review"]["false_alarm_rate"]
    assert out["warnings"] == []


def test_calibration_warns_when_a_label_is_unreachable():
    """A cutoff of 0.85 or more leaves no room above the band; 0.15 or less leaves none below it."""
    high = suggest_cutoff(np.full(100, 0.99), np.array([0, 1] * 50))  # falls back to 0.95
    assert high["labelled_spam"]["false_alarm_rate"] == 0 and high["labelled_spam"]["tpr"] == 0
    assert high["warnings"] == ["No account can be labelled likely spam at this cutoff."]
    scores = np.concatenate([np.full(50, 0.01), np.full(50, 0.99)])
    low = suggest_cutoff(scores, np.array([0] * 50 + [1] * 50))  # 0.05 already has no false alarms
    assert low["suggested_cutoff"] == 0.05 and low["flagged_or_review"]["false_alarm_rate"] == 1.0
    assert low["warnings"] == ["No account can be labelled likely genuine at this cutoff."]


def test_calibration_endpoint_returns_the_rate_pairs(client):
    """POST /api/calibration carries labelled_spam, flagged_or_review, review_band and warnings."""
    h = _login(client)
    meta = _meta(client, h)
    body = _post(client, h, _labelled(meta, _values(meta, 60), [i % 2 for i in range(60)])).json()
    assert set(body) >= {"labelled_spam", "flagged_or_review", "review_band", "warnings"}
    for pair in ("labelled_spam", "flagged_or_review"):
        assert set(body[pair]) == {"threshold", "false_alarm_rate", "tpr"}
        assert 0 <= body[pair]["false_alarm_rate"] <= 1 and 0 <= body[pair]["tpr"] <= 1
