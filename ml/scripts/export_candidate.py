"""Train a candidate model from the data package and save it as a bundle, ready for check_model.py.

Usage:  python ml/scripts/export_candidate.py --candidate LogisticRegressionTuned --id a2-tuned
Output: models/<id>.joblib (the registry is written by check_model.py, not here)
"""

from __future__ import annotations

import argparse
import warnings
from pathlib import Path

import _common  # noqa: F401
import pandas as pd

from _common import log
from run_final_model import CANDIDATES, DATASET, final_features, final_training_set, fit
from spamsentinel_ml.config import MODELS_DIR, ROOT
from spamsentinel_ml.export import build_bundle, save_bundle

DATA_PATH = ROOT / "dataset" / "spamsentinel_final_data.csv"


def main() -> None:
    """Fit the named candidate on the capped training split and write its bundle."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", required=True, choices=CANDIDATES)
    ap.add_argument("--id", required=True, help="version id; the bundle is saved as models/<id>.joblib")
    ap.add_argument("--data", type=Path, default=DATA_PATH)
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    df = pd.read_csv(args.data, dtype={"user_id": str}, index_col="user_id")
    train = final_training_set(df)
    features = final_features(train)
    log(f"fitting {args.candidate} on {len(train)} accounts, {len(features)} features")
    est = fit(args.candidate, train, features)
    path = MODELS_DIR / f"{args.id}.joblib"
    # check_model.py computes the real scores, so the bundle's own metrics stay empty here.
    save_bundle(build_bundle(est, args.candidate, "no_time_minus_n_tweets", features, train, {}, dataset=DATASET), path)
    log(f"saved {path}")


if __name__ == "__main__":
    main()
