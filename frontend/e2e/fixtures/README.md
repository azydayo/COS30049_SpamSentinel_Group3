# Browser test fixtures

CSV files the batch tests upload. They hold no names, IDs or text: only the 38 features of the active model
(`a2-final`) and a made-up `account_ref`.

- `batch-small.csv`: the 12 sample accounts in `models/sample_accounts.json`, one row each
  (`account_ref` = `sample-S01` ... `sample-S12`). A feature a sample's source could not provide is filled
  with the model's training median, as the API does for a missing value.
- `batch-bad.csv`: three rows. Row 1 has a negative `hashtags_per_tweet_max`, row 2 has text in
  `hashtags_per_tweet_min`, row 3 is valid. The upload keeps only row 3.
- `batch-all-bad.csv`: rows 1 and 2 of `batch-bad.csv` only, so nothing can be uploaded.

If the active model's features change, rebuild them from the repo root: read the bundle's `features` and
`feature_meta` with `spamsentinel_ml.export.load_bundle("models/spamsentinel_final.joblib")`, then write one
row per sample in that column order, after an `account_ref` column.
