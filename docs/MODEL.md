# SpamSentinel model guide

For whoever improves the model next. Everything the web app shows about the model (form fields, ranges,
explanations, Insights) is read from the active model file, so a better model needs no app changes as long
as it passes the promotion check.

## How the current model was built

The model is `a2-final`, chosen in assignment A2 by `ml/scripts/run_final_model.py` using a rule fixed in advance:

1. Macro-F1 of at least 0.85 on held-out accounts from every known source.
2. Among those, the highest mean macro-F1 on a left-out source.
3. Candidates within 0.01 of the best are tied: the higher worst-source score wins, then the simpler model.

Five candidates competed; plain logistic regression won. It is a scikit-learn pipeline (median imputation,
log1p, standardisation, logistic regression) on 38 features, none of which need timestamps. Training uses
the `train` split of `dataset/spamsentinel_final_data.csv` (Cresci-2017, Social Honeypot and fox8-23), at most
5,000 accounts per class per source. Features come from `ml/spamsentinel_ml/features.py`. The web app
builds the same features from pasted tweets in `backend/app/services/features.py`.

## Scores to beat

Macro-F1 from the promotion check (the registry holds the full set: accuracy, TPR, TNR, AUC), fitted with
the bundle's own 38 features:

| Model | Held-out Cresci | Held-out fox8 | Held-out Honeypot | Unseen Cresci | Unseen fox8 | Unseen Honeypot | Unseen mean |
|---|---|---|---|---|---|---|---|
| `a2-final` | 0.940 | 0.932 | 0.882 | 0.775 | 0.645 | 0.787 | 0.736 |
| `a2-tuned` | 0.939 | 0.932 | 0.883 | 0.776 | 0.646 | 0.786 | 0.736 |

"Held-out" means a known source's test split. "Unseen" means the source was left out of training entirely.

These unseen-source numbers differ from the A2 report (0.671 mean, Honeypot 0.593). A2's leave-one-out runs picked
usable features again inside each fold, so the Honeypot fold trained on 50 features, 12 more than the final
model has. The promotion check instead uses the bundle's own feature list for every fold, which is the only way
to compare two models with different feature lists. Compare new models against the table above, not the report.

## What A2 ranked as the next improvements

1. Per-community calibration: the score threshold moves between communities (a model can rank accounts well and
   still put its cutoff in the wrong place). The app's calibration page is a first step.
2. Scaling features within each community, so a feature's value is read against that community's norm.
3. More LLM-era data: the sources are older than the current generation of AI-written spam.
4. Training on LLM-rewritten spam, which A2's rewrite test showed is the weakest spot.

## Retrain, check and switch

Run everything from the repository root with the project's Python environment.

**1. Get new data.** A moderator exports reviewed accounts from a batch with
`GET /api/batches/{id}/export?format=retraining`. The file has `user_id` (`m000001`...), `source` = `moderator`,
`group` = `moderator_review`, `label`, `split` = `train` and the features. Only rows decided Spam or Genuine are
included, and no account handles.

**2. Merge into the data package.** Make a copy of `dataset/spamsentinel_final_data.csv` and append the export's
rows. Columns must match the package (the export holds the model's features; fill any other package column
with empty values). Keep `user_id` unique: if you merge more than one export, renumber the `m` ids. Give some
moderator rows `split` = `test` (about 20%), or the held-out check has nothing to score for that source.

**3. Add the source.** Add `"moderator"` to `SOURCES` in `ml/scripts/run_evaluation.py`. The check, the model
selection and the exports all read that list, and the scores the check writes will then include `moderator`.

**4. Train a candidate.**

```
python ml/scripts/export_candidate.py --candidate LogisticRegressionTuned --id my-model --data dataset/merged.csv
```

This writes `models/my-model.joblib` (`--candidate` is any name in `CANDIDATES` in `run_final_model.py`). To
rerun A2's whole selection on the merged data instead, use `python ml/scripts/run_final_model.py --data dataset/merged.csv`;
note it overwrites `models/spamsentinel_final.joblib` and `models/sample_accounts.json`, so work on a copy
of the repository or restore them afterwards.

**5. Run the promotion check.**

```
python ml/scripts/check_model.py models/my-model.joblib --id my-model --data dataset/merged.csv
```

It checks the contract, then scores the candidate and the active model the same way (a clone of each model's pipeline,
its own feature list, 5,000-per-class cap), then runs the app smoke test
(`backend/tests/test_smoke_model.py`) with the candidate active. It passes only if:

- held-out macro-F1 is at least 0.85 on every source, and
- the unseen-source mean is no lower than the active model's mean minus 0.01.

The result, with reasons and scores, is written to `models/registry.json` as `passed` or `rejected`. The active model
is `ACTIVE_MODEL`, else the first passed version in the registry; use `--active <id>` to name another. Use
`--skip-app-tests` only when the back end cannot run on your machine; the skip is recorded in the reasons.

The check re-fits each model's already-chosen settings. A tuned model's settings were picked using all three sources,
so its unseen-source scores are a little optimistic compared with tuning inside each fold, as A2 did. Treat a narrow
pass as a reason to look closer.

**6. Switch.** Commit the new `.joblib` and `registry.json`. Candidate files must sit in `models/` next to
`registry.json`, since the registry names each file relative to that folder. Only a `passed` version can be made
active: an admin uses the switch on the Insights page (`PUT /api/models/active`), or set `ACTIVE_MODEL=<id>` for a
deployment. A version switched by an admin is saved in the database and takes precedence over `ACTIVE_MODEL`
(order: database switch, then `ACTIVE_MODEL`, then the first passed version). Note that `check_model.py` compares the
candidate against `ACTIVE_MODEL` or the first passed version (or `--active <id>`), not against a switch saved in the
database; pass `--active <id>` when an admin has switched. After editing `registry.json` by hand, restart the server
so it reloads cleanly. To roll back, switch to the previous passed version. Batches already scored keep the model
version (and review band) they were scored with.

## Limits

- The check covers candidates built on the data package's features and sources. A model with new features needs the
  feature builder and package extended first.
- The explanation code reads a logistic regression's coefficients. A non-linear model needs SHAP behind the same
  interface before it can be served with reasons.
- Data from a new source must be added to the package before a model trained on it can be compared fairly.
