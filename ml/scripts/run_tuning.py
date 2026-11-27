"""Hyper-parameter tuning, judged by how well settings carry over to a source not seen.

Ordinary cross-validation mixes every source into every fold, so it would reward settings that
memorise the sources. Here each validation fold is a whole source, and the score is macro-F1, which
needs the 0.5 cut-off to carry over too. Two experiments:
  nested lodo   leave a source out, tune on the other two, test once on the one left out.
                The left-out source plays no part in tuning, so these scores are fair.
  final         tune on the training splits of all three sources, test on their test splits.

Logistic regression is the simple baseline; it needs log-scaling and standardisation, the trees do not.
The stability check repeats default Decision Tree and Random Forest fits on 80% samples of the training
data, to see whether the Decision Tree's unusually high leave-one-out scores are real or one lucky split.

Usage:  python ml/scripts/run_tuning.py [--quick]
Outputs: results/tuning.csv, results/tuning.json, results/tuning_stability.csv, results/tuning.md
"""

from __future__ import annotations

import argparse
import warnings

import _common  # noqa: F401
import numpy as np
import pandas as pd
from scipy.stats import loguniform, randint, uniform
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import LeaveOneGroupOut, RandomizedSearchCV
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

from _common import log, write_json
from run_clustering import preprocessor
from run_lodo import TIME_PREFIXES, cap, usable
from spamsentinel_ml.config import PROCESSED_DIR, RESULTS_DIR, SEED
from spamsentinel_ml.evaluate import classification_metrics
from spamsentinel_ml.features import FEATURE_NAMES
from spamsentinel_ml.models import _pipe, make_model

N_DRAWS = 25
N_JOBS = 6  # the GPU job and any other CPU work need the remaining threads
STABILITY_SEEDS = [42, 101, 202, 303, 404]
COLS = ["accuracy", "tpr", "tnr", "f1_macro", "roc_auc"]


def searches() -> dict[str, tuple]:
    """Each model's untuned form and the ranges to draw settings from."""
    return {
        "RandomForest": (lambda: make_model("RandomForest"), {
            "model__n_estimators": randint(100, 500), "model__max_depth": [None, 5, 10, 20],
            "model__min_samples_leaf": randint(1, 50), "model__max_features": ["sqrt", "log2", 0.3],
            "model__class_weight": [None, "balanced"]}),
        "HistGradientBoosting": (lambda: make_model("HistGradientBoosting"), {
            "model__learning_rate": loguniform(0.01, 0.3), "model__max_iter": randint(50, 500),
            "model__max_leaf_nodes": randint(4, 64), "model__min_samples_leaf": randint(5, 200),
            "model__l2_regularization": loguniform(1e-3, 10), "model__max_features": uniform(0.2, 0.8)}),
        "LogisticRegression": (lambda: Pipeline([("pre", preprocessor()), ("model", LogisticRegression(max_iter=2000))]), {
            "model__C": loguniform(1e-3, 100), "model__class_weight": [None, "balanced"]}),
    }


def tune(make, space: dict, train: pd.DataFrame, features: list[str], draws: int) -> RandomizedSearchCV:
    folds = list(LeaveOneGroupOut().split(train, groups=train["source"]))
    search = RandomizedSearchCV(make(), space, n_iter=draws, scoring="f1_macro", cv=folds, n_jobs=N_JOBS,
                                random_state=SEED, error_score="raise")
    return search.fit(train[features], train["label"].to_numpy(dtype=int))


def score(est, test: pd.DataFrame, features: list[str]) -> dict:
    prob = est.predict_proba(test[features])[:, 1]
    return {"n_test": len(test), **classification_metrics(test["label"].to_numpy(dtype=int), (prob >= 0.5).astype(int), prob)}


def stability(df: pd.DataFrame, sets: dict[str, list[str]]) -> pd.DataFrame:
    rows = []
    for s in sorted(df["source"].unique()):
        rest = cap(df[(df["source"] != s) & (df["split"] == "train")])
        test = df[df["source"] == s]
        for set_name, wanted in sets.items():
            features = usable(rest, wanted)
            for model, make in (("DecisionTree", lambda r: _pipe(DecisionTreeClassifier(
                                    criterion="entropy", min_samples_leaf=2, ccp_alpha=0.0005, random_state=r))),
                                ("RandomForest", lambda r: _pipe(RandomForestClassifier(
                                    n_estimators=100, random_state=r, n_jobs=N_JOBS)))):
                for seed in STABILITY_SEEDS:
                    sample = rest.sample(frac=0.8, random_state=seed)
                    est = make(seed).fit(sample[features], sample["label"].to_numpy(dtype=int))
                    rows.append({"tested_on": s, "feature_set": set_name, "model": model, "seed": seed, **score(est, test, features)})
        log(f"stability -> {s} done")
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="three draws on a small sample")
    args = ap.parse_args()
    warnings.filterwarnings("ignore", category=UserWarning)
    draws = 3 if args.quick else N_DRAWS
    per_class = 300 if args.quick else 5000
    tag = "_quick" if args.quick else ""

    df = pd.read_csv(PROCESSED_DIR / "pooled_content.csv", dtype={"user_id": str}, index_col="user_id")
    sets = {"all": FEATURE_NAMES, "no_time": [f for f in FEATURE_NAMES if not f.startswith(TIME_PREFIXES)]}
    sources = sorted(df["source"].unique())
    rows, chosen = [], {}

    def record(experiment, left_out, set_name, model, variant, est, tests, features, cv=None):
        for tested_on, test in tests.items():
            rows.append({"experiment": experiment, "left_out": left_out, "feature_set": set_name, "model": model,
                         "variant": variant, "tested_on": tested_on, "inner_cv_f1": cv, **score(est, test, features)})

    for set_name, wanted in sets.items():
        for name, (make, space) in searches().items():
            # Nested leave-one-dataset-out: with two sources left, the inner folds are one source each.
            for s in sources:
                train = cap(df[(df["source"] != s) & (df["split"] == "train")], per_class=per_class)
                features = usable(train, wanted)
                search = tune(make, space, train, features, draws)
                tests = {s: df[df["source"] == s]}
                record("lodo", s, set_name, name, "tuned", search.best_estimator_, tests, features, float(search.best_score_))
                record("lodo", s, set_name, name, "default", make().fit(train[features], train["label"].to_numpy(dtype=int)), tests, features)
                chosen[f"lodo|{s}|{set_name}|{name}"] = {k: (v.item() if hasattr(v, "item") else v) for k, v in search.best_params_.items()}
                log(f"{set_name} {name} -> {s}: inner F1m={search.best_score_:.3f} test F1m={rows[-2]['f1_macro']:.3f} (default {rows[-1]['f1_macro']:.3f})")
            # Final settings: all three sources, tested on the held-out test splits only.
            train = cap(df[df["split"] == "train"], per_class=per_class)
            features = usable(train, wanted)
            search = tune(make, space, train, features, draws)
            tests = {s: df[(df["source"] == s) & (df["split"] == "test")] for s in sources}
            record("final", "", set_name, name, "tuned", search.best_estimator_, tests, features, float(search.best_score_))
            record("final", "", set_name, name, "default", make().fit(train[features], train["label"].to_numpy(dtype=int)), tests, features)
            chosen[f"final|{set_name}|{name}"] = {k: (v.item() if hasattr(v, "item") else v) for k, v in search.best_params_.items()}
            log(f"{set_name} {name} final: inner F1m={search.best_score_:.3f}")

    table = pd.DataFrame(rows)
    table.to_csv(RESULTS_DIR / f"tuning{tag}.csv", index=False)
    write_json(RESULTS_DIR / f"tuning{tag}.json", chosen)

    stab = stability(df if not args.quick else df.groupby(["source", "label", "split"], group_keys=False).sample(frac=0.05, random_state=SEED), sets)
    stab.to_csv(RESULTS_DIR / f"tuning_stability{tag}.csv", index=False)
    summary = stab.groupby(["tested_on", "feature_set", "model"])["f1_macro"].agg(["mean", "std", "min", "max"]).round(3)

    pivot = table.pivot_table(index=["experiment", "tested_on", "feature_set", "model"], columns="variant", values="f1_macro").round(3)
    md = ["# Tuning\n", "Macro-F1, tuned against default.\n", "```", pivot.to_string(), "```",
          "\n## Stability over 80% training samples (macro-F1)\n", "```", summary.to_string(), "```", ""]
    (RESULTS_DIR / f"tuning{tag}.md").write_text("\n".join(md), encoding="utf-8")
    log("done")


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
