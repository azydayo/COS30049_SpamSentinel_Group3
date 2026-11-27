"""L2 across datasets: does the fine-tuned LLM recognise spam from a source it never saw?

Four runs, chosen to answer separate questions:
  cresci_numbers   the existing Cresci adapter, no retraining. How far does it transfer?
                   Honeypot has no replies, client or default-image data, so its prompts say "unknown".
  cresci_text      same training accounts, no numbers in the prompt. Does the LLM really read the text?
  without_fox8     older spam only (text). Can it catch ChatGPT-written bots?
  pooled_text      all three sources (text). The final pooled LLM.

Text-only prompts are also scored on the L4 adversarial rewrites, because the numeric prompt's
robustness could simply come from reading numbers that rewriting does not change.

Every source is scored on its test split, whether seen or not, because scoring takes about a
second per account. Scores are saved in chunks and adapters as soon as they are trained, so a
Windows GPU reset loses little: restart the script and it carries on. The script also exits with
code 3 after each training run, and must be run again until it exits with 0.

Usage:  python ml/scripts/run_llm_lodo.py [--smoke N]
Outputs: models/llm_lora_<run>/, results/llm_lodo/<run>/<source>.csv,
         results/llm_lodo.csv, results/llm_lodo.md, results/llm_adversarial_text.json
"""

from __future__ import annotations

import argparse
import dataclasses
import gc
import json

import _common  # noqa: F401
import pandas as pd
import torch

from _common import log, write_json
from spamsentinel_ml.config import MODELS_DIR, PROCESSED_DIR, RESULTS_DIR, SEED
from spamsentinel_ml.evaluate import classification_metrics
from spamsentinel_ml.text.llm_classifier import PROMPT_NUMBERS, LLMConfig, account_prompt, load_model, score, train_qlora

SOURCES = ["cresci", "honeypot", "fox8"]
PER_CLASS = 1500  # per source: about 4 h of training for the largest run
CRESCI_TRAIN = 3500  # the size the original numeric adapter was trained on
CHUNK = 200  # accounts scored between saves
RESTART_CODE = 3  # exit code asking the calling loop to run the script again
RUNS = {
    "cresci_numbers": {"sources": ["cresci"], "numbers": True, "adapter": MODELS_DIR / "llm_lora"},
    "cresci_text": {"sources": ["cresci"], "numbers": False},
    "without_fox8": {"sources": ["cresci", "honeypot"], "numbers": False},
    "pooled_text": {"sources": SOURCES, "numbers": False},
}
METRICS = ["accuracy", "tpr", "tnr", "f1_macro", "roc_auc"]


def training_accounts(df: pd.DataFrame, sources: list[str]) -> pd.DataFrame:
    train = df[df["source"].isin(sources) & (df["split"] == "train")]
    if sources == ["cresci"]:
        # The same stratified sample as train_llm_qlora.py, so the two adapters compare directly.
        return train.groupby("group", group_keys=False).sample(frac=CRESCI_TRAIN / len(train), random_state=SEED)
    return pd.concat(g.sample(n=min(PER_CLASS, len(g)), random_state=SEED) for _, g in train.groupby(["source", "label"]))


def prompts_for(df: pd.DataFrame, feats: pd.DataFrame, cfg: LLMConfig) -> list[str]:
    rows = feats.reindex(df.index).to_dict(orient="records")  # an account with no row reads as "unknown"
    return [account_prompt(r, d, list(t), cfg) for r, d, t in zip(rows, df["description"], df["tweets"])]


def score_saved(model, tok, part: pd.DataFrame, feats: pd.DataFrame, cfg: LLMConfig, path) -> pd.Series:
    """P(spam) for `part`, keeping what an interrupted earlier attempt already scored."""
    done = pd.read_csv(path, dtype={"user_id": str}, index_col="user_id")["score"] if path.exists() else pd.Series(dtype=float)
    todo = part[~part.index.isin(done.index)]
    for i in range(0, len(todo), CHUNK):
        chunk = todo.iloc[i: i + CHUNK]
        prob, _ = score(model, tok, prompts_for(chunk, feats, cfg), cfg)
        done = pd.concat([done, pd.Series(prob, index=chunk.index)])
        done.rename("score").rename_axis("user_id").to_csv(path)
        log(f"  scored {len(done):,}/{len(part):,}")
    return done.reindex(part.index)


def score_rewrites(model, tok, descriptions: pd.Series, cfg: LLMConfig) -> dict:
    """Share of spam accounts flagged before and after their tweets were rewritten."""
    rows = [json.loads(line) for line in (RESULTS_DIR / "adversarial_rewrites.jsonl").open(encoding="utf-8")]
    rows = [r for r in rows if r["rewritten"] is not None]
    before = [account_prompt({}, descriptions[r["user_id"]], r["original"], cfg) for r in rows]
    after = [account_prompt({}, descriptions[r["user_id"]], r["rewritten"], cfg) for r in rows]
    tpr_before = float((score(model, tok, before, cfg)[0] >= 0.5).mean())
    tpr_after = float((score(model, tok, after, cfg)[0] >= 0.5).mean())
    return {"n_accounts": len(rows), "tpr_before": tpr_before, "tpr_after": tpr_after, "tpr_drop": tpr_before - tpr_after}


def run_finished(name: str, run: dict, run_dir, tests: dict[str, pd.DataFrame], adversarial: dict) -> bool:
    """True if every test account has a saved score and any rewrite test is done."""
    if not run["numbers"] and name not in adversarial:
        return False
    for source, part in tests.items():
        path = run_dir / f"{source}.csv"
        if not path.exists():
            return False
        saved = pd.read_csv(path, dtype={"user_id": str}, usecols=["user_id"])["user_id"]
        if not part.index.isin(saved).all():
            return False
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", type=int, default=0, help="train on N accounts and score about N per source")
    args = ap.parse_args()
    tag = "_smoke" if args.smoke else ""
    out_dir = RESULTS_DIR / f"llm_lodo{tag}"

    df = pd.read_parquet(PROCESSED_DIR / "pooled_text.parquet")
    df.index = df.index.astype(str)
    feats = pd.read_csv(PROCESSED_DIR / "pooled_content.csv", dtype={"user_id": str}, index_col="user_id",
                        usecols=["user_id"] + [key for key, _, _ in PROMPT_NUMBERS])
    tests = {s: df[(df["source"] == s) & (df["split"] == "test")] for s in SOURCES}
    if args.smoke:
        tests = {s: t.groupby("label", group_keys=False).sample(n=args.smoke // 2, random_state=SEED) for s, t in tests.items()}

    results, adversarial = [], {}
    adv_path = RESULTS_DIR / f"llm_adversarial_text{tag}.json"
    if adv_path.exists():
        adversarial = json.loads(adv_path.read_text(encoding="utf-8"))
    model_loaded = False  # by this process, at any point
    for name, run in RUNS.items():
        cfg = dataclasses.replace(LLMConfig(), use_numbers=run["numbers"])
        run_dir = out_dir / name
        run_dir.mkdir(parents=True, exist_ok=True)
        adapter = run.get("adapter", MODELS_DIR / f"llm_lora_{name}{tag}")

        if not adapter.exists():
            # Training after a model was loaded here ran about 10 times slower, with the same symptoms
            # as the scoring slowdown below. Training therefore always starts in a clean process.
            if model_loaded:
                log(f"{name}: restart to train in a clean process")
                raise SystemExit(RESTART_CODE)
            train = training_accounts(df, run["sources"])
            if args.smoke:
                train = train.groupby("label", group_keys=False).sample(n=args.smoke // 2, random_state=SEED)
            log(f"{name}: training on {len(train):,} accounts from {run['sources']}")
            tok, model = load_model(cfg)
            model, info = train_qlora(model, tok, prompts_for(train, feats, cfg), train["label"].to_numpy(dtype=int), cfg,
                                      log, checkpoint_dir=MODELS_DIR / f"llm_lora_{name}{tag}_checkpoint")
            write_json(run_dir / "training.json", {**info, "n_train": len(train), "sources": run["sources"], "config": cfg.to_dict()})
            model.save_pretrained(adapter)
            tok.save_pretrained(adapter)
            # Scoring in the process that trained ran about 6 times slower, with the GPU busy but drawing
            # little power, which suggests its memory was not freed. Stop here; the restart scores it cleanly.
            log(f"{name}: adapter saved, restart to score it")
            raise SystemExit(RESTART_CODE)

        # A finished run is only re-read from its saved scores, so it needs no model on the GPU.
        tok, model = None, None
        if not run_finished(name, run, run_dir, tests, adversarial):
            tok, model = load_model(cfg, adapter_path=adapter)  # reloaded so scoring matches how the adapter is used later
            model_loaded = True
        for source, part in tests.items():
            log(f"{name} -> {source}: {len(part):,} accounts")
            prob = score_saved(model, tok, part, feats, cfg, run_dir / f"{source}.csv").to_numpy()
            y, eng = part["label"].to_numpy(dtype=int), part["has_english_text"].to_numpy()
            m = classification_metrics(y, (prob >= 0.5).astype(int), prob)
            m_en = classification_metrics(y[eng], (prob[eng] >= 0.5).astype(int), prob[eng])
            results.append({"run": name, "trained_on": "+".join(run["sources"]), "numbers": run["numbers"], "tested_on": source,
                            "seen_in_training": source in run["sources"], "n_test": len(part), **m,
                            "f1_macro_english": m_en["f1_macro"], "roc_auc_english": m_en["roc_auc"]})
            r = results[-1]
            log(f"{name} -> {source}: F1m={r['f1_macro']:.3f} AUC={r['roc_auc']:.3f} TPR={r['tpr']:.3f} TNR={r['tnr']:.3f}")
        if not run["numbers"] and name not in adversarial:
            adversarial[name] = score_rewrites(model, tok, df["description"], cfg)
            write_json(adv_path, adversarial)
            log(f"{name} rewrites: TPR {adversarial[name]['tpr_before']:.3f} -> {adversarial[name]['tpr_after']:.3f}")
        del model
        gc.collect()
        torch.cuda.empty_cache()

    table = pd.DataFrame(results)
    table.to_csv(RESULTS_DIR / f"llm_lodo{tag}.csv", index=False)
    lines = ["# QLoRA LLM across datasets\n", "| Run | Trained on | Tested on | Seen? | " + " | ".join(METRICS) + " |",
             "|---|---|---|---|" + "---|" * len(METRICS)]
    for _, r in table.iterrows():
        lines.append(f"| {r['run']} | {r['trained_on']} | {r['tested_on']} | {r['seen_in_training']} | "
                     + " | ".join(f"{r[m]:.3f}" for m in METRICS) + " |")
    (RESULTS_DIR / f"llm_lodo{tag}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log("done")


if __name__ == "__main__":
    main()
