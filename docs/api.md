# SpamSentinel API reference

The back end is a FastAPI app. Every route is under `/api` and speaks JSON, except the CSV uploads
(multipart), the CSV exports and the scoring event stream. While the server runs, FastAPI's own
interactive pages are at `/docs` (Swagger) and `/redoc`.

The examples below are real responses from the running server (demo database, model `a2-final`),
shortened where a list or the 38-feature object would fill the page; `...` marks a cut.

- [Conventions](#conventions)
- [Auth](#auth): `POST /register`, `POST /login`
- [Health](#health): `GET /health`
- [Model](#model): `GET /model`, `GET /models`, `PUT /models/active`, `GET /metrics`
- [Samples](#samples): `GET /samples`
- [Single checks](#single-checks): `POST /predictions`, `GET /predictions`, `DELETE /predictions/{id}`
- [Batches](#batches): upload, list, scoring events, read, histogram, review, export, delete
- [Calibration and settings](#calibration-and-settings): `POST /calibration`, `PUT /settings`
- [LLM second opinion](#llm-second-opinion): `GET /llm`, `POST /llm/score`
- [Error codes](#error-codes)

## Conventions

**Authentication.** Everything except `/health`, `/register` and `/login` needs the header
`Authorization: Bearer <token>`. A token comes from `/register` or `/login`, is signed with HS256 using
`JWT_SECRET` and lasts 12 hours. A missing, wrong or expired token is a 401. Each user only sees their own
checks and batches; asking for someone else's batch or check is a 404 (it looks like it does not exist).

**Error shape.** Every error, from any route, has the same body:

```json
{"detail": "The file has no 'label' column (0 = genuine, 1 = spam).", "field": "label", "rows": null}
```

`detail` is a message a person can read. `field` names the input at fault (a form field, a query parameter,
a CSV column) or is `null`. `rows` lists per-row problems for CSV input (`[{"row", "field", "detail"}]`) or is `null`.

**Scores and labels.** `spam_score` is a score from 0 to 1; higher means more spam-like (it is a ranking aid,
not a probability that the account is spam in your community). `label` is `likely_spam`,
`needs_review` or `likely_genuine`. A score inside the *review band* is `needs_review`, a score above it is
`likely_spam` and a score below it `likely_genuine`. The band is the model's own (`0.35` to `0.65` for
`a2-final`) unless the user saved a cutoff, when it becomes the cutoff plus or minus 0.15, clipped to 0..1.
A new cutoff applies to new checks and to batches scored after the change. A batch keeps the band it was scored
with: the band is fixed when scoring is claimed and returned as `summary.review_band`, so saving a cutoff never
relabels a scored batch.

**CSV files.** Uploads are at most 4 MB, UTF-8 (a byte-order mark is allowed), comma or semicolon delimited.
The file needs one column per model feature (the list is in `GET /model`); `account_ref` is optional, other
columns are ignored. In a comma file a comma inside a number is a thousands separator (`"1,234"` is 1234);
in a semicolon file it is the decimal point (`1,5` is 1.5). Integer features must be whole numbers.

**Retention.** Batches are deleted at the first request after they are 24 hours old, and at server start.
Every batch route removes expired batches first.

---

## Auth

### POST /api/register

Create a normal (non-admin) account and sign it in. Auth: none.

Body: `{"username": 3 to 40 characters, "password": 6 to 128 characters}`.

```json
{"username": "alice", "password": "secret1"}
```

Response 200:

```json
{"token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...", "username": "alice", "is_admin": false}
```

Errors: 409 `That username is taken.` (`field` = `username`); 422 for a too short or too long field.

### POST /api/login

Check a username and password. Auth: none. Same body and response as `/register`.

```json
{"username": "demo", "password": "spamsentinel-demo"}
```

```json
{"token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...", "username": "demo", "is_admin": true}
```

Errors: 401 `Wrong username or password.`; 422 for a malformed body.

The demo account is `demo` (an admin); its password is `DEMO_PASSWORD` (default `spamsentinel-demo`).

---

## Health

### GET /api/health

Auth: none. Reports that the server is up and whether the active model loads.

```json
{"status": "ok", "model_loaded": true}
```

---

## Model

### GET /api/model

Auth: any user. Describes the active model for the signed-in user.

```json
{
  "version": "a2-final",
  "model_name": "LogisticRegression",
  "features": [
    {"name": "hashtags_per_tweet_max", "category": "content", "unit": "per tweet",
     "description": "Max number of hashtags per tweet", "integer": false, "binary": false,
     "valid_range": {"min": 0.0, "max": null}, "typical_range": {"p01": 0.0, "p99": 11.0},
     "train_median": 2.0},
    "..."
  ],
  "reference": {
    "hashtags_per_tweet_max": {
      "genuine": {"p10": 0.0, "q1": 1.0, "median": 2.0, "q3": 4.0, "p90": 6.0, "mean": 2.54},
      "spam": {"p10": 0.0, "q1": 0.0, "median": 1.0, "q3": 3.0, "p90": 4.0, "mean": 1.76}
    },
    "..."
  },
  "review_band": {"low": 0.35, "high": 0.65},
  "threshold": 0.5,
  "user_cutoff": null
}
```

- `features`: the 38 inputs, in model order, each with its category, unit, description, whether it is an
  integer or binary, the valid range (`null` = no limit) and the 1st and 99th percentile of the training data.
- `reference`: per-class quartiles for every feature, used by the explanations and charts.
- `review_band`: the *effective* band for this user (the model's own, or the user's cutoff plus or minus 0.15).
- `user_cutoff`: the user's saved cutoff, or `null`.

Errors: 401; 503 when no model can be loaded.

### GET /api/models

Auth: any user. Every version in `models/registry.json`.

```json
[
  {
    "id": "a2-final", "file": "spamsentinel_final.joblib", "model_name": "LogisticRegression",
    "created": "2026-10-31", "n_features": 38, "status": "passed", "reasons": [],
    "scores": {"heldout": {"cresci": {"accuracy": 0.9457, "tpr": 0.9501, "tnr": 0.9372,
                                       "f1_macro": 0.9399, "roc_auc": 0.9812}, "...": {}},
               "lodo": {"...": {}}},
    "active": true
  },
  {"id": "a2-tuned", "status": "passed", "active": false, "...": "..."}
]
```

`status` is `passed` or `rejected`; `reasons` says why a version was rejected. `heldout` scores a known
source's test split, `lodo` a source left out of training.

### PUT /api/models/active

Auth: admin only. Make a version the active one for everybody.

```json
{"version": "a2-tuned"}
```

Response 200: `{"active": "a2-tuned"}`. Batches already scored keep the version they were scored with.

Errors: 403 `Admin access required.`; 404 `Unknown model version 'nope'.` (`field` = `version`);
409 `Only a version that passed the checks can be made active.` for a rejected version.

### GET /api/metrics

Auth: any user. The active version's recorded scores (what Insights draws).

```json
{"version": "a2-final", "scores": {"heldout": {"cresci": {"accuracy": 0.9457, "tpr": 0.9501, "tnr": 0.9372,
  "f1_macro": 0.9399, "roc_auc": 0.9812}, "...": {}}, "lodo": {"...": {}}}}
```

---

## Samples

### GET /api/samples

Auth: any user. Twelve example accounts from the A2 data package (no names, no IDs), with only the active
model's features. A feature the source could not provide is `null`.

```json
[
  {"sample_id": "S01", "kind": "confident_spam", "source": "cresci", "true_label": "spam",
   "features": {"hashtags_per_tweet_max": 1.0, "hashtags_per_tweet_min": 0.0, "...": 0.0}},
  "..."
]
```

Errors: 503 `The sample accounts are not available right now.` when `models/sample_accounts.json` is missing.

---

## Single checks

### POST /api/predictions

Auth: any user. Score one account, store the result (scores and reasons only, never tweet text) and explain it.

Body, profile mode (the server builds the features from the typed profile and pasted tweets):

```json
{
  "mode": "profile",
  "profile": {"screen_name": "example_user", "followers": 120, "following": 300, "posts": 50, "bio": "Coffee and code"},
  "tweets": [{"text": "Just shipped a new feature!", "repost": false},
             {"text": "Great read https://example.com", "repost": true}]
}
```

`screen_name` 1 to 50 characters; `followers`, `following`, `posts` whole numbers of 0 or more; `bio` up to 160
characters; 1 to 200 tweets of 1 to 1,000 characters each.

Body, features mode (one value per model feature, as in `GET /model`; this one uses a sample):

```json
{"mode": "features", "features": {"hashtags_per_tweet_max": 1.0, "...": 0.0}}
```

Response 200 (contributions are sorted by size and listed for every feature; shortened here):

```json
{
  "id": 1,
  "model_version": "a2-final",
  "spam_score": 0.8342972887227001,
  "label": "likely_spam",
  "needs_review": false,
  "review_band": {"low": 0.35, "high": 0.65},
  "intercept": 0.25689918305534293,
  "contributions": [
    {"feature": "digits_per_tweet_max", "value": 88.0, "contribution": 2.4248, "toward": "spam",
     "note": "Max number of numeric characters per tweet: 88 (typical genuine 9, typical spam 8)"},
    {"feature": "digits_per_tweet_mean", "value": 4.88, "contribution": -2.1913, "toward": "genuine",
     "note": "Mean number of numeric characters per tweet: 4.9 (typical genuine 0.93, typical spam 0.98)"},
    "..."
  ],
  "features": {"hashtags_per_tweet_max": 1.0, "...": 0.0},
  "warnings": []
}
```

`contribution` is the feature's share of the log-odds (the coefficient times the standardised value);
positive pushes toward spam. `features` echoes the 38 values the model scored (`null` where missing and
filled by the model's median). In profile mode, `warnings` lists things that make the result less reliable
(for example, very few tweets).

Errors: 401; 422 with `field` = `profile`, `tweets` or `features` for missing or out of range input
(`{"detail": "Paste between 1 and 200 tweets.", "field": "tweets", "rows": null}`); 503 when no model loads.

### GET /api/predictions

Auth: any user. The signed-in user's own checks, newest first. Query: `label` = `likely_spam`,
`needs_review` or `likely_genuine` to filter.

```json
[{"id": 1, "created": "2026-11-26T22:29:31.873509+00:00", "model_version": "a2-final",
  "input_mode": "features", "spam_score": 0.8342972887227001, "label": "likely_spam"}]
```

### DELETE /api/predictions/{id}

Auth: any user. Response 204 with no body. Errors: 404 `Check not found.` (also for someone else's check).

---

## Batches

A batch is a CSV of accounts. The flow is: upload (rows are validated and stored unscored), open the event
stream (rows are scored in chunks of 100 and progress is reported), read the scored accounts, save review
decisions, export. `GET /batches/{id}` and the export also score any unscored rows themselves, so a client
that never opens the stream still gets scores.

### POST /api/batches

Auth: any user. Multipart form with one field, `file` (CSV, at most 4 MB).

```
curl -H "Authorization: Bearer $TOKEN" -F "file=@accounts.csv" http://localhost:8000/api/batches
```

Response 200:

```json
{
  "id": 7,
  "status": "pending",
  "total": 98,
  "rejected_rows": [{"row": 4, "field": "frac_retweets", "detail": "Feature 'frac_retweets' must be at most 1.0."}],
  "rejected_total": 2,
  "expires_at": "2026-11-27T09:00:00+00:00"
}
```

`total` counts the valid rows kept. `rejected_rows` holds at most 100 entries (a cell is echoed up to 50
characters) and `rejected_total` is the full number of problems found: it counts bad cells, not rows, so a
row with two bad values counts twice. `row` is the data row number, counting
the first row after the header as 1. Account text is never stored.

Errors: 413 `The file is larger than 4 MB.` (`field` = `file`); 422 with `field` = the first missing
feature column (`{"detail": "The file has no 'hashtags_per_tweet_max' column.", "field": "hashtags_per_tweet_max", "rows": null}`);
422 `No valid rows were found in the file.` with `rows` listing the problems; 422 with `field` = `file` when the
file cannot be read as CSV (a quoted cell over 131,072 characters or an unclosed quote); 503 when no model loads.
The batch records the active model version at upload (the one whose features validated the file), and that version
scores it even if the active model changes before scoring.

### GET /api/batches

Auth: any user. The signed-in user's batches, newest first (the Dashboard list).

```json
[{
  "id": 1, "name": "Demo batch", "created": "2026-11-26T22:29:05.137029+00:00", "status": "done",
  "total": 40, "scored": 40,
  "counts": {"likely_spam": 20, "needs_review": 0, "likely_genuine": 20},
  "reviewed": 0, "decisions": {"spam": 0, "genuine": 0, "escalate": 0},
  "model_version": "a2-final", "review_band": {"low": 0.35, "high": 0.65},
  "expires_at": "2026-11-27T22:29:05.137029+00:00", "rejected_rows": [], "rejected_total": 0
}]
```

`name` is `"Demo batch"` for the demo user's example batch (40 made-up accounts, `demo-01` to `demo-40`) and
`null` for uploads. The demo batch is created at start-up and again here whenever the demo user has no
unexpired one. `status` is `pending`, `scoring` or `done`. `model_version` is set at upload. `review_band` is the
band the batch was labelled with, fixed when scoring was first claimed (a takeover keeps it), or `null` while the
batch is still `pending`; clients then draw the user's current band from `GET /model`.

### GET /api/batches/{id}/events

Auth: owner. Server-sent events (`text/event-stream`); scoring happens while this stream is open. An
`event: progress` is sent after every 100 rows and after the last partial chunk, then one `event: done`
with the batch summary. A failure is reported as `event: error` with `{"detail": "..."}`.

```
event: progress
data: {"scored": 100, "total": 250}

event: progress
data: {"scored": 250, "total": 250}

event: done
data: {"total": 250, "scored": 250, "counts": {"likely_spam": 96, "needs_review": 14, "likely_genuine": 140},
       "reviewed": 0, "decisions": {"spam": 0, "genuine": 0, "escalate": 0}, "model_version": "a2-final",
       "review_band": {"low": 0.35, "high": 0.65}, "expires_at": "2026-11-27T22:29:32+00:00", "status": "done",
       "rejected_rows": [], "rejected_total": 0}
```

(The `done` data is one line on the wire.) Because the request needs a header, a browser's `EventSource`
cannot be used; the front end reads the stream with `fetch`. Errors before streaming starts: 401, 404, 503.

### GET /api/batches/{id}

Auth: owner. The summary and one filtered, sorted page of accounts.

| Query | Meaning |
| --- | --- |
| `label` | `likely_spam`, `needs_review` or `likely_genuine` |
| `min_score`, `max_score` | score bounds (inclusive) |
| `max_exclusive` | `true` makes `max_score` a strict bound (used by histogram bars); default `false` |
| `reviewed` | `true` or `false` |
| `decision` | `spam`, `genuine` or `escalate` |
| `q` | case-insensitive substring of `account_ref`, up to 100 characters; applied before paging |
| `sort` | `score_desc` (default), `score_asc` or `row` |
| `page` | from 1 (default 1) |
| `page_size` | 1 to 200 (default 50) |

`GET /api/batches/1?label=likely_spam&page_size=2&sort=score_desc`:

```json
{
  "summary": {
    "total": 40, "scored": 40,
    "counts": {"likely_spam": 20, "needs_review": 0, "likely_genuine": 20},
    "reviewed": 1, "decisions": {"spam": 1, "genuine": 0, "escalate": 0},
    "model_version": "a2-final", "review_band": {"low": 0.35, "high": 0.65},
    "expires_at": "2026-11-27T22:29:05.137029+00:00", "status": "done", "rejected_rows": [], "rejected_total": 0
  },
  "accounts": [
    {"row": 23, "account_ref": "demo-23", "spam_score": 0.9993349294861907, "label": "likely_spam",
     "top_feature": "mentions_per_tweet_max", "review": null},
    {"row": 11, "account_ref": "demo-11", "spam_score": 0.999118141709143, "label": "likely_spam",
     "top_feature": "mentions_per_tweet_max", "review": {"decision": "spam", "notes": "Repeated promo links"}}
  ],
  "total_matching": 20
}
```

`total_matching` counts every scored account that passes the filters, across pages. While another request is
still scoring the batch, rows without a score yet are left out of `accounts` and `total_matching`. `top_feature` is the feature
that pushed the score the most. Scores keep the model version they were made with; switching the active model
never rescores a batch. Errors: 401; 404 `Batch not found.`; 422 for a bad query value; 503.

### GET /api/batches/{id}/histogram

Auth: owner. Score counts per bin and label over every scored row (no paging). Query: `bins`, 5 to 50
(default 20).

`GET /api/batches/1/histogram?bins=5`:

```json
{
  "bins": [
    {"low": 0.0, "high": 0.2, "likely_spam": 0, "needs_review": 0, "likely_genuine": 17},
    {"low": 0.2, "high": 0.4, "likely_spam": 0, "needs_review": 0, "likely_genuine": 3},
    {"low": 0.4, "high": 0.6, "likely_spam": 0, "needs_review": 0, "likely_genuine": 0},
    {"low": 0.6, "high": 0.8, "likely_spam": 1, "needs_review": 0, "likely_genuine": 0},
    {"low": 0.8, "high": 1.0, "likely_spam": 19, "needs_review": 0, "likely_genuine": 0}
  ],
  "total": 40
}
```

A bin holds `low <= score < high`; the last bin also holds 1.0. To list the accounts behind a bar, call
`GET /api/batches/{id}` with `min_score=low`, `max_score=high` and `max_exclusive=true` (leave
`max_exclusive` out for the last bin); `total_matching` then equals the bar's count. Rows not scored yet are not
counted. Errors: 401; 404; 422 for `bins` out of range.

### PUT /api/batches/{id}/accounts/{row}/review

Auth: owner. Save or change a moderator's decision on one account.

```json
{"decision": "spam", "notes": "Repeated promo links"}
```

`decision` is `spam`, `genuine` or `escalate`; `notes` is optional, 500 characters at most. Response 200:

```json
{"row": 1, "decision": "spam", "notes": "Repeated promo links"}
```

Errors: 404 `Account not found in this batch.` (or the batch is not yours); 422 for a bad decision
(`{"detail": "Input should be 'spam', 'genuine' or 'escalate'", "field": "decision", "rows": null}`) or notes over
500 characters.

### GET /api/batches/{id}/export

Auth: owner. A CSV download (`Content-Disposition: attachment; filename="batch-1-review.csv"`). Unscored rows
are scored first. Query: `format` = `review` (default) or `retraining`.

- `review`: every account. Columns `account_ref, row, spam_score, label, decision, notes, model_version`, then
  the 38 features.
- `retraining`: only accounts decided `spam` or `genuine`. Columns `user_id` (`m000001`...), `source` =
  `moderator`, `group` = `moderator_review`, `label` (1 spam, 0 genuine), `split` = `train`, then the features.
  `account_ref` is never written. This is the input to retraining, see [MODEL.md](MODEL.md).

```
account_ref,row,spam_score,label,decision,notes,model_version,hashtags_per_tweet_max,...
demo-11,11,0.9991...,likely_spam,spam,Repeated promo links,a2-final,0.0,...
```

Errors: 401; 404; 422 for an unknown `format`.

### DELETE /api/batches/{id}

Auth: owner. Removes the batch, its accounts and its reviews. Response 204 with no body. Errors: 404.

---

## Calibration and settings

### POST /api/calibration

Auth: any user. Multipart `file`: a CSV with every model feature column plus `label` (0 genuine, 1 spam),
read like a batch upload. Rows with a bad value or label are skipped. Nothing is saved.

Response 200 (the curve has one point per cutoff, 0.05 to 0.95 in steps of 0.01; shortened here):

```json
{
  "suggested_cutoff": 0.6,
  "false_alarm_rate": 0.1,
  "tpr": 0.88,
  "n": 200,
  "meets_target": true,
  "review_band": {"low": 0.45, "high": 0.75},
  "labelled_spam": {"threshold": 0.75, "false_alarm_rate": 0.03, "tpr": 0.71},
  "flagged_or_review": {"threshold": 0.45, "false_alarm_rate": 0.19, "tpr": 0.94},
  "warnings": [],
  "curve": [{"cutoff": 0.05, "false_alarm_rate": 0.51, "tpr": 0.99},
            {"cutoff": 0.06, "false_alarm_rate": 0.47, "tpr": 0.98}, "..."],
  "rejected_rows": [],
  "rejected_total": 0
}
```

The suggestion is the lowest cutoff whose false-alarm rate (genuine accounts scored at or above it) is at most
10%. The top-level `false_alarm_rate` and `tpr` (share of spam accounts at or above it) are for the cutoff itself,
and `meets_target` is about the cutoff itself: it is `false` when even the highest cutoff (0.95) leaves the
false-alarm rate above 10%; the suggestion is then 0.95 and should not be trusted.

Once saved, a cutoff labels by the band cutoff plus or minus 0.15 (`review_band`, clipped to 0..1), so the same
curve rule is also measured at both band edges. `labelled_spam` is for accounts labelled Likely spam (score above
`threshold` = cutoff + 0.15); `flagged_or_review` is for accounts labelled Likely spam or Needs review, that is sent
to a person (score at or above `threshold` = cutoff − 0.15). Each gives the share of genuine accounts
(`false_alarm_rate`) and of spam accounts (`tpr`). `warnings` names a label the band makes unreachable:
`"No account can be labelled likely spam at this cutoff."` when cutoff + 0.15 reaches 1, and the same for likely
genuine when cutoff − 0.15 reaches 0.

Errors: 413 over 4 MB; 422 with `field` = `label` when the column is missing or only one label is present
(`{"detail": "Calibration needs both genuine (0) and spam (1) rows.", "field": "label", "rows": null}`);
422 below 50 valid rows (`"Calibration needs at least 50 valid rows (found 10)."`); 422 for a missing feature column.

### PUT /api/settings

Auth: any user. Save the signed-in user's cutoff, 0.05 to 0.95, or `null` to go back to the model's own band.
It applies to new checks and to batches scored after the change; batches already scored keep their band and labels.

```json
{"cutoff": 0.6}
```

Response 200:

```json
{"cutoff": 0.6, "review_band": {"low": 0.45, "high": 0.75}}
```

(The server returns floating-point values such as `0.44999999999999996`; clients round for display.)
Errors: 401; 422 outside the range (`{"detail": "Input should be less than or equal to 0.95", "field": "cutoff", "rows": null}`).

---

## LLM second opinion

Optional. A fine-tuned large language model (Qwen2.5-3B-Instruct with A2's QLoRA adapter, text only) reads the
bio and tweets of one account and gives its own score. It needs a CUDA GPU, the LLM packages and the adapter
weights (README, "Optional: the LLM second opinion"); without them both routes still answer, saying why.

### GET /llm

Auth: any user. Whether the LLM can run on this server.

```json
{"state": "ready", "available": true, "reason": null,
 "model": "Qwen2.5-3B-Instruct, fine-tuned with QLoRA on all three datasets"}
```

`state` is one of `disabled` (switched off with `LLM=off`), `unavailable` (packages or adapter missing),
`not_loaded`, `loading` (about 30 seconds after start-up), `ready` or `failed` (for example no CUDA GPU).
`available` is true for `not_loaded`, `loading` and `ready`; otherwise `reason` says what is missing:

```json
{"state": "unavailable", "available": false,
 "reason": "The fine-tuned adapter is missing: llm_lora_pooled_text/adapter_model.safetensors. See the README, Optional: the LLM second opinion.",
 "model": "Qwen2.5-3B-Instruct, fine-tuned with QLoRA on all three datasets"}
```

### POST /llm/score

Auth: any user. The same body as a profile-mode `POST /predictions`; nothing is stored. The first request
after start-up waits while the model finishes loading.

```json
{"mode": "profile",
 "profile": {"screen_name": "cityrunner_amy", "followers": 412, "following": 380, "posts": 2150,
             "bio": "Runner, tea drinker, part-time baker."},
 "tweets": [{"text": "Long run done before breakfast.", "repost": false}, "..."]}
```

Response 200:

```json
{"spam_score": 0.033, "label": "likely_genuine", "review_band": {"low": 0.35, "high": 0.65},
 "tweets_read": 10, "ms": 381, "model": "Qwen2.5-3B-Instruct, fine-tuned with QLoRA on all three datasets"}
```

`spam_score` is the LLM's probability of `spam` over `genuine`. `label` uses the same band as a check by the
same user, so it can be compared with the main model's label directly. The LLM reads the bio and the first
10 tweets (up to 200 characters each), as in training; `tweets_read` says how many it read.

Errors: 401; 422 with `field` = `mode` for features mode (the LLM needs text), `profile` or `tweets` for the
same input problems as `POST /predictions`; 503 with the reason when the LLM is unavailable or failed to load.

---

## Error codes

Bad input of any kind (body, query, file contents) answers 422, never 400.

| Code | Meaning | Examples |
| --- | --- | --- |
| 401 | Signed out, token missing, wrong or expired; wrong username or password | `Session expired. Please sign in again.` |
| 403 | Signed in but not an admin | `PUT /models/active` as a normal user |
| 404 | Not found, or not yours | unknown batch, check, account row or model version |
| 409 | Conflict | username taken; switching to a version that did not pass its checks |
| 413 | Upload over 4 MB | `The file is larger than 4 MB.` |
| 422 | Validation: `field` names the input, `rows` lists per-row CSV problems | bad body, query value, missing CSV column, no valid rows, too few calibration rows |
| 503 | The model or its files are unavailable | registry unreadable, model fails the contract, sample file missing, the LLM cannot run |
