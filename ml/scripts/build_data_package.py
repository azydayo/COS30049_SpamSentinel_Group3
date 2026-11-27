"""Build dataset/, the processed data that goes in the submission.

The brief asks for only the data the final model used, so this keeps the content-tier accounts and the
columns run_final_model.py reads. Tweets, profile-only sources and other features stay out. Account IDs
are replaced by row numbers because nothing needs the real ones, and row order is kept, so training on
this file gives the same model as training on data/processed/pooled_content.csv.

Usage:  python ml/scripts/build_data_package.py
Outputs: dataset/spamsentinel_final_data.csv, dataset/data_dictionary.csv, dataset/README.md,
         dataset/LICENSE_DISCLAIMER.txt
"""

from __future__ import annotations

import _common  # noqa: F401
import pandas as pd

from _common import log
from run_final_model import final_features, final_training_set
from run_evaluation import SOURCES
from run_lodo import cap
from spamsentinel_ml.config import PROCESSED_DIR, ROOT
from spamsentinel_ml.features import data_dictionary

OUT = ROOT / "dataset"
KEY_COLUMNS = ["source", "group", "label", "split"]

LICENCE_EXTRA = """

SOCIAL HONEYPOT (Caverlee-2011)
Lee, K., Eoff, B.D. and Caverlee, J. (2011) Seven months with the devils: a long-term study of content
polluters on Twitter. ICWSM 2011. Used for academic research only.

FOX8-23
Yang, K.-C. and Menczer, F. (2024) Anatomy of an AI-powered malicious social botnet. Journal of
Quantitative Description: Digital Media, 4. Released on Zenodo under CC BY 4.0.

This package holds numeric features computed from those datasets. It holds no tweets, names, screen
names or account IDs. Check each source's own terms before any reuse.
"""


def readme(data: pd.DataFrame, final: list[str], extra: list[str]) -> str:
    counts = data.groupby(["source", "split", "label"]).size().unstack("label").rename(columns={0: "genuine", 1: "spam"})
    return f"""# SpamSentinel final model data

`spamsentinel_final_data.csv` holds {len(data):,} accounts, one per row. `data_dictionary.csv` explains each feature.

## Columns

- `user_id`: a row number. The real account IDs were removed.
- `source`: the dataset the account came from (`cresci`, `honeypot` or `fox8`).
- `group`: the account group within that source, such as a spam family.
- `label`: 1 for spam or bot, 0 for genuine.
- `split`: `train` or `test`. The final model trains only on `train`.
- {len(final)} features used by the final model.
- {len(extra)} further features, used only in the unseen-Honeypot test: {", ".join(f"`{f}`" for f in extra)}. Honeypot accounts have
  no values for them. They are absent from the final model, because a feature must exist in every source.

## Accounts

```
{counts.to_string()}
```

The final model trains on {len(final_training_set(data)):,} of the training accounts, at most 5,000 per class in each source, so
that Honeypot cannot outweigh the others. All accounts are used to compare candidate models.

## How it was processed

1. Tweets and profiles were turned into numeric features for each account (`ml/scripts/build_features.py`, `ml/scripts/build_pooled.py`).
2. Accounts appearing in more than one source were kept once.
3. fox8 tweets that reveal the bot, such as "as an AI language model", were removed before computing features.
4. A feature a source cannot provide stays empty. It is filled with the training median when a model is fitted.
5. Features tied to when data was collected were excluded, including `n_tweets_collected`.

## Reproducing the final model

```bash
python ml/scripts/run_final_model.py --data dataset/spamsentinel_final_data.csv
```
"""


def main() -> None:
    df = pd.read_csv(PROCESSED_DIR / "pooled_content.csv", dtype={"user_id": str}, index_col="user_id")
    final = final_features(final_training_set(df))
    # Leaving a source out can make a feature usable, so the left-out tests may need more than the final model does.
    used = set(final)
    for s in SOURCES:
        used |= set(final_features(cap(df[(df["source"] != s) & (df["split"] == "train")])))
    columns = [c for c in df.columns if c in used]
    extra = [c for c in columns if c not in final]

    data = df[KEY_COLUMNS + columns].copy()
    data.index = pd.Index([f"a{i:06d}" for i in range(1, len(data) + 1)], name="user_id")
    assert data[columns].select_dtypes(exclude="number").empty, "only numeric features belong in the package"

    OUT.mkdir(exist_ok=True)
    data.to_csv(OUT / "spamsentinel_final_data.csv")
    dictionary = data_dictionary(final_training_set(df))
    dictionary = dictionary[dictionary["feature"].isin(columns)].copy()
    dictionary.insert(1, "in_final_model", dictionary["feature"].isin(final))
    dictionary.to_csv(OUT / "data_dictionary.csv", index=False)
    (OUT / "README.md").write_text(readme(data, final, extra), encoding="utf-8")
    licence = (PROCESSED_DIR / "LICENSE_DISCLAIMER.txt").read_text(encoding="utf-8")
    (OUT / "LICENSE_DISCLAIMER.txt").write_text(licence.rstrip() + LICENCE_EXTRA, encoding="utf-8")
    log(f"wrote {len(data):,} accounts, {len(final)} final and {len(extra)} extra features to {OUT}")


if __name__ == "__main__":
    main()
