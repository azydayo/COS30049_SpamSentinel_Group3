"""L0 for the pooled data: English account texts for Cresci, Honeypot and fox8.

Cresci's texts are reused from prepare_text.py. Honeypot is far larger than the other two, so a
stratified sample is prepared (the text models could not use more within the GPU budget). Honeypot
never published its bios, so its text is tweets only; fox8 has both.

Usage:  python ml/scripts/prepare_pooled_text.py
Output: data/processed/pooled_text.parquet
        (user_id, source, group, label, split, description, tweets, text, has_english_text)
"""

from __future__ import annotations

import _common  # noqa: F401
import pandas as pd

from _common import log
from spamsentinel_ml.config import INTERIM_DIR, PROCESSED_DIR, SEED
from spamsentinel_ml.data.sources import load_fox8
from spamsentinel_ml.text.prepare import account_texts, format_account

HONEYPOT_SAMPLE = {"train": 5000, "test": 1000}  # accounts per class


def texts_for(accounts: pd.DataFrame, users: pd.DataFrame, tweets: pd.DataFrame) -> pd.DataFrame:
    t = account_texts(users, tweets.sort_values(["user_id", "time"], ascending=[True, False]))
    df = accounts[["source", "group", "label", "split"]].join(t[["description", "tweets", "has_english_text"]], how="left")
    df["tweets"] = df["tweets"].apply(lambda v: v if isinstance(v, list) else [])
    df["description"] = df["description"].fillna("")
    df["has_english_text"] = df["has_english_text"].fillna(False).astype(bool)
    return df


def main() -> None:
    pooled = pd.read_csv(PROCESSED_DIR / "pooled_content.csv", dtype={"user_id": str}, index_col="user_id",
                         usecols=["user_id", "source", "group", "label", "split"])

    cresci = pd.read_parquet(PROCESSED_DIR / "text_accounts.parquet")
    cresci.index = cresci.index.astype(str)
    cresci = cresci.assign(source="cresci")[["source", "group", "label", "split", "description", "tweets", "has_english_text"]]
    cresci["tweets"] = cresci["tweets"].apply(list)
    log(f"cresci: {len(cresci):,} accounts")

    hp = pooled[pooled["source"] == "honeypot"]
    hp = pd.concat([g.sample(n=min(HONEYPOT_SAMPLE[split], len(g)), random_state=SEED)
                    for (split, _), g in hp.groupby(["split", "label"])])
    tweets = pd.read_parquet(INTERIM_DIR / "tweets_honeypot.parquet")
    tweets = tweets[tweets["user_id"].isin(hp.index)]
    honeypot = texts_for(hp, pd.DataFrame({"id": hp.index, "description": ""}), tweets)
    log(f"honeypot: {len(honeypot):,} accounts, {int((~honeypot['has_english_text']).sum()):,} without English text")

    users, tweets, _ = load_fox8()
    fx = pooled[pooled["source"] == "fox8"]
    # One fox8 account appears in two of its source lists; clean() already kept a single row for it.
    users = users[users["id"].isin(fx.index)].drop_duplicates("id")
    tweets = tweets[tweets["user_id"].isin(fx.index)].drop_duplicates("id")
    fox8 = texts_for(fx, users, tweets)
    log(f"fox8: {len(fox8):,} accounts, {int((~fox8['has_english_text']).sum()):,} without English text")

    df = pd.concat([cresci, honeypot, fox8])
    df.index.name = "user_id"
    df["text"] = [format_account(d, t) for d, t in zip(df["description"], df["tweets"])]
    df.to_parquet(PROCESSED_DIR / "pooled_text.parquet")
    log(f"wrote {len(df):,} account texts")


if __name__ == "__main__":
    main()
