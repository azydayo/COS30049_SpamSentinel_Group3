# SpamSentinel final model data

`spamsentinel_final_data.csv` holds 51,122 accounts, one per row. `data_dictionary.csv` explains each feature.

## Columns

- `user_id`: a row number. The real account IDs were removed.
- `source`: the dataset the account came from (`cresci`, `honeypot` or `fox8`).
- `group`: the account group within that source, such as a spam family.
- `label`: 1 for spam or bot, 0 for genuine.
- `split`: `train` or `test`. The final model trains only on `train`.
- 38 features used by the final model.
- 12 further features, used only in the unseen-Honeypot test: `frac_replies`, `frac_third_party_client`, `n_distinct_sources`, `favourites_count`, `listed_count`, `default_profile`, `default_profile_image`, `name_length`, `screen_name_digits`, `has_url`, `geo_enabled`, `verified`. Honeypot accounts have
  no values for them. They are absent from the final model, because a feature must exist in every source.

## Accounts

```
label           genuine   spam
source   split                
cresci   test       605   1183
         train     2423   4728
fox8     test       228    228
         train      911    912
honeypot test      3846   4135
         train    15377  16546
```

The final model trains on 18,974 of the training accounts, at most 5,000 per class in each source, so
that Honeypot cannot outweigh the others. All accounts are used to compare candidate models.

## How it was processed

1. Tweets and profiles were turned into numeric features for each account (`ml/scripts/build_features.py`, `ml/scripts/build_pooled.py`).
2. Accounts appearing in more than one source were kept once.
3. fox8 tweets that reveal the bot, such as "as an AI language model", were removed before computing features.
4. A feature a source cannot provide stays empty. It is filled with the training median when a model is fitted.
5. Features tied to when data was collected were excluded, including `n_tweets_collected`.

## Reproducing the final model

```bash
python ml/scripts/run_final_model.py --data dataset/spamsentinel_final_data.csv
```
