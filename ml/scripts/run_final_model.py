"""Choose the final model by a rule fixed in advance, then export it.

All candidates use the no-time features minus `n_tweets_collected`, which run_collection_check.py
found to partly describe how a dataset was gathered. Five candidates are compared: logistic
regression at default and tuned settings, Random Forest, gradient boosting, and an average of
logistic regression and gradient boosting.

The rule:
  1. Macro-F1 of at least 0.85 on held-out accounts from every known source (the NFR1 target).
  2. Of those, the highest mean macro-F1 across the three left-out sources.
  3. Candidates within 0.01 of the best count as tied: the higher worst-source score wins, and
     an exact tie goes to the simpler model.

Unseen-source scores pick the winner, so its own unseen-source score is slightly optimistic. The
exported model is fitted on training splits only, which keeps its held-out scores fair.

Usage:  python ml/scripts/run_final_model.py
Outputs: results/final_model.csv, results/final_model.json, results/final_model.md,
         models/spamsentinel_final.joblib, models/sample_accounts.json
"""

from __future__ import annotations

import argparse
import time
import warnings
from pathlib import Path

import _common  # noqa: F401
import numpy as np
import pandas as pd
from sklearn.ensemble import VotingClassifier

from _common import log, write_json
from export_model import pick_samples
from run_evaluation import SOURCES, bootstrap, make, metrics
from run_lodo import TIME_PREFIXES, cap, usable
from run_tuning import N_DRAWS, searches, tune
from spamsentinel_ml.config import MODELS_DIR, PROCESSED_DIR, RESULTS_DIR, REVIEW_BAND, SEED
from spamsentinel_ml.evaluate import review_band_stats
from spamsentinel_ml.export import build_bundle, load_bundle, predict, save_bundle
from spamsentinel_ml.features import FEATURE_NAMES

TARGET = 0.85
TIE_MARGIN = 0.01
DROPPED = ["n_tweets_collected"]
DATASET = "pooled cresci-2017, social honeypot and fox8-23 (training splits, capped per class per source)"
# Listed from simplest to most complex, which settles an exact tie.
CANDIDATES = ["LogisticRegression", "LogisticRegressionTuned", "RandomForest", "HistGradientBoosting", "LogisticPlusBoosting"]


def final_features(train: pd.DataFrame) -> list[str]:
    """Usable no-time features, without the ones found to describe the collection."""
    # The submitted data file holds only some columns, so features absent from it are skipped.
    wanted = [f for f in FEATURE_NAMES if not f.startswith(TIME_PREFIXES) and f not in DROPPED and f in train.columns]
    return usable(train, wanted)


def final_training_set(df: pd.DataFrame) -> pd.DataFrame:
    return cap(df[df["split"] == "train"])


def fit(name: str, train: pd.DataFrame, features: list[str]):
    y = train["label"].to_numpy(dtype=int)
    if name == "LogisticRegressionTuned":
        # Tuning sees only `train`, so a left-out source plays no part in choosing the settings.
        untuned, space = searches()["LogisticRegression"]
        return tune(untuned, space, train, features, N_DRAWS).best_estimator_
    if name == "LogisticPlusBoosting":
        members = [("logistic", make("LogisticRegression")), ("boosting", make("HistGradientBoosting"))]
        return VotingClassifier(members, voting="soft").fit(train[features], y)
    return make(name).fit(train[features], y)


def evaluate(df: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    rows = []
    trained = {"heldout": final_training_set(df), **{s: cap(df[(df["source"] != s) & (df["split"] == "train")]) for s in SOURCES}}
    for name in CANDIDATES:
        fitted = {key: (fit(name, train, final_features(train)), final_features(train)) for key, train in trained.items()}
        for experiment in ("heldout", "lodo"):
            for s in SOURCES:
                est, feats = fitted["heldout" if experiment == "heldout" else s]
                # A left-out source was never seen, so all of it is tested; a known source only has its test split.
                test = df[(df["source"] == s) & (df["split"] == "test")] if experiment == "heldout" else df[df["source"] == s]
                y = test["label"].to_numpy(dtype=int)
                prob = est.predict_proba(test[feats])[:, 1]
                low, high = bootstrap(y, (prob >= 0.5).astype(int), rng)
                rows.append({"candidate": name, "experiment": experiment, "tested_on": s, "n_test": len(y),
                             "n_features": len(feats), **metrics(y, prob), "ci_low": low, "ci_high": high})
        log(f"{name} done")
    return pd.DataFrame(rows)


def apply_rule(table: pd.DataFrame) -> tuple[str, pd.DataFrame]:
    """Returns the winner and each candidate's standing under the rule."""
    f1 = table.pivot_table(index="candidate", columns="experiment", values="f1_macro", aggfunc=["min", "mean"])
    summary = pd.DataFrame({"heldout_worst": f1[("min", "heldout")], "lodo_mean": f1[("mean", "lodo")],
                            "lodo_worst": f1[("min", "lodo")]}).reindex(CANDIDATES)
    summary["meets_target"] = summary["heldout_worst"] >= TARGET
    eligible = summary[summary["meets_target"]]
    if eligible.empty:
        raise RuntimeError("no candidate reaches the held-out target, so the rule cannot pick a model")
    tied = eligible[eligible["lodo_mean"] >= eligible["lodo_mean"].max() - TIE_MARGIN]
    # idxmax returns the first maximum, and the candidates run from simplest to most complex.
    return str(tied["lodo_worst"].idxmax()), summary


def shap_top(est, train: pd.DataFrame, sample: pd.DataFrame, features: list[str]) -> list[dict]:
    """Mean absolute SHAP per feature; an averaged model is explained through its two members."""
    import shap

    members = est.estimators_ if isinstance(est, VotingClassifier) else [est]
    total = np.zeros(len(features))
    for member in members:
        pre = member[:-1]
        X = pd.DataFrame(pre.transform(sample[features]), columns=features, index=sample.index)
        if hasattr(member[-1], "coef_"):
            background = pd.DataFrame(pre.transform(train[features]), columns=features)
            values = shap.LinearExplainer(member[-1], background).shap_values(X)
        else:
            values = shap.TreeExplainer(member[-1]).shap_values(X)
        values = np.asarray(values)
        if values.ndim == 3:  # some forests return one array per class
            values = values[:, :, 1]
        total += np.abs(values).mean(axis=0) / len(members)
    order = np.argsort(-total)[:10]
    return [{"feature": features[i], "mean_abs_shap": float(total[i])} for i in order]


def samples(df: pd.DataFrame, est, features: list[str]) -> list[dict]:
    """A few accounts of each kind from every source, so the sample run covers all three."""
    chosen = []
    for s in SOURCES:
        test = df[(df["source"] == s) & (df["split"] == "test")]
        for sample in pick_samples(test, est.predict_proba(test[features])[:, 1], n_each=1):
            chosen.append({**sample, "source": s})
    for i, sample in enumerate(chosen, 1):
        sample["sample_id"] = f"S{i:02d}"
    return chosen


def markdown(table: pd.DataFrame, summary: pd.DataFrame, winner: str, report: dict) -> str:
    cols = ["experiment", "tested_on", "accuracy", "tpr", "tnr", "f1_macro", "ci_low", "ci_high", "roc_auc"]
    chosen = table[table["candidate"] == winner][cols].round(3)
    return "\n".join([
        f"# Final model: {winner}\n", f"{report['n_features']} features, {report['train_accounts']} training accounts.\n",
        "## The rule applied\n", "```", summary.round(3).to_string(), "```\n",
        "## Winner's scores\n", "```", chosen.to_string(index=False), "```\n",
        "## Review band on held-out accounts\n", "```", pd.DataFrame(report["review_band"]).T.round(3).to_string(), "```\n",
    ])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=PROCESSED_DIR / "pooled_content.csv", help="accounts CSV, such as the one in dataset/")
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    df = pd.read_csv(args.data, dtype={"user_id": str}, index_col="user_id")
    table = evaluate(df)
    table.to_csv(RESULTS_DIR / "final_model.csv", index=False)
    winner, summary = apply_rule(table)
    log(f"rule picked {winner}\n{summary.round(3).to_string()}")

    train = final_training_set(df)
    features = final_features(train)
    t0 = time.perf_counter()
    est = fit(winner, train, features)
    fit_ms = (time.perf_counter() - t0) * 1000

    heldout = df[df["split"] == "test"]
    bands = {s: review_band_stats(heldout.loc[heldout["source"] == s, "label"].to_numpy(dtype=int),
                                  est.predict_proba(heldout.loc[heldout["source"] == s, features])[:, 1], REVIEW_BAND)
             for s in SOURCES}
    scores = table[(table["candidate"] == winner) & (table["experiment"] == "heldout")].set_index("tested_on")
    bundle_metrics = {"fit_ms": fit_ms, "heldout": scores[["accuracy", "tpr", "tnr", "f1_macro", "roc_auc"]].to_dict("index")}
    path = MODELS_DIR / "spamsentinel_final.joblib"
    save_bundle(build_bundle(est, winner, "no_time_minus_n_tweets", features, train, bundle_metrics, dataset=DATASET), path)
    write_json(MODELS_DIR / "sample_accounts.json", samples(df, est, features))

    # Reload what was written, so the timing and the check describe the file people will use.
    bundle = load_bundle(path)
    batch = heldout.sample(1000, random_state=SEED)
    t0 = time.perf_counter()
    res = predict(bundle, batch)
    seconds = time.perf_counter() - t0
    assert np.allclose(res["spam_score"].to_numpy(), est.predict_proba(batch[features])[:, 1])

    sample = heldout.groupby("source", group_keys=False).sample(n=300, random_state=SEED)
    report = {
        "winner": winner, "rule": {"target": TARGET, "tie_margin": TIE_MARGIN},
        "summary": summary.reset_index().to_dict("records"), "n_features": len(features), "features": features,
        "train_accounts": len(train), "fit_ms": fit_ms, "seconds_per_1000_accounts": seconds, "review_band": bands,
        "shap_top": shap_top(est, train, sample, features),
    }
    write_json(RESULTS_DIR / "final_model.json", report)
    (RESULTS_DIR / "final_model.md").write_text(markdown(table, summary, winner, report), encoding="utf-8")
    log(f"exported {path.name}; scored 1,000 accounts in {seconds:.3f}s")


if __name__ == "__main__":
    main()
