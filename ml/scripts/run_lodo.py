"""Cross-dataset tests: how does a model do on a source it never saw?

Three experiments, all with fixed model settings:
  within    train and test on one source (the usual, flattering number)
  transfer  train on source A, test on source B (content tier only)
  lodo      leave one dataset out: train on all other sources, test on the one left out

Training uses only the train split, capped per class per source, so that a large source
(Honeypot, midterm-2018) cannot swamp the rest. A left-out source is tested in full, since
none of it was seen. Sets holding one class only (pronbots) have no AUC or macro-F1 worth
quoting, so the share of accounts labelled correctly is what to read for them.

Feature sets compared in the content tier:
  all         every feature the training sources all provide
  fs4         the 9 PRISMO features chosen on Cresci alone (missing ones are imputed)
  no_time     `all` minus anything tied to when an account or its tweets were collected

Usage:  python ml/scripts/run_lodo.py [--quick]
Outputs: results/lodo_content.csv, results/lodo_profile.csv, results/lodo.md
"""

from __future__ import annotations

import argparse

import _common  # noqa: F401
import pandas as pd

from _common import log, read_json
from build_pooled import PROFILE_FEATURES
from spamsentinel_ml.config import PROCESSED_DIR, RESULTS_DIR, SEED
from spamsentinel_ml.evaluate import classification_metrics
from spamsentinel_ml.features import FEATURE_NAMES
from spamsentinel_ml.models import make_model

TRAIN_CAP_PER_CLASS = 5000  # keeps Honeypot (about 20,000 per class) from outweighing the smaller sources
# These features partly record when a dataset was collected, not how the account behaves.
TIME_PREFIXES = ("account_age", "tweets_per_day", "inter_tweet", "max_tweets_in", "retweets_received")
MODELS = ["RandomForest", "HistGradientBoosting", "DecisionTree", "NaiveBayes"]
COLS = ["accuracy", "tpr", "tnr", "f1_macro", "roc_auc"]


def cap(df: pd.DataFrame, per_class: int = TRAIN_CAP_PER_CLASS) -> pd.DataFrame:
    """At most `per_class` accounts per class within each source."""
    parts = []
    for _, g in df.groupby(["source", "label"]):
        parts.append(g.sample(n=min(per_class, len(g)), random_state=SEED))
    return pd.concat(parts)


def usable(train: pd.DataFrame, features: list[str]) -> list[str]:
    """Features with some data in every training source; an all-missing one tells a model nothing."""
    have = train.groupby("source")[features].apply(lambda g: g.notna().any())
    return [f for f in features if have[f].all()]


def run(model: str, train: pd.DataFrame, test: pd.DataFrame, features: list[str]) -> dict:
    """Fit on `train`, then return the metrics on `test` at the default 0.5 threshold."""
    est = make_model(model)
    est.fit(train[features], train["label"].to_numpy(dtype=int))
    prob = est.predict_proba(test[features])[:, 1]
    return {"n_test": len(test), "n_features": len(features),
            **classification_metrics(test["label"].to_numpy(dtype=int), (prob >= 0.5).astype(int), prob)}


def content_tier(df: pd.DataFrame, models: list[str], fs4: list[str]) -> pd.DataFrame:
    """Within, transfer and LODO results for the sources that have tweets."""
    no_time = [f for f in FEATURE_NAMES if not f.startswith(TIME_PREFIXES)]
    sources = sorted(df["source"].unique())
    rows = []

    def add(kind, trained_on, tested_on, train, test):
        sets = {"all": usable(train, FEATURE_NAMES), "fs4": fs4, "no_time": usable(train, no_time)}
        for set_name, feats in sets.items():
            for model in models:
                rows.append({"experiment": kind, "trained_on": trained_on, "tested_on": tested_on,
                             "feature_set": set_name, "model": model, **run(model, train, test, feats)})
        best = rows[-len(models) * len(sets)]
        log(f"{kind} {trained_on} -> {tested_on}: RF all F1m={best['f1_macro']:.3f} AUC={best['roc_auc']:.3f}")

    for s in sources:
        src = df[df["source"] == s]
        tr, te = src[src["split"] == "train"], src[src["split"] == "test"]
        # Within a source the test split is needed, because the model saw the rest of that source.
        add("within", s, s, cap(tr), te)
        for other in sources:
            if other != s:
                add("transfer", s, other, cap(tr), df[df["source"] == other])
        rest = df[(df["source"] != s) & (df["split"] == "train")]
        add("lodo", "+".join(x for x in sources if x != s), s, cap(rest), src)
    return pd.DataFrame(rows)


def profile_tier(df: pd.DataFrame, models: list[str]) -> pd.DataFrame:
    """LODO across every source, using only the profile features they all share."""
    rows = []
    for s in sorted(df["source"].unique()):
        src = df[df["source"] == s]
        train = cap(df[(df["source"] != s) & (df["split"] == "train")])
        feats = usable(train, PROFILE_FEATURES)
        for model in models:
            rows.append({"tested_on": s, "spam_relevant": bool(src["spam_relevant"].mean() > 0.5),
                         "bots": int(src["label"].sum()), "humans": int((src["label"] == 0).sum()),
                         "model": model, **run(model, train, src, feats)})
        r = rows[-len(models)]
        log(f"profile lodo -> {s}: RF acc={r['accuracy']:.3f} TPR={r['tpr']:.3f} TNR={r['tnr']:.3f} AUC={r['roc_auc']:.3f}")
    return pd.DataFrame(rows)


def table(df: pd.DataFrame, index: list[str]) -> str:
    head = "| " + " | ".join([*index, *COLS]) + " |"
    lines = [head, "|" + "---|" * (len(index) + len(COLS))]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join([str(r[c]) for c in index] + [f"{r[c]:.3f}" for c in COLS]) + " |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="Random Forest only")
    args = ap.parse_args()
    models = MODELS[:1] if args.quick else MODELS
    fs4 = read_json(RESULTS_DIR / "selection.json")["FS4"]["features"]

    content = pd.read_csv(PROCESSED_DIR / "pooled_content.csv", dtype={"user_id": str}, index_col="user_id")
    c = content_tier(content, models, fs4)
    # A quick run only checks the code, so it must not overwrite the full results.
    suffix = "_quick" if args.quick else ""
    c.to_csv(RESULTS_DIR / f"lodo_content{suffix}.csv", index=False)
    profile = pd.read_csv(PROCESSED_DIR / "pooled_profile.csv", dtype={"user_id": str}, index_col="user_id")
    p = profile_tier(profile, models)
    p.to_csv(RESULTS_DIR / f"lodo_profile{suffix}.csv", index=False)

    rf = c[c["model"] == "RandomForest"]
    md = ["# Cross-dataset results (Random Forest)\n", "## Content tier\n",
          table(rf, ["experiment", "trained_on", "tested_on", "feature_set"]), "\n## Profile tier, leave one dataset out\n",
          table(p[p["model"] == "RandomForest"], ["tested_on", "spam_relevant", "bots", "humans"]), ""]
    (RESULTS_DIR / f"lodo{suffix}.md").write_text("\n".join(md), encoding="utf-8")
    log(f"wrote results/lodo{suffix}.md")


if __name__ == "__main__":
    main()
