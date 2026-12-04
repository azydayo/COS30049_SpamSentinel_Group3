"""Score accounts with an exported model.

Three ways to supply accounts:
  --input accounts.csv   one account per row, with a column for each feature the model needs
  --account '{"followers_count": 12, ...}'   a single account as JSON
  --samples              the sample accounts exported with the model (models/sample_accounts.json)

Features left out are treated as missing and filled with the training median, which lowers
the quality of the prediction, so they are listed in a warning. Use --list-features to see
what the model expects.

Usage:
  python ml/scripts/predict.py --samples
  python ml/scripts/predict.py --input accounts.csv --output predictions.csv
  python ml/scripts/predict.py --account '{"followers_count": 12, "followees_count": 2000}'
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import _common  # noqa: F401
import pandas as pd

from spamsentinel_ml.config import MODELS_DIR
from spamsentinel_ml.export import load_bundle, predict


def read_accounts(args: argparse.Namespace) -> pd.DataFrame:
    if args.input:
        return pd.read_csv(args.input)
    if args.account:
        # A typing slip in the shell should get a one-line explanation, not a Python traceback.
        try:
            account = json.loads(args.account)
        except json.JSONDecodeError as err:
            raise ValueError(f"--account is not valid JSON ({err.msg}); "
                             'give one object, such as \'{"followers_count": 120}\'') from None
        if not isinstance(account, dict):
            raise ValueError("--account must be one JSON object of feature names and values")
        return pd.DataFrame([account])
    samples = json.loads((MODELS_DIR / "sample_accounts.json").read_text(encoding="utf-8"))
    # Each sample holds its features in a nested dict, next to its true label and kind.
    return pd.DataFrame([{"kind": s["kind"], "true_label": s["true_label"], **s["features"]} for s in samples])


def align(accounts: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    """Rows with exactly the model's columns; a missing column becomes NaN for the imputer."""
    missing = [f for f in features if f not in accounts.columns]
    if missing:
        print(f"warning: missing features filled with the training median: {', '.join(missing)}", file=sys.stderr)
    return accounts.reindex(columns=features).apply(pd.to_numeric, errors="coerce")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--input", type=Path, help="CSV of accounts")
    src.add_argument("--account", help="one account as a JSON object")
    src.add_argument("--samples", action="store_true", help="score the exported sample accounts")
    ap.add_argument("--model", type=Path, default=MODELS_DIR / "spamsentinel_final.joblib")
    ap.add_argument("--output", type=Path, help="write a CSV instead of printing")
    ap.add_argument("--list-features", action="store_true", help="print the expected features and exit")
    args = ap.parse_args()

    bundle = load_bundle(args.model)
    if args.list_features:
        for meta in bundle["feature_meta"]:
            print(f"{meta['name']:40s} {meta['unit']:12s} {meta['description']}")
        return
    if not (args.input or args.account or args.samples):
        ap.error("supply --input, --account or --samples")

    try:
        accounts = read_accounts(args)
    except ValueError as err:
        ap.error(str(err))
    result = predict(bundle, align(accounts, bundle["features"]))
    # Keep any identifier the caller supplied, so results can be joined back to their accounts.
    for col in ("true_label", "kind", "id", "user_id"):
        if col in accounts.columns:
            result.insert(0, col, accounts[col].values)
    if args.output:
        result.to_csv(args.output, index=False)
        print(f"wrote {len(result)} predictions to {args.output}")
    else:
        print(result.to_string(index=False, float_format=lambda v: f"{v:.3f}"))


if __name__ == "__main__":
    main()
