"""Why is the untrained Qwen's ROC-AUC below chance (0.43)? Controlled checks on the test split.

An AUC well below 0.5 means the scores are informative but point the wrong way, so before
reporting it the prompt and label handling must be ruled out. Each variant changes one thing:
  base         the original prompt (should reproduce results/llm_zero_shot_local.json)
  swapped      the two label words swapped in the instruction: tests for a word-order bias
  neutral      a shorter instruction that does not define spam
  text_only    no behaviour numbers in the prompt
  few_shot     four labelled training accounts shown first (two of each class)

Usage:  python ml/scripts/check_zero_shot.py
Outputs: results/llm_zero_shot_checks.json
"""

from __future__ import annotations

import dataclasses

import _common  # noqa: F401
import pandas as pd
import torch
from sklearn.metrics import roc_auc_score

from _common import log, write_json
from spamsentinel_ml.config import PROCESSED_DIR, RESULTS_DIR, SEED
from spamsentinel_ml.text.llm_classifier import SYSTEM_PROMPT, LLMConfig, account_prompt, load_model, score

SWAPPED = SYSTEM_PROMPT.replace("spam or genuine", "genuine or spam")
NEUTRAL = "Is this social media account spam or genuine? Answer with exactly one word: spam or genuine."


def prompts_for(df: pd.DataFrame, feats: pd.DataFrame, cfg: LLMConfig) -> list[str]:
    rows = feats.loc[df.index].to_dict(orient="index")
    return [account_prompt(rows[u], d, list(t), cfg) for u, d, t in zip(df.index, df["description"], df["tweets"])]


def main() -> None:
    df = pd.read_parquet(PROCESSED_DIR / "text_accounts.parquet")
    df.index = df.index.astype(str)
    feats = pd.concat([pd.read_csv(PROCESSED_DIR / f, index_col="user_id") for f in ("train.csv", "test.csv")])
    feats.index = feats.index.astype(str)
    train, test = df[df["split"] == "train"], df[df["split"] == "test"]
    y = test["label"].to_numpy()

    base = LLMConfig()
    # Few-shot examples come from training accounts with English text, never from the test split.
    pool = train[train["has_english_text"]]
    shots = pool.groupby("label", group_keys=False).sample(n=2, random_state=SEED)
    short = dataclasses.replace(base, max_tweets=3, max_tweet_chars=120)
    examples = tuple((p, "spam" if lab == 1 else "genuine")
                     for p, lab in zip(prompts_for(shots, feats, short), shots["label"]))

    variants = {
        "base": base,
        "swapped": dataclasses.replace(base, system_prompt=SWAPPED),
        "neutral": dataclasses.replace(base, system_prompt=NEUTRAL),
        "text_only": dataclasses.replace(base, use_numbers=False),
        # Room for the examples as well as the account; a smaller batch keeps it within 8 GB.
        "few_shot": dataclasses.replace(base, few_shot=examples, max_length=1536),
    }
    tok, model = load_model(base)
    report = {}
    for name, cfg in variants.items():
        prob, ms = score(model, tok, prompts_for(test, feats, cfg), cfg, batch_size=2 if cfg.few_shot else 8)
        # Per-group AUC needs both classes, so each spam family is compared with all genuine accounts.
        by_group = {}
        for group in test.loc[test["label"] == 1, "group"].unique():
            mask = (test["label"] == 0).to_numpy() | (test["group"] == group).to_numpy()
            by_group[group] = float(roc_auc_score(y[mask], prob[mask]))
        report[name] = {"roc_auc": float(roc_auc_score(y, prob)), "mean_p_spam": float(prob.mean()),
                        "mean_p_spam_genuine": float(prob[y == 0].mean()), "mean_p_spam_spam": float(prob[y == 1].mean()),
                        "auc_by_spam_family": by_group, "ms_per_account": ms}
        log(f"{name}: AUC={report[name]['roc_auc']:.4f} mean P(spam) genuine={report[name]['mean_p_spam_genuine']:.3f} "
            f"spam={report[name]['mean_p_spam_spam']:.3f} by family={ {k: round(v, 3) for k, v in by_group.items()} }")
        torch.cuda.empty_cache()
    write_json(RESULTS_DIR / "llm_zero_shot_checks.json", report)


if __name__ == "__main__":
    main()
