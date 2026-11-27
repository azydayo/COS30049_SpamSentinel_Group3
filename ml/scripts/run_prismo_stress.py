"""Stress-test PRISMO: does its feature selection hold up across datasets and random seeds?

The paper ran one dataset and does not report stability, although GA, PSO and SA are stochastic.
For each dataset below, the two layers are repeated over several seeds:
  cresci    the 64-feature Cresci training split (seed 42 should reproduce results/selection.json)
  honeypot  Social Honeypot, the closest available match to PRISMO's own 2009-2010 Twitter data
  pooled    Cresci + Honeypot + fox8, on the features all three provide

Then, with each dataset's seed-42 FS4, every PRISMO classifier gets the paper's evaluation
(10-fold CV of FS4 against all features), plus a check on that dataset's held-out test split.

Each finished run is saved at once and skipped on restart, so an interruption loses little.

Usage:  python ml/scripts/run_prismo_stress.py [--quick] [--n-jobs 14]
Outputs: results/prismo_stress/<dataset>_seed<k>.json, results/prismo_stability.csv,
         results/prismo_cv.csv, results/prismo_stress.md
"""

from __future__ import annotations

import argparse
import dataclasses
import itertools

import _common  # noqa: F401
import numpy as np
import pandas as pd

from _common import log, read_json, write_json
from run_lodo import cap, usable
from spamsentinel_ml.config import PROCESSED_DIR, RESULTS_DIR, SelectionConfig, quick_selection_config
from spamsentinel_ml.evaluate import classification_metrics, cross_validate, summarise_cv
from spamsentinel_ml.features import FEATURE_NAMES
from spamsentinel_ml.models import MODEL_FACTORIES, make_model
from spamsentinel_ml.selection import FitnessEvaluator, priority_combine, run_ga, run_pso, run_sa

SEEDS = [42, 101, 202, 303, 404]
RIPPER_MAX_ROWS = 7000  # about the size of the Cresci training split, where it ran in reasonable time
DATASETS = {"cresci": ["cresci"], "honeypot": ["honeypot"], "pooled": ["cresci", "honeypot", "fox8"]}
# As reported by Agrawal et al. (2018) for Random Forest on their dataset.
PAPER = {"features_full": 62, "features_fs4": 19, "accuracy_fs4": 0.8826, "accuracy_full": 0.8816,
         "tpr_fs4": 0.724, "tnr_fs4": 0.962, "build_ms_fs4": 620, "build_ms_full": 1240}


def one_run(train: pd.DataFrame, names: list[str], cfg: SelectionConfig, seed: int) -> dict:
    """Layers 1 and 2 with one seed. The optimisers get different seeds, as in run_selection.py."""
    X = train[names].fillna(train[names].median()).to_numpy()
    evaluator = FitnessEvaluator(X, train["label"].to_numpy(dtype=int), cfg.fitness, seed=seed)
    n = len(names)
    runs = {"GA": run_ga(evaluator.score, n, cfg.ga, seed), "PSO": run_pso(evaluator.score, n, cfg.pso, seed + 1),
            "SA": run_sa(evaluator.score, n, cfg.sa, seed + 2)}
    combo = priority_combine({k: r.mask for k, r in runs.items()}, names)
    _, f1 = evaluator.score(combo["fs4_mask"])
    return {"seed": seed, "n_candidates": n, "n_train": len(train), "fs4": combo["fs4"],
            "priority_1": combo["priority_1"], "priority_2": combo["priority_2"], "fs4_fitness_f1": f1,
            **{k: {"features": r.selected(names), "macro_f1": r.macro_f1, "seconds": r.seconds} for k, r in runs.items()}}


def stability(runs: list[dict], names: list[str]) -> tuple[float, dict[str, float]]:
    """Mean pairwise Jaccard similarity of FS4 across seeds, and how often each feature is kept."""
    sets = [set(r["fs4"]) for r in runs]
    pairs = [len(a & b) / max(len(a | b), 1) for a, b in itertools.combinations(sets, 2)]
    return float(np.mean(pairs)) if pairs else float("nan"), {f: sum(f in s for s in sets) / len(sets) for f in names}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="tiny budgets, one seed, on a small sample")
    # Leave cores free, so that a GPU job running alongside is not starved of CPU.
    ap.add_argument("--n-jobs", type=int, default=14)
    args = ap.parse_args()
    cfg = quick_selection_config() if args.quick else SelectionConfig()
    cfg = dataclasses.replace(cfg, fitness=dataclasses.replace(cfg.fitness, n_jobs=args.n_jobs))
    seeds = SEEDS[:1] if args.quick else SEEDS
    out_dir = RESULTS_DIR / ("prismo_stress_quick" if args.quick else "prismo_stress")
    out_dir.mkdir(parents=True, exist_ok=True)

    pooled = pd.read_csv(PROCESSED_DIR / "pooled_content.csv", dtype={"user_id": str}, index_col="user_id")
    frames, runs = {}, {}
    # Round-robin over seeds: every dataset gets its seed-42 result before any repeats are run.
    for seed, (name, sources) in itertools.product(seeds, DATASETS.items()):
        df = pooled[pooled["source"].isin(sources)]
        train = cap(df[df["split"] == "train"])
        if args.quick:
            train = train.sample(n=min(800, len(train)), random_state=seed)
        names = usable(train, FEATURE_NAMES)
        frames[name] = (train, df[df["split"] == "test"], names)
        path = out_dir / f"{name}_seed{seed}.json"
        if not path.exists():
            result = one_run(train, names, cfg, seed)
            write_json(path, result)
            log(f"{name} seed {seed}: FS4 has {len(result['fs4'])} of {len(names)} features, "
                f"macro-F1 {result['fs4_fitness_f1']:.4f}")
        runs.setdefault(name, []).append(read_json(path))

    rows, cv_rows = [], []
    for name, (train, test, names) in frames.items():
        jaccard, freq = stability(runs[name], names)
        log(f"{name}: mean FS4 Jaccard across seeds {jaccard:.3f}")
        rows += [{"dataset": name, "feature": f, "kept_share": v, "mean_jaccard": jaccard} for f, v in freq.items()]
        fs4 = runs[name][0]["fs4"]
        for set_name, feats in {"Full": names, "FS4": fs4}.items():
            for model in MODEL_FACTORIES:
                # RIPPER's run time grows steeply with rows, so it trains on a sample; its n_train
                # column records this, because its scores are not strictly comparable with the others.
                fit = train.sample(n=RIPPER_MAX_ROWS, random_state=42) if model == "RIPPER" and len(train) > RIPPER_MAX_ROWS else train
                s = summarise_cv(cross_validate(model, fit[feats], fit["label"].to_numpy(dtype=int),
                                                folds=3 if args.quick else 10, n_jobs=args.n_jobs))
                est = make_model(model).fit(fit[feats], fit["label"].to_numpy(dtype=int))
                prob = est.predict_proba(test[feats])[:, 1]
                t = classification_metrics(test["label"].to_numpy(dtype=int), (prob >= 0.5).astype(int), prob)
                cv_rows.append({"dataset": name, "feature_set": set_name, "n_features": len(feats), "model": model,
                                "n_train": len(fit), **s,
                                **{f"test_{k}": v for k, v in t.items()}})
                log(f"{name} {set_name} {model}: CV F1m={s['f1_macro_mean']:.4f} acc={s['accuracy_mean']:.4f} "
                    f"test F1m={t['f1_macro']:.4f} build={s['fit_ms_mean']:.0f}ms")
    suffix = "_quick" if args.quick else ""
    stab = pd.DataFrame(rows)
    cv = pd.DataFrame(cv_rows)
    stab.to_csv(RESULTS_DIR / f"prismo_stability{suffix}.csv", index=False)
    cv.to_csv(RESULTS_DIR / f"prismo_cv{suffix}.csv", index=False)
    (RESULTS_DIR / f"prismo_stress{suffix}.md").write_text(markdown(cv, stab), encoding="utf-8")
    log("done")


def markdown(cv: pd.DataFrame, stab: pd.DataFrame) -> str:
    out = ["# PRISMO stress test\n", "## Random Forest compared with the paper\n",
           "| Dataset | Features (Full -> FS4) | Accuracy Full | Accuracy FS4 | TPR FS4 | TNR FS4 | Build ms Full | Build ms FS4 |",
           "|---|---|---|---|---|---|---|---|",
           f"| PRISMO paper | {PAPER['features_full']} -> {PAPER['features_fs4']} | {PAPER['accuracy_full']:.4f} | "
           f"{PAPER['accuracy_fs4']:.4f} | {PAPER['tpr_fs4']:.4f} | {PAPER['tnr_fs4']:.4f} | {PAPER['build_ms_full']} | {PAPER['build_ms_fs4']} |"]
    rf = cv[cv["model"] == "RandomForest"].set_index(["dataset", "feature_set"])
    for name in cv["dataset"].unique():
        full, fs4 = rf.loc[(name, "Full")], rf.loc[(name, "FS4")]
        out.append(f"| {name} | {full['n_features']} -> {fs4['n_features']} | {full['accuracy_mean']:.4f} | "
                   f"{fs4['accuracy_mean']:.4f} | {fs4['tpr_mean']:.4f} | {fs4['tnr_mean']:.4f} | "
                   f"{full['fit_ms_mean']:.0f} | {fs4['fit_ms_mean']:.0f} |")
    out += ["\n## FS4 stability across seeds\n", "| Dataset | Mean Jaccard | Kept in every seed |", "|---|---|---|"]
    for name, g in stab.groupby("dataset"):
        always = ", ".join(g.loc[g["kept_share"] == 1.0, "feature"])
        out.append(f"| {name} | {g['mean_jaccard'].iloc[0]:.3f} | {always or 'none'} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    main()
