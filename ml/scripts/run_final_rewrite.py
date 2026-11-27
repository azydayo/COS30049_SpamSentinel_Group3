"""L4 for the final model: does it still flag spam accounts whose tweets an LLM rewrote?

Replays the saved rewrites from adversarial_rewrite.py, so every model faces the same attack and no
GPU is needed. Content features are recomputed from the rewritten tweets, as in the original test.
The Random Forest on FS4 is rescored too: it should reproduce its saved result, which shows the replay
matches the original run.

Usage:  python ml/scripts/run_final_rewrite.py
Output: results/final_model_rewrite.json
"""

from __future__ import annotations

import json

import _common  # noqa: F401
import pandas as pd

from _common import log, read_json, write_json
from adversarial_rewrite import pick_accounts
from spamsentinel_ml.config import MODELS_DIR, PROCESSED_DIR, RESULTS_DIR
from spamsentinel_ml.data.cresci import load_tweets, load_users
from spamsentinel_ml.export import load_bundle, predict
from spamsentinel_ml.features import build_account_features


def load_attack() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Users, original tweets and rewritten tweets for the accounts with a usable rewrite."""
    rows = [json.loads(line) for line in (RESULTS_DIR / "adversarial_rewrites.jsonl").open(encoding="utf-8")]
    rows = [r for r in rows if r["rewritten"] is not None]
    wanted = {r["user_id"]: r for r in rows}
    chosen = pick_accounts(200)
    users_all, tweets_all = [], []
    for group in chosen["group"].unique():
        ids = set(chosen.index[chosen["group"] == group]) & set(wanted)
        u = load_users(group)
        users_all.append(u[u["id"].astype(str).isin(ids)])
        t = load_tweets(group)
        tweets_all.append(t[t["user_id"].isin(ids)].copy())
    users, tweets = pd.concat(users_all), pd.concat(tweets_all)
    adv = tweets.copy()
    for uid, row in wanted.items():
        # The saved originals say which tweets were attacked; an account's duplicates all get the first rewrite.
        own = tweets[tweets["user_id"] == uid]
        swap = dict(zip(row["original"], row["rewritten"]))
        hit = own["text"].fillna("").astype(str).isin(swap)
        adv.loc[own.index[hit], "text"] = own.loc[hit, "text"].astype(str).map(swap)
    return users, tweets, adv


def main() -> None:
    users, tweets, adv = load_attack()
    before, after = build_account_features(users, tweets), build_account_features(users, adv)
    ids = before.index

    # The attack must not include accounts the final model trained on.
    splits = pd.read_csv(PROCESSED_DIR / "pooled_content.csv", dtype={"user_id": str}, usecols=["user_id", "split"], index_col="user_id")["split"]
    in_pool = splits.reindex(ids.astype(str))
    assert not (in_pool == "train").any(), "a rewritten account is in the final model's training split"

    results = {"n_accounts": len(ids), "not_in_pooled_data": int(in_pool.isna().sum())}
    for key, path in (("final_model", "spamsentinel_final.joblib"), ("prismo_rf_fs4", "spamsentinel_model.joblib")):
        bundle = load_bundle(MODELS_DIR / path)
        p0 = predict(bundle, before)["spam_score"].to_numpy()
        p1 = predict(bundle, after)["spam_score"].to_numpy()
        results[key] = {"tpr_before": float((p0 >= 0.5).mean()), "tpr_after": float((p1 >= 0.5).mean()),
                        "mean_score_before": float(p0.mean()), "mean_score_after": float(p1.mean())}
        log(f"{key}: TPR {results[key]['tpr_before']:.3f} -> {results[key]['tpr_after']:.3f}, "
            f"mean score {p0.mean():.3f} -> {p1.mean():.3f}")

    final = load_bundle(MODELS_DIR / "spamsentinel_final.joblib")["features"]
    differs = (before[final] != after[final]) & ~(before[final].isna() & after[final].isna())
    results["final_features_changed"] = differs.mean().loc[lambda s: s > 0].sort_values(ascending=False).round(3).to_dict()
    results["saved_rf_result"] = read_json(RESULTS_DIR / "adversarial.json")["prismo_rf_fs4"]
    write_json(RESULTS_DIR / "final_model_rewrite.json", results)
    log(f"share of accounts with each feature changed: {results['final_features_changed']}")


if __name__ == "__main__":
    main()
