"""The tougher tests behind the report's claims, all on the classical models at default settings.

  families     leave one spam family out within Cresci: does a model catch a campaign it never saw?
  fs4_transfer FS4 chosen on one source and tested on the others, for each of the five stress-test
               seeds. Training and selection use one source, so the other two remain truly unseen.
  uncertainty  bootstrap 95% intervals and exact McNemar tests between models on the same accounts.
  calibration  isotonic calibration fitted inside the training data: are the probabilities better,
               and does the review band catch more of the errors, on seen and unseen data?
  shap         which features drive the pooled models' decisions.

Usage:  python ml/scripts/run_evaluation.py
Outputs: results/eval_families.csv, eval_fs4_transfer.csv, eval_uncertainty.csv, eval_mcnemar.csv,
         eval_calibration.csv, eval_shap.csv
"""

from __future__ import annotations

import itertools
import warnings

import _common  # noqa: F401
import numpy as np
import pandas as pd
from scipy.stats import binomtest
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, f1_score
from sklearn.pipeline import Pipeline

from _common import log, read_json
from run_clustering import preprocessor
from run_lodo import TIME_PREFIXES, cap, usable
from spamsentinel_ml.config import PROCESSED_DIR, RESULTS_DIR, REVIEW_BAND, SEED
from spamsentinel_ml.evaluate import classification_metrics, review_band_stats
from spamsentinel_ml.features import FEATURE_NAMES
from spamsentinel_ml.models import make_model

SOURCES = ["cresci", "fox8", "honeypot"]
STRESS_SEEDS = [42, 101, 202, 303, 404]
N_BOOT = 2000


def make(name: str):
    if name == "LogisticRegression":
        return Pipeline([("pre", preprocessor()), ("model", LogisticRegression(max_iter=2000))])
    return make_model(name)


MODELS = ["RandomForest", "HistGradientBoosting", "LogisticRegression"]


def fit_prob(name: str, train: pd.DataFrame, test: pd.DataFrame, features: list[str]) -> np.ndarray:
    est = make(name).fit(train[features], train["label"].to_numpy(dtype=int))
    return est.predict_proba(test[features])[:, 1]


def metrics(y: np.ndarray, prob: np.ndarray) -> dict:
    return classification_metrics(y, (prob >= 0.5).astype(int), prob)


def families(df: pd.DataFrame, sets: dict[str, list[str]]) -> pd.DataFrame:
    cresci = df[df["source"] == "cresci"]
    rows = []
    for family in sorted(cresci.loc[cresci["label"] == 1, "group"].unique()):
        train = cresci[(cresci["split"] == "train") & (cresci["group"] != family)]
        # Every account of the family is unseen, so all of it counts; genuine accounts come from the test split.
        test = pd.concat([cresci[cresci["group"] == family], cresci[(cresci["split"] == "test") & (cresci["label"] == 0)]])
        y = test["label"].to_numpy(dtype=int)
        for set_name, feats in sets.items():
            for model in MODELS:
                rows.append({"family": family, "feature_set": set_name, "model": model, "n_spam": int(y.sum()),
                             **metrics(y, fit_prob(model, train, test, feats))})
        log(f"left out {family}: RF all TPR={rows[-len(MODELS) * len(sets)]['tpr']:.3f}")
    return pd.DataFrame(rows)


def fs4_transfer(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for chosen_on in ("cresci", "honeypot"):
        train = cap(df[(df["source"] == chosen_on) & (df["split"] == "train")])
        all_feats = usable(train, FEATURE_NAMES)
        for seed in STRESS_SEEDS:
            fs4 = read_json(RESULTS_DIR / "prismo_stress" / f"{chosen_on}_seed{seed}.json")["fs4"]
            for tested_on in (s for s in SOURCES if s != chosen_on):
                test = df[df["source"] == tested_on]
                y = test["label"].to_numpy(dtype=int)
                for model in MODELS:
                    for set_name, feats in (("all", all_feats), ("fs4", fs4)):
                        if set_name == "all" and seed != STRESS_SEEDS[0]:
                            continue  # does not depend on the selection seed
                        rows.append({"chosen_on": chosen_on, "seed": seed, "tested_on": tested_on, "model": model,
                                     "feature_set": set_name, "n_features": len(feats), **metrics(y, fit_prob(model, train, test, feats))})
        log(f"FS4 chosen on {chosen_on} done")
    return pd.DataFrame(rows)


def bootstrap(y: np.ndarray, pred: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    scores = [f1_score(y[i], pred[i], average="macro", zero_division=0)
              for i in (rng.integers(0, len(y), len(y)) for _ in range(N_BOOT))]
    return tuple(float(v) for v in np.percentile(scores, [2.5, 97.5]))


def uncertainty(df: pd.DataFrame, features: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(SEED)
    ci, tests = [], []
    for experiment in ("heldout", "lodo"):
        for s in SOURCES:
            if experiment == "heldout":
                train, test = cap(df[df["split"] == "train"]), df[(df["source"] == s) & (df["split"] == "test")]
            else:
                train, test = cap(df[(df["source"] != s) & (df["split"] == "train")]), df[df["source"] == s]
            y = test["label"].to_numpy(dtype=int)
            feats = usable(train, features)
            preds = {m: (fit_prob(m, train, test, feats) >= 0.5).astype(int) for m in MODELS}
            for m, p in preds.items():
                low, high = bootstrap(y, p, rng)
                ci.append({"experiment": experiment, "tested_on": s, "model": m, "n_test": len(y),
                           "f1_macro": f1_score(y, p, average="macro"), "ci_low": low, "ci_high": high})
            for a, b in itertools.combinations(MODELS, 2):
                only_a = int(((preds[a] == y) & (preds[b] != y)).sum())
                only_b = int(((preds[b] == y) & (preds[a] != y)).sum())
                # Exact McNemar: among accounts the two disagree on, is either right more than half the time?
                tests.append({"experiment": experiment, "tested_on": s, "model_a": a, "model_b": b, "only_a_right": only_a,
                              "only_b_right": only_b, "p_value": binomtest(only_a, only_a + only_b, 0.5).pvalue if only_a + only_b else 1.0})
            log(f"uncertainty {experiment} {s} done")
    return pd.DataFrame(ci), pd.DataFrame(tests)


def calibration(df: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    rows = []
    for experiment, s in [("heldout", s) for s in SOURCES] + [("lodo", s) for s in SOURCES]:
        if experiment == "heldout":
            train, test = cap(df[df["split"] == "train"]), df[(df["source"] == s) & (df["split"] == "test")]
        else:
            train, test = cap(df[(df["source"] != s) & (df["split"] == "train")]), df[df["source"] == s]
        y_tr, y = train["label"].to_numpy(dtype=int), test["label"].to_numpy(dtype=int)
        feats = usable(train, features)
        for model in MODELS:
            plain = make(model).fit(train[feats], y_tr)
            calibrated = CalibratedClassifierCV(make(model), method="isotonic", cv=5).fit(train[feats], y_tr)
            for variant, est in (("plain", plain), ("isotonic", calibrated)):
                prob = est.predict_proba(test[feats])[:, 1]
                rows.append({"experiment": experiment, "tested_on": s, "model": model, "variant": variant,
                             "brier": brier_score_loss(y, prob), **metrics(y, prob), **review_band_stats(y, prob, REVIEW_BAND)})
        log(f"calibration {experiment} {s} done")
    return pd.DataFrame(rows)


def shap_importance(df: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    import shap

    train = cap(df[df["split"] == "train"])
    feats = usable(train, features)
    sample = df[df["split"] == "test"].groupby("source", group_keys=False).sample(n=300, random_state=SEED)
    rows = []
    for model in ("RandomForest", "HistGradientBoosting", "LogisticRegression"):
        est = make(model).fit(train[feats], train["label"].to_numpy(dtype=int))
        pre = est[:-1]
        X = pd.DataFrame(pre.transform(sample[feats]), columns=feats, index=sample.index)
        if model == "LogisticRegression":
            values = shap.LinearExplainer(est[-1], pd.DataFrame(pre.transform(train[feats]), columns=feats)).shap_values(X)
        else:
            values = shap.TreeExplainer(est[-1]).shap_values(X)
        values = np.asarray(values)
        if values.ndim == 3:  # some forests return one array per class
            values = values[:, :, 1]
        for f, v in zip(feats, np.abs(values).mean(axis=0)):
            rows.append({"model": model, "feature": f, "mean_abs_shap": float(v)})
        log(f"SHAP {model} done")
    return pd.DataFrame(rows)


def main() -> None:
    warnings.filterwarnings("ignore")
    df = pd.read_csv(PROCESSED_DIR / "pooled_content.csv", dtype={"user_id": str}, index_col="user_id")
    no_time = [f for f in FEATURE_NAMES if not f.startswith(TIME_PREFIXES)]
    fs4 = read_json(RESULTS_DIR / "selection.json")["FS4"]["features"]

    families(df, {"all": FEATURE_NAMES, "fs4": fs4, "no_time": no_time}).to_csv(RESULTS_DIR / "eval_families.csv", index=False)
    fs4_transfer(df).to_csv(RESULTS_DIR / "eval_fs4_transfer.csv", index=False)
    ci, tests = uncertainty(df, no_time)
    ci.to_csv(RESULTS_DIR / "eval_uncertainty.csv", index=False)
    tests.to_csv(RESULTS_DIR / "eval_mcnemar.csv", index=False)
    calibration(df, no_time).to_csv(RESULTS_DIR / "eval_calibration.csv", index=False)
    shap_importance(df, no_time).to_csv(RESULTS_DIR / "eval_shap.csv", index=False)
    log("done")


if __name__ == "__main__":
    main()
