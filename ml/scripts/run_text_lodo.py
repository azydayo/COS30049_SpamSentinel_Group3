"""L1 across datasets: does the text encoder recognise spam from a source it never saw?

The same questions as run_lodo.py, for a model that reads text. In particular, can a model trained
on older spam catch fox8's ChatGPT-written tweets? Each training source is capped per class so that
no source dominates. A left-out source is scored in full; a source used in training is scored on
its test split only. The last run trains on all three sources and is the pooled final encoder.

Each finished run is saved at once and skipped on restart, because Windows GPU resets can kill a run.

Usage:  python ml/scripts/run_text_lodo.py [--smoke]
Outputs: results/text_lodo/<run>.json, results/text_lodo.csv, results/text_lodo.md,
         models/text_encoder_pooled/, data/processed/pooled_text_scores.csv
"""

from __future__ import annotations

import argparse

import _common  # noqa: F401
import pandas as pd
import torch

from _common import log, read_json, write_json
from run_lodo import cap
from spamsentinel_ml.config import MODELS_DIR, PROCESSED_DIR, RESULTS_DIR
from spamsentinel_ml.evaluate import classification_metrics
from spamsentinel_ml.text.encoder import EncoderConfig, predict_proba, save_encoder, train_encoder

SOURCES = ["cresci", "honeypot", "fox8"]
RUNS = {
    "cresci_only": ["cresci"], "honeypot_only": ["honeypot"], "fox8_only": ["fox8"],
    "without_cresci": ["honeypot", "fox8"], "without_honeypot": ["cresci", "fox8"], "without_fox8": ["cresci", "honeypot"],
    "pooled": SOURCES,
}
METRICS = ["accuracy", "tpr", "tnr", "f1_macro", "roc_auc"]


def score_sources(model, tok, df: pd.DataFrame, trained_on: list[str], cfg) -> tuple[list[dict], pd.Series]:
    """Metrics per source, overall and on accounts with English text, plus every account's score."""
    rows, all_scores = [], []
    for source in SOURCES:
        src = df[df["source"] == source]
        seen = source in trained_on
        # The train split of a seen source was used to fit the model, so it cannot be scored.
        part = src[src["split"] == "test"] if seen else src
        prob = predict_proba(model, tok, part["text"].tolist(), cfg)
        all_scores.append(pd.Series(prob, index=part.index))
        y = part["label"].to_numpy(dtype=int)
        eng = part["has_english_text"].to_numpy()
        rows.append({"tested_on": source, "seen_in_training": seen, "n_test": len(part),
                     **classification_metrics(y, (prob >= 0.5).astype(int), prob),
                     "f1_macro_english": classification_metrics(y[eng], (prob[eng] >= 0.5).astype(int), prob[eng])["f1_macro"],
                     "roc_auc_english": classification_metrics(y[eng], (prob[eng] >= 0.5).astype(int), prob[eng])["roc_auc"]})
    return rows, pd.concat(all_scores)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true", help="small samples and one epoch")
    args = ap.parse_args()
    df = pd.read_parquet(PROCESSED_DIR / "pooled_text.parquet")
    df.index = df.index.astype(str)
    cfg = EncoderConfig(epochs=1) if args.smoke else EncoderConfig()
    out_dir = RESULTS_DIR / ("text_lodo_smoke" if args.smoke else "text_lodo")
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.smoke:
        df = df.groupby(["source", "label", "split"], group_keys=False).sample(frac=0.03, random_state=42)

    results = []
    for name, sources in RUNS.items():
        path = out_dir / f"{name}.json"
        # An existing file means the run finished before a restart, so only its results are read.
        if not path.exists():
            train = cap(df[df["source"].isin(sources) & (df["split"] == "train")])
            log(f"{name}: training on {len(train):,} accounts from {sources}")
            model, tok, info = train_encoder(train["text"].tolist(), train["label"].to_numpy(dtype=int), cfg, log)
            rows, scores = score_sources(model, tok, df, sources, cfg)
            write_json(path, {"run": name, "trained_on": sources, "n_train": len(train),
                              "train_seconds": info["train_seconds"], "rows": rows})
            if name == "pooled" and not args.smoke:
                save_encoder(model, tok, MODELS_DIR / "text_encoder_pooled", {**info, "config": cfg.to_dict()})
                scores.rename("text_spam_score").rename_axis("user_id").to_csv(PROCESSED_DIR / "pooled_text_scores.csv")
            # One 8 GB GPU cannot hold the old model while the next one trains.
            del model
            torch.cuda.empty_cache()
        saved = read_json(path)
        for r in saved["rows"]:
            results.append({"run": name, "trained_on": "+".join(sources), **r})
            log(f"{name} -> {r['tested_on']}: F1m={r['f1_macro']:.3f} AUC={r['roc_auc']:.3f} TPR={r['tpr']:.3f} TNR={r['tnr']:.3f}")

    table = pd.DataFrame(results)
    suffix = "_smoke" if args.smoke else ""
    table.to_csv(RESULTS_DIR / f"text_lodo{suffix}.csv", index=False)
    lines = ["# Text encoder across datasets\n", "| Trained on | Tested on | Seen? | " + " | ".join(METRICS) + " |",
             "|---|---|---|" + "---|" * len(METRICS)]
    for _, r in table.iterrows():
        lines.append(f"| {r['trained_on']} | {r['tested_on']} | {r['seen_in_training']} | " + " | ".join(f"{r[m]:.3f}" for m in METRICS) + " |")
    (RESULTS_DIR / f"text_lodo{suffix}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log("done")


if __name__ == "__main__":
    main()
