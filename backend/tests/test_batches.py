"""Batch tests: CSV reading, scoring with progress, triage queries, reviews, exports, expiry and model switching."""

import csv
import io
import json
import random
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.batches import parse_csv, purge_expired
from app.tables import Batch, BatchAccount, Review

from test_model import _app_client, _entry, _login


def _meta(c, h) -> list[dict]:
    """Feature metadata of the active model, as the API serves it."""
    return c.get("/api/model", headers=h).json()["features"]


def _values(meta: list[dict], n: int, seed: int = 1) -> list[list[float]]:
    """n synthetic rows with every value inside the feature's typical range (nothing from real accounts)."""
    rnd = random.Random(seed)
    rows = []
    for _ in range(n):
        row = []
        for m in meta:
            lo, hi = m["typical_range"]["p01"], m["typical_range"]["p99"]
            v = float(rnd.randint(0, 1)) if m["binary"] else rnd.uniform(lo, hi)
            row.append(round(v) if m["integer"] and not m["binary"] else v)
        rows.append(row)
    return rows


def _csv(meta, rows, sep=",", refs=None, bom=False, tail="") -> bytes:
    """Write rows as CSV text with the model's columns (plus account_ref when refs are given)."""
    head = [m["name"] for m in meta] + (["account_ref"] if refs else [])
    lines = [sep.join(head)]
    for i, r in enumerate(rows):
        cells = [str(v) for v in r] + ([refs[i]] if refs else [])
        lines.append(sep.join(cells))
    return (("﻿" if bom else "") + "\n".join(lines) + "\n" + tail).encode("utf-8")


def _upload(c, h, raw: bytes):
    """POST a CSV as the multipart file field."""
    return c.post("/api/batches", files={"file": ("accounts.csv", raw, "text/csv")}, headers=h)


def _events(c, h, bid) -> list[tuple[str, dict]]:
    """Read the whole event stream as (event, data) pairs."""
    out, ev = [], None
    with c.stream("GET", f"/api/batches/{bid}/events", headers=h) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            if line.startswith("event: "):
                ev = line[7:]
            elif line.startswith("data: "):
                out.append((ev, json.loads(line[6:])))
    return out


@pytest.fixture
def ctx(client):
    """The client, the demo user's auth header and the model's feature metadata."""
    h = _login(client)
    return client, h, _meta(client, h)


def _batch(ctx, n=5, **kw):
    """Upload n valid synthetic rows and return the id."""
    c, h, meta = ctx
    r = _upload(c, h, _csv(meta, _values(meta, n), **kw))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_upload_scores_after_events_stream(ctx):
    """Upload stores unscored rows; the stream reports progress every 100 rows then a summary."""
    c, h, meta = ctx
    r = _upload(c, h, _csv(meta, _values(meta, 250)))
    body = r.json()
    assert body["status"] == "pending" and body["total"] == 250 and body["rejected_rows"] == []
    assert body["expires_at"].endswith("+00:00")
    assert c.get("/api/batches", headers=h).json()[0]["scored"] == 0
    ev = _events(c, h, body["id"])
    assert [e for e, _ in ev] == ["progress", "progress", "progress", "done"]
    assert [d["scored"] for e, d in ev if e == "progress"] == [100, 200, 250]
    done = ev[-1][1]
    assert done["total"] == 250 and done["scored"] == 250 and done["model_version"] == "a2-final"
    assert sum(done["counts"].values()) == 250
    got = c.get(f"/api/batches/{body['id']}", headers=h).json()
    assert got["summary"]["scored"] == 250 and got["total_matching"] == 250
    a = got["accounts"][0]
    assert set(a) == {"row", "account_ref", "spam_score", "label", "top_feature", "review"}
    assert a["top_feature"] in [m["name"] for m in meta] and a["review"] is None


def test_get_scores_when_stream_never_opened(ctx):
    """GET scores any unscored rows itself."""
    c, h, _ = ctx
    bid = _batch(ctx, 8)
    got = c.get(f"/api/batches/{bid}", headers=h).json()
    assert got["summary"]["scored"] == 8 and all(a["spam_score"] is not None for a in got["accounts"])
    assert got["summary"]["model_version"] == "a2-final"


def test_excel_style_csv_is_read(ctx):
    """BOM, semicolon delimiter, decimal comma in quotes and trailing blank lines all work."""
    c, h, meta = ctx
    rows = _values(meta, 3)
    plain = _upload(c, h, _csv(meta, rows)).json()["id"]
    cells = [[f'"{str(v).replace(".", ",")}"' for v in r] for r in rows]
    raw = _csv(meta, cells, sep=";", bom=True, tail="\n;;;;\n\n")
    r = _upload(c, h, raw)
    assert r.status_code == 200 and r.json()["total"] == 3 and r.json()["rejected_rows"] == []
    a = c.get(f"/api/batches/{plain}", headers=h).json()["accounts"]
    b = c.get(f"/api/batches/{r.json()['id']}", headers=h).json()["accounts"]
    assert [x["spam_score"] for x in a] == pytest.approx([x["spam_score"] for x in b])


def test_bad_rows_listed_good_rows_scored(ctx):
    """Each bad cell is reported with row and field; the good rows are still scored."""
    c, h, meta = ctx
    names = [m["name"] for m in meta]
    frac = next(n for n in names if n.startswith("frac_"))
    rows = _values(meta, 7)
    rows[1][0] = -3
    rows[2][names.index(frac)] = 1.4
    rows[3][1] = "N/A"
    rows[4][2] = ""
    r = _upload(c, h, _csv(meta, rows))
    assert r.status_code == 200
    body = r.json()
    errs = {(e["row"], e["field"]) for e in body["rejected_rows"]}
    assert errs == {(2, names[0]), (3, frac), (4, names[1]), (5, names[2])}
    assert all(e["detail"] for e in body["rejected_rows"])
    assert body["total"] == 3
    got = c.get(f"/api/batches/{body['id']}", params={"sort": "row"}, headers=h).json()
    assert [a["row"] for a in got["accounts"]] == [1, 6, 7] and got["summary"]["scored"] == 3


def test_row_with_two_bad_cells_reported_twice(ctx):
    """A row with several bad cells appears once per cell."""
    c, h, meta = ctx
    rows = _values(meta, 2)
    rows[0][0], rows[0][1] = -1, "abc"
    r = _upload(c, h, _csv(meta, rows)).json()
    assert [e["row"] for e in r["rejected_rows"]] == [1, 1] and r["total"] == 1


def test_file_over_4mb_is_413(ctx):
    """A file over 4 MB is refused."""
    c, h, meta = ctx
    r = _upload(c, h, _csv(meta, _values(meta, 1)) + b"x" * (4 * 1024 * 1024))
    assert r.status_code == 413 and set(r.json()) == {"detail", "field", "rows"}


def test_missing_columns_is_422_naming_first_missing(ctx):
    """A file without some model columns is refused, naming the first missing one."""
    c, h, meta = ctx
    names = [m["name"] for m in meta]
    keep = [i for i, n in enumerate(names) if n not in (names[3], names[7])]
    raw = _csv([meta[i] for i in keep], [[r[i] for i in keep] for r in _values(meta, 2)])
    r = _upload(c, h, raw)
    assert r.status_code == 422 and r.json()["field"] == names[3]


def test_no_valid_rows_is_422_with_rows(ctx):
    """When every row is bad nothing is stored and the errors come back."""
    c, h, meta = ctx
    rows = _values(meta, 2)
    rows[0][0] = rows[1][0] = -9
    r = _upload(c, h, _csv(meta, rows))
    assert r.status_code == 422 and len(r.json()["rows"]) == 2
    assert [b for b in c.get("/api/batches", headers=h).json() if b["name"] is None] == []  # the demo batch is not an upload


def test_parse_csv_ignores_extra_columns():
    """Extra columns are ignored and account_ref is kept."""
    p = parse_csv(b"a,b,note,account_ref\n1,2,hi,@x\n3,4,yo,\n", ["a", "b"])
    assert list(p.rows.columns) == ["a", "b"] and p.account_refs == ["@x", None] and p.row_errors == []


def test_filters_sort_and_paging(ctx):
    """Label, score range, reviewed, sort and paging all apply."""
    c, h, _ = ctx
    bid = _batch(ctx, 25)
    url = f"/api/batches/{bid}"
    allr = c.get(url, params={"page_size": 100}, headers=h).json()
    scores = [a["spam_score"] for a in allr["accounts"]]
    assert scores == sorted(scores, reverse=True) and allr["total_matching"] == 25
    asc = c.get(url, params={"sort": "score_asc", "page_size": 100}, headers=h).json()["accounts"]
    assert [a["spam_score"] for a in asc] == sorted(scores)
    byrow = c.get(url, params={"sort": "row", "page_size": 100}, headers=h).json()["accounts"]
    assert [a["row"] for a in byrow] == list(range(1, 26))
    p3 = c.get(url, params={"sort": "row", "page": 3, "page_size": 10}, headers=h).json()
    assert [a["row"] for a in p3["accounts"]] == [21, 22, 23, 24, 25] and p3["total_matching"] == 25
    mid = sorted(scores)[12]
    hi = c.get(url, params={"min_score": mid, "page_size": 100}, headers=h).json()
    assert hi["total_matching"] == sum(s >= mid for s in scores)
    lo = c.get(url, params={"max_score": mid, "page_size": 100}, headers=h).json()
    assert lo["total_matching"] == sum(s <= mid for s in scores)
    label = allr["accounts"][0]["label"]
    lab = c.get(url, params={"label": label, "page_size": 100}, headers=h).json()
    assert lab["total_matching"] == allr["summary"]["counts"][label]
    assert all(a["label"] == label for a in lab["accounts"])
    c.put(f"{url}/accounts/4/review", json={"decision": "spam", "notes": ""}, headers=h)
    rev = c.get(url, params={"reviewed": "true"}, headers=h).json()
    assert [a["row"] for a in rev["accounts"]] == [4] and rev["summary"]["reviewed"] == 1
    assert c.get(url, params={"reviewed": "false", "page_size": 100}, headers=h).json()["total_matching"] == 24
    assert c.get(url, params={"sort": "sideways"}, headers=h).status_code == 422


def test_review_saved_and_changed(ctx):
    """A decision is saved with notes, shown on the list, and can be changed."""
    c, h, _ = ctx
    bid = _batch(ctx, 3)
    url = f"/api/batches/{bid}/accounts/2/review"
    assert c.put(url, json={"decision": "escalate", "notes": "odd bio"}, headers=h).status_code == 200
    assert c.put(url, json={"decision": "genuine", "notes": "checked, fine"}, headers=h).status_code == 200
    got = c.get(f"/api/batches/{bid}", params={"sort": "row"}, headers=h).json()
    assert got["accounts"][1]["review"] == {"decision": "genuine", "notes": "checked, fine"}
    assert got["summary"]["reviewed"] == 1
    assert c.put(f"/api/batches/{bid}/accounts/99/review", json={"decision": "spam"}, headers=h).status_code == 404


def test_summary_counts_decisions_and_filters_by_decision(ctx):
    """The summary counts each decision, and ?decision= lists only those accounts."""
    c, h, _ = ctx
    bid = _batch(ctx, 5)
    url = f"/api/batches/{bid}"
    for row, d in [(1, "spam"), (2, "spam"), (3, "genuine"), (4, "escalate")]:
        c.put(f"{url}/accounts/{row}/review", json={"decision": d, "notes": ""}, headers=h)
    got = c.get(url, params={"decision": "spam", "sort": "row"}, headers=h).json()
    assert got["summary"]["decisions"] == {"spam": 2, "genuine": 1, "escalate": 1}
    assert [a["row"] for a in got["accounts"]] == [1, 2] and got["total_matching"] == 2
    assert c.get(url, params={"decision": "maybe"}, headers=h).status_code == 422


def test_review_notes_over_500_is_422(ctx):
    """Notes longer than 500 characters are refused, naming the field."""
    c, h, _ = ctx
    bid = _batch(ctx, 2)
    r = c.put(f"/api/batches/{bid}/accounts/1/review", json={"decision": "spam", "notes": "x" * 501}, headers=h)
    assert r.status_code == 422 and r.json()["field"] == "notes"
    ok = c.put(f"/api/batches/{bid}/accounts/1/review", json={"decision": "spam", "notes": "x" * 500}, headers=h)
    assert ok.status_code == 200


def test_bad_decision_is_422(ctx):
    """Only spam, genuine and escalate are accepted."""
    c, h, _ = ctx
    bid = _batch(ctx, 2)
    r = c.put(f"/api/batches/{bid}/accounts/1/review", json={"decision": "maybe", "notes": ""}, headers=h)
    assert r.status_code == 422 and r.json()["field"] == "decision"


def _read(text: str) -> list[dict]:
    """Parse exported CSV text."""
    return list(csv.DictReader(io.StringIO(text)))


def test_retraining_export_excludes_escalate_unreviewed_and_refs(ctx):
    """Only spam and genuine rows, renumbered m000001.., no account_ref anywhere."""
    c, h, meta = ctx
    bid = _batch(ctx, 6, refs=[f"@handle{i}" for i in range(6)])
    for row, dec in ((1, "spam"), (2, "escalate"), (4, "genuine")):
        c.put(f"/api/batches/{bid}/accounts/{row}/review", json={"decision": dec, "notes": "n"}, headers=h)
    r = c.get(f"/api/batches/{bid}/export", params={"format": "retraining"}, headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = _read(r.text)
    assert [x["user_id"] for x in rows] == ["m000001", "m000002"]
    assert [x["label"] for x in rows] == ["1", "0"]
    assert {x["source"] for x in rows} == {"moderator"} and {x["group"] for x in rows} == {"moderator_review"}
    assert {x["split"] for x in rows} == {"train"}
    head = list(rows[0])
    assert head[:5] == ["user_id", "source", "group", "label", "split"] and head[5:] == [m["name"] for m in meta]
    assert "account_ref" not in r.text and "handle" not in r.text
    assert c.get(f"/api/batches/{bid}/export", params={"format": "nope"}, headers=h).status_code == 422


def test_review_export_keeps_refs(ctx):
    """The default export keeps account_ref, scores, decisions, notes, version and the features."""
    c, h, meta = ctx
    bid = _batch(ctx, 3, refs=["acct_a", "@b", "=HYP(1)"])
    c.put(f"/api/batches/{bid}/accounts/2/review", json={"decision": "spam", "notes": "-bot, said hi"}, headers=h)
    r = c.get(f"/api/batches/{bid}/export", params={"format": "review"}, headers=h)
    rows = _read(r.text)
    assert list(rows[0])[:7] == ["account_ref", "row", "spam_score", "label", "decision", "notes", "model_version"]
    assert list(rows[0])[7:] == [m["name"] for m in meta]
    assert [x["account_ref"] for x in rows] == ["acct_a", "'@b", "'=HYP(1)"]
    assert rows[1]["decision"] == "spam" and rows[1]["notes"] == "'-bot, said hi" and rows[0]["decision"] == ""
    assert rows[0]["model_version"] == "a2-final" and float(rows[0]["spam_score"]) >= 0
    assert r.text == c.get(f"/api/batches/{bid}/export", headers=h).text  # review is the default


def test_batch_expires_after_24_hours(ctx):
    """purge_expired deletes a batch with its accounts and reviews once 24 hours have passed."""
    c, h, _ = ctx
    bid = _batch(ctx, 3)
    c.put(f"/api/batches/{bid}/accounts/1/review", json={"decision": "spam", "notes": ""}, headers=h)
    with Session(c.app.state.engine) as db:
        b = db.get(Batch, bid)
        up = b.created.replace(tzinfo=timezone.utc)
        assert (b.expires_at - b.created) == timedelta(hours=24)
        purge_expired(db, up + timedelta(hours=24) - timedelta(seconds=5))
        assert db.get(Batch, bid) is not None
        purge_expired(db, up + timedelta(hours=24, seconds=1))
        assert db.get(Batch, bid) is None
        assert db.scalars(select(BatchAccount)).all() == [] and db.scalars(select(Review)).all() == []
    assert c.get(f"/api/batches/{bid}", headers=h).status_code == 404


def test_other_users_batch_is_404(ctx):
    """Someone else's batch looks like it does not exist on every route."""
    c, h, _ = ctx
    bid = _batch(ctx, 2)
    c.post("/api/register", json={"username": "alice", "password": "secret123"})
    h2 = _login(c, "alice", "secret123")
    url = f"/api/batches/{bid}"
    assert c.get(url, headers=h2).status_code == 404
    assert c.get(url + "/events", headers=h2).status_code == 404
    assert c.get(url + "/export", headers=h2).status_code == 404
    assert c.put(url + "/accounts/1/review", json={"decision": "spam"}, headers=h2).status_code == 404
    assert c.delete(url, headers=h2).status_code == 404
    assert c.get("/api/batches", headers=h2).json() == []
    assert c.get(url, headers=h).status_code == 200


def test_delete_batch_and_list(ctx):
    """DELETE answers 204 and removes the batch; the list is newest first."""
    c, h, _ = ctx
    first, second = _batch(ctx, 2), _batch(ctx, 3)
    listing = [b for b in c.get("/api/batches", headers=h).json() if b["name"] is None]  # skip the demo batch
    assert [b["id"] for b in listing] == [second, first] and listing[0]["total"] == 3
    assert c.delete(f"/api/batches/{first}", headers=h).status_code == 204
    assert [b["id"] for b in c.get("/api/batches", headers=h).json() if b["name"] is None] == [second]
    assert c.get(f"/api/batches/{first}", headers=h).status_code == 404


def test_switching_model_keeps_batch_scores(tmp_path):
    """A model switch never rescores a batch; new single checks report the new version."""
    real = Path(__file__).resolve().parents[2] / "models" / "spamsentinel_final.joblib"
    shutil.copy(real, tmp_path / "a.joblib")
    shutil.copy(real, tmp_path / "b.joblib")
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"versions": [_entry("a2-final", "a.joblib"), _entry("second", "b.joblib")]}))
    with _app_client(reg) as c:
        h = _login(c)
        meta = _meta(c, h)
        values = _values(meta, 6)
        bid = _upload(c, h, _csv(meta, values)).json()["id"]
        _events(c, h, bid)
        before = c.get(f"/api/batches/{bid}", params={"sort": "row"}, headers=h).json()
        assert c.put("/api/models/active", json={"version": "second"}, headers=h).status_code == 200
        after = c.get(f"/api/batches/{bid}", params={"sort": "row"}, headers=h).json()
        assert after["accounts"] == before["accounts"] and after["summary"]["model_version"] == "a2-final"
        with Session(c.app.state.engine) as db:
            assert {a.model_version for a in db.scalars(select(BatchAccount).where(BatchAccount.batch_id == bid)).all()} == {"a2-final"}
        feats = {m["name"]: v for m, v in zip(meta, values[0])}
        single = c.post("/api/predictions", json={"mode": "features", "features": feats}, headers=h).json()
        assert single["model_version"] == "second"
        assert c.get(f"/api/batches/{bid}/export", headers=h).text.count("a2-final") == 6


def test_1000_rows_scored_under_30_seconds(ctx):
    """A 1,000-row batch is uploaded and fully scored through the stream in under 30 seconds."""
    c, h, meta = ctx
    raw = _csv(meta, _values(meta, 1000, seed=7))
    start = time.perf_counter()
    bid = _upload(c, h, raw).json()["id"]
    ev = _events(c, h, bid)
    elapsed = time.perf_counter() - start
    assert ev[-1][0] == "done" and ev[-1][1]["scored"] == 1000
    assert elapsed < 30, f"took {elapsed:.1f}s"


INT_META = [{"name": "n", "integer": True, "binary": False, "valid_range": {"min": 0, "max": None}},
            {"name": "x", "integer": False, "binary": False, "valid_range": {"min": 0, "max": None}}]


def test_comma_is_thousands_in_comma_files_and_decimal_in_semicolon_files():
    """"1,234" in a comma file is 1234; "1,5" in a semicolon file is 1.5."""
    a = parse_csv(b'n,x\n"1,234","2.5"\n', ["n", "x"], INT_META)
    assert a.row_errors == [] and list(a.rows.iloc[0]) == [1234.0, 2.5]
    b = parse_csv(b'n;x\n3;"1,5"\n', ["n", "x"], INT_META)
    assert b.row_errors == [] and list(b.rows.iloc[0]) == [3.0, 1.5]


def test_non_whole_integer_feature_is_a_row_error():
    """12.5 for an integer feature is rejected with the column named."""
    p = parse_csv(b"n,x\n12.5,1\n7,1\n", ["n", "x"], INT_META)
    assert [(e["row"], e["field"]) for e in p.row_errors] == [(1, "n")] and list(p.rows.index) == [2]


def test_rejected_rows_capped_and_cells_truncated():
    """Only 100 row errors are returned with the true total, and echoed cell text stops at 50 characters."""
    raw = b"n,x\n" + b"".join(b"%d,%s\n" % (i, b"z" * 80) for i in range(150))
    p = parse_csv(raw, ["n", "x"], INT_META)
    assert len(p.row_errors) == 100 and p.rejected_total == 150
    assert "z" * 50 in p.row_errors[0]["detail"] and "z" * 51 not in p.row_errors[0]["detail"]


def test_two_scorers_score_each_row_once_with_one_version(ctx):
    """Only one caller wins the claim; the loser scores nothing, so rows get one score and one version."""
    from app.services.batches import claim, score_pending
    c, h, _ = ctx
    bid = _batch(ctx, 150)
    loaded = c.app.state.models.active(Session(c.app.state.engine))
    with Session(c.app.state.engine) as a, Session(c.app.state.engine) as b:
        assert claim(a, bid, loaded.version.id, (0.35, 0.65)) is True
        assert claim(b, bid, "other-version", (0.0, 0.2)) is False
        assert list(score_pending(a, a.get(Batch, bid), loaded)) == [100, 150]
        assert claim(b, bid, "other-version", (0.0, 0.2)) is False  # done batches are never claimed again
        rows = a.scalars(select(BatchAccount).where(BatchAccount.batch_id == bid)).all()
        assert {r.model_version for r in rows} == {"a2-final"} and all(r.spam_score is not None for r in rows)
        assert a.get(Batch, bid).model_version == "a2-final" and a.get(Batch, bid).status == "done"


def test_stream_ends_with_error_event_when_batch_purged_midway(ctx):
    """If the batch disappears while scoring, the stream ends with an error event instead of raising."""
    from app.services.batches import scoring_events
    c, h, _ = ctx
    bid = _batch(ctx, 250)
    loaded = c.app.state.models.active(Session(c.app.state.engine))
    gen = scoring_events(c.app.state.engine, bid, c.app.state.models, loaded)
    assert next(gen) == ("progress", {"scored": 100, "total": 250})
    with Session(c.app.state.engine) as db:
        purge_expired(db, datetime.now(timezone.utc) + timedelta(hours=25))
    rest = list(gen)
    assert rest[-1][0] == "error" and "detail" in rest[-1][1]


def test_review_export_prefixes_formula_cells(ctx):
    """Text cells starting with = + - @ get an apostrophe in the review export."""
    c, h, _ = ctx
    bid = _batch(ctx, 4, refs=["=SUM(A1)", "+1", "-2", "@x"])
    r = c.get(f"/api/batches/{bid}/export", headers=h)
    assert [x["account_ref"] for x in _read(r.text)] == ["'=SUM(A1)", "'+1", "'-2", "'@x"]


def test_upload_reports_rejected_total(ctx):
    """The upload response carries the full rejected count."""
    c, h, meta = ctx
    rows = _values(meta, 3)
    rows[0][0] = -5
    r = _upload(c, h, _csv(meta, rows)).json()
    assert r["rejected_total"] == 1 and len(r["rejected_rows"]) == 1


def test_ungrouped_comma_in_comma_file_is_a_row_error():
    """"0,5", "1,5" and "12,34" are not thousands groups, so they are rejected rather than read as 5, 15, 1234."""
    for cell in ("0,5", "1,5", "12,34"):
        p = parse_csv(f'n,x\n1,"{cell}"\n'.encode(), ["n", "x"], INT_META)
        assert [(e["row"], e["field"]) for e in p.row_errors] == [(1, "x")], cell
    ok = parse_csv(b'n,x\n"-1,234,567",1\n', ["n", "x"], [{**INT_META[0], "valid_range": {"min": None, "max": None}}, INT_META[1]])
    assert ok.row_errors == [] and ok.rows.iloc[0, 0] == -1234567


def _set_claim(c, bid, status="scoring", age=120, version=None):
    """Put a batch into a claimed state whose claim is `age` seconds old."""
    with Session(c.app.state.engine) as db:
        b = db.get(Batch, bid)
        b.status, b.claimed_at = status, datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=age)
        if version:
            b.model_version = version
        db.commit()


def test_stale_claim_is_taken_over_and_finished_by_get(ctx):
    """A batch stuck in scoring with an old claim is finished by a GET; a fresh claim is left alone."""
    c, h, _ = ctx
    bid = _batch(ctx, 5)
    _set_claim(c, bid, age=5)
    fresh = c.get(f"/api/batches/{bid}", headers=h).json()
    assert fresh["summary"]["scored"] == 0 and fresh["summary"]["status"] == "scoring"
    _set_claim(c, bid, age=120)
    got = c.get(f"/api/batches/{bid}", headers=h).json()
    assert got["summary"]["scored"] == 5 and got["summary"]["status"] == "done"


def test_takeover_scores_with_the_recorded_model_version(tmp_path):
    """After a takeover the remaining rows use the version already recorded on the batch, not the caller's model."""
    real = Path(__file__).resolve().parents[2] / "models" / "spamsentinel_final.joblib"
    shutil.copy(real, tmp_path / "a.joblib")
    shutil.copy(real, tmp_path / "b.joblib")
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"versions": [_entry("a2-final", "a.joblib"), _entry("second", "b.joblib")]}))
    with _app_client(reg) as c:
        h = _login(c)
        meta = _meta(c, h)
        bid = _upload(c, h, _csv(meta, _values(meta, 4))).json()["id"]
        _set_claim(c, bid, age=120, version="second")  # the first scorer used "second" then died
        got = c.get(f"/api/batches/{bid}", headers=h).json()
        assert got["summary"]["model_version"] == "second"
        with Session(c.app.state.engine) as db:
            assert {a.model_version for a in db.scalars(select(BatchAccount).where(BatchAccount.batch_id == bid)).all()} == {"second"}


def test_losing_stream_gives_up_with_an_error_event(ctx, monkeypatch):
    """A stream waiting on a live-looking claim stops with a clear error once the wait limit passes."""
    from app.services import batches as svc
    c, h, _ = ctx
    bid = _batch(ctx, 3)
    _set_claim(c, bid, age=0)
    monkeypatch.setattr(svc, "STREAM_WAIT_SECONDS", 0.3)
    monkeypatch.setattr(svc, "POLL_SECONDS", 0.05)
    store = c.app.state.models
    with Session(c.app.state.engine) as db:
        loaded = store.active(db)
    events = list(svc.scoring_events(c.app.state.engine, bid, store, loaded))
    assert events[-1][0] == "error" and "Reload the page" in events[-1][1]["detail"]


def test_losing_stream_takes_over_a_stale_claim(ctx):
    """A stream that loses to a dead scorer takes the batch over and finishes it."""
    from app.services import batches as svc
    c, h, _ = ctx
    bid = _batch(ctx, 3)
    _set_claim(c, bid, age=120)
    store = c.app.state.models
    with Session(c.app.state.engine) as db:
        loaded = store.active(db)
    events = list(svc.scoring_events(c.app.state.engine, bid, store, loaded))
    assert events[-1][0] == "done" and events[-1][1]["scored"] == 3


def test_search_by_account_ref(ctx):
    """q matches account_ref case-insensitively before paging, counts in total_matching, and treats % and _ literally."""
    c, h, meta = ctx
    refs = [f"Acct_{i:02d}" for i in range(1, 13)] + ["100%real", "other"]
    r = _upload(c, h, _csv(meta, _values(meta, 14), refs=refs))
    url = f"/api/batches/{r.json()['id']}"
    got = c.get(url, params={"q": "acct_1", "page_size": 2, "sort": "row"}, headers=h).json()
    assert got["total_matching"] == 3 and [a["account_ref"] for a in got["accounts"]] == ["Acct_10", "Acct_11"]
    page2 = c.get(url, params={"q": "ACCT_1", "page_size": 2, "page": 2, "sort": "row"}, headers=h).json()
    assert [a["account_ref"] for a in page2["accounts"]] == ["Acct_12"] and page2["total_matching"] == 3
    assert c.get(url, params={"q": "%"}, headers=h).json()["total_matching"] == 1
    assert c.get(url, params={"q": "_"}, headers=h).json()["total_matching"] == 12
    assert c.get(url, params={"q": "nomatch"}, headers=h).json()["total_matching"] == 0
    assert c.get(url, params={"q": "x" * 101}, headers=h).status_code == 422


def test_histogram_counts_all_rows_with_matching_filter_edges(ctx):
    """Histogram covers every scored row; each bar's count equals the filtered total using its edges (last bar includes 1.0)."""
    c, h, _ = ctx
    bid = _batch(ctx, 60)
    url = f"/api/batches/{bid}"
    summary = c.get(url, headers=h).json()["summary"]  # scores the batch
    hist = c.get(url + "/histogram", headers=h).json()
    assert len(hist["bins"]) == 20 and hist["total"] == 60
    assert hist["bins"][0]["low"] == 0 and hist["bins"][-1]["high"] == 1
    for label in ("likely_spam", "needs_review", "likely_genuine"):
        assert sum(b[label] for b in hist["bins"]) == summary["counts"][label]
    for i, b in enumerate(hist["bins"]):
        params = {"min_score": b["low"], "max_score": b["high"], "max_exclusive": i < 19, "page_size": 1}
        assert c.get(url, params=params, headers=h).json()["total_matching"] == b["likely_spam"] + b["needs_review"] + b["likely_genuine"]
    assert len(c.get(url + "/histogram", params={"bins": 5}, headers=h).json()["bins"]) == 5
    assert c.get(url + "/histogram", params={"bins": 4}, headers=h).status_code == 422
    assert c.get(url + "/histogram", params={"bins": 51}, headers=h).status_code == 422


def test_histogram_is_owner_scoped_and_skips_unscored(ctx):
    """Another user gets 404; a batch not yet scored reports total 0."""
    c, h, meta = ctx
    r = _upload(c, h, _csv(meta, _values(meta, 3)))
    url = f"/api/batches/{r.json()['id']}/histogram"
    assert c.get(url, headers=h).json()["total"] == 0
    c.post("/api/register", json={"username": "bob", "password": "secret123"})
    assert c.get(url, headers=_login(c, "bob", "secret123")).status_code == 404


def test_unscored_rows_are_left_out_of_the_queue(ctx):
    """While another request holds the claim, a half-scored batch lists only scored rows (no null score reaches the page)."""
    c, h, _ = ctx
    bid = _batch(ctx, 6)
    with Session(c.app.state.engine) as db:
        for a in db.get(Batch, bid).accounts[:2]:
            a.spam_score, a.label = 0.9, "likely_spam"
        db.commit()
    _set_claim(c, bid, age=5)  # a live claim: the GET must not score the rest
    got = c.get(f"/api/batches/{bid}", headers=h).json()
    assert got["summary"]["status"] == "scoring" and got["total_matching"] == 2
    assert [a["spam_score"] for a in got["accounts"]] == [0.9, 0.9]


def test_overlong_quoted_cell_is_a_422_not_a_500(ctx):
    """A quoted cell over the csv module's field limit answers 422 on the file field."""
    c, h, meta = ctx
    head = ",".join(m["name"] for m in meta)
    raw = (head + "\n" + '"' + "x" * 140_000 + '"' + ",1" * (len(meta) - 1) + "\n").encode()
    r = _upload(c, h, raw)
    assert r.status_code == 422 and r.json()["field"] == "file" and "CSV" in r.json()["detail"]


def test_upload_records_the_validating_model_version(tmp_path):
    """model_version is set at upload; a switch before scoring does not change which version scores the batch."""
    real = Path(__file__).resolve().parents[2] / "models" / "spamsentinel_final.joblib"
    shutil.copy(real, tmp_path / "a.joblib")
    shutil.copy(real, tmp_path / "b.joblib")
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps({"versions": [_entry("a2-final", "a.joblib"), _entry("second", "b.joblib")]}))
    with _app_client(reg) as c:
        h = _login(c)
        meta = _meta(c, h)
        bid = _upload(c, h, _csv(meta, _values(meta, 3))).json()["id"]
        with Session(c.app.state.engine) as db:
            assert db.get(Batch, bid).model_version == "a2-final"
        assert c.put("/api/models/active", json={"version": "second"}, headers=h).status_code == 200
        got = c.get(f"/api/batches/{bid}", headers=h).json()
        assert got["summary"]["model_version"] == "a2-final"
        with Session(c.app.state.engine) as db:
            assert {a.model_version for a in db.get(Batch, bid).accounts} == {"a2-final"}


def test_takeover_keeps_the_band_fixed_by_the_first_claim(ctx):
    """A stale claim taken over keeps the batch's recorded band, even after the owner saved a new cutoff."""
    c, h, _ = ctx
    bid = _batch(ctx, 4)
    with Session(c.app.state.engine) as db:
        b = db.get(Batch, bid)
        b.band_low, b.band_high = 0.35, 0.65
        db.commit()
    _set_claim(c, bid, age=120)
    c.put("/api/settings", json={"cutoff": 0.9}, headers=h)
    got = c.get(f"/api/batches/{bid}", headers=h).json()
    assert got["summary"]["review_band"] == {"low": 0.35, "high": 0.65}
    for a in got["accounts"]:
        s = a["spam_score"]
        assert a["label"] == ("likely_spam" if s > 0.65 else "likely_genuine" if s < 0.35 else "needs_review")


def test_stale_database_fails_fast(tmp_path):
    """An app.db whose batches table lacks a column this version needs stops start-up with a clear message."""
    import sqlite3
    from app.config import Settings
    from app.main import create_app
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE batches (id INTEGER PRIMARY KEY, user_id INTEGER, created DATETIME)")
    con.commit()
    con.close()
    with pytest.raises(RuntimeError, match="created by an older version; delete it and restart"):
        create_app(Settings(database_url=f"sqlite:///{path.as_posix()}"))


def test_expired_batches_are_purged_at_startup(tmp_path):
    """Starting the server deletes batches past their 24 hours, even when no model loads (so no demo batch work runs)."""
    from app.config import Settings
    from app.main import create_app
    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'app.db').as_posix()}", registry_path=tmp_path / "missing.json")
    first = create_app(settings)
    past = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=25)
    with Session(first.state.engine) as db:
        db.add(Batch(user_id=1, created=past, expires_at=past + timedelta(hours=24), total=0))
        db.commit()
        assert len(db.scalars(select(Batch)).all()) == 1
    first.state.engine.dispose()
    second = create_app(settings)
    with Session(second.state.engine) as db:
        assert db.scalars(select(Batch)).all() == []
    second.state.engine.dispose()
