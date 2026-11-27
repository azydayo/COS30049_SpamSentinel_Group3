"""Do the models lean on features that describe how a dataset was collected?

`n_tweets_collected` depends on how many tweets each study gathered per account, so it may say more
about the study than the account, yet PRISMO keeps it in every seed. `statuses_count` is the top SHAP
feature and a large gap in fox8 may partly reflect how its humans were sampled. Each is removed from
the no-time features, separately and together, and the models are retested on left-out sources.

Usage:  python ml/scripts/run_collection_check.py
Output: results/eval_collection_check.csv
"""

from __future__ import annotations

import warnings

import _common  # noqa: F401
import pandas as pd

from _common import log
from run_evaluation import MODELS, SOURCES, fit_prob, metrics
from run_lodo import TIME_PREFIXES, cap, usable
from spamsentinel_ml.config import PROCESSED_DIR, RESULTS_DIR
from spamsentinel_ml.features import FEATURE_NAMES

DROPS = {"none": [], "no_n_tweets": ["n_tweets_collected"], "no_statuses": ["statuses_count"],
         "no_both": ["n_tweets_collected", "statuses_count"]}


def main() -> None:
    # Many fits run here, and repeated library warnings would bury the tables printed at the end.
    warnings.filterwarnings("ignore")
    df = pd.read_csv(PROCESSED_DIR / "pooled_content.csv", dtype={"user_id": str}, index_col="user_id")
    base = [f for f in FEATURE_NAMES if not f.startswith(TIME_PREFIXES)]
    rows = []
    for s in SOURCES:
        # The left-out source is tested in full, because none of it was used in training.
        train, test = cap(df[(df["source"] != s) & (df["split"] == "train")]), df[df["source"] == s]
        y = test["label"].to_numpy(dtype=int)
        for drop, names in DROPS.items():
            feats = [f for f in usable(train, base) if f not in names]
            for model in MODELS:
                rows.append({"tested_on": s, "dropped": drop, "model": model, **metrics(y, fit_prob(model, train, test, feats))})
        log(f"{s} done")
    table = pd.DataFrame(rows)
    table.to_csv(RESULTS_DIR / "eval_collection_check.csv", index=False)
    print(table.pivot_table(index=["tested_on", "model"], columns="dropped", values="f1_macro")[list(DROPS)].round(3).to_string())
    print(table.pivot_table(index=["tested_on", "model"], columns="dropped", values="roc_auc")[list(DROPS)].round(3).to_string())


if __name__ == "__main__":
    main()
