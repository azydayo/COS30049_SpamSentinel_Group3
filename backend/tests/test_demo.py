"""The demo batch: synthetic rows only, recreated whenever it is missing or expired."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.demo import make_demo_batch
from app.tables import Batch, BatchAccount

from test_model import _login


def _demo(client):
    """The demo user's batches as the API lists them."""
    return client.get("/api/batches", headers=_login(client)).json()


def test_demo_batch_present_at_startup(client):
    """A fresh app already holds the demo batch for the demo user."""
    rows = _demo(client)
    assert [b["name"] for b in rows] == ["Demo batch"] and rows[0]["total"] == 40


def test_demo_batch_recreated_when_missing(client):
    """Deleting or expiring the demo batch brings a new one back on the next listing."""
    h = _login(client)
    first = _demo(client)[0]
    assert client.delete(f"/api/batches/{first['id']}", headers=h).status_code == 204
    second = _demo(client)
    assert len(second) == 1 and second[0]["name"] == "Demo batch" and second[0]["created"] > first["created"]
    with Session(client.app.state.engine) as db:
        db.get(Batch, second[0]["id"]).expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
        db.commit()
    third = _demo(client)
    assert len(third) == 1 and third[0]["created"] > second[0]["created"]
    assert third[0]["expires_at"] > datetime.now(timezone.utc).isoformat()


def test_demo_batch_not_duplicated(client):
    """Listing twice keeps exactly one demo batch."""
    _demo(client)
    assert len(_demo(client)) == 1


def test_demo_rows_are_synthetic(client):
    """Every account_ref starts with demo-, and the rows come from make_demo_batch's seeded draw."""
    with Session(client.app.state.engine) as db:
        refs = db.scalars(select(BatchAccount.account_ref)).all()
    assert len(refs) == 40 and all(r.startswith("demo-") for r in refs)
    bundle = client.app.state.models.get("a2-final").bundle
    df = make_demo_batch(bundle)
    assert list(df["account_ref"])[:2] == ["demo-01", "demo-02"] and len(df) == 40
    assert list(df.columns) == ["account_ref"] + list(bundle["features"])
    assert df.equals(make_demo_batch(bundle))


def test_other_users_do_not_see_the_demo_batch(client):
    """Only the demo user owns it."""
    client.post("/api/register", json={"username": "other", "password": "password123"})
    assert client.get("/api/batches", headers=_login(client, "other", "password123")).json() == []


def test_listing_survives_missing_model(client):
    """If no model loads, the demo user's listing still answers (without a demo batch) instead of a 503."""
    from app.errors import ApiError
    client.app.state.models.active = lambda db: (_ for _ in ()).throw(ApiError(503, "no model"))
    h = _login(client)
    with Session(client.app.state.engine) as db:
        for b in db.scalars(select(Batch)).all():
            db.delete(b)
        db.commit()
    r = client.get("/api/batches", headers=h)
    assert r.status_code == 200 and r.json() == []
