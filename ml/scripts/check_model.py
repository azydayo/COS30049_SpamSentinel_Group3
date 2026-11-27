"""Promotion check: may a new model version go live?

Runs the same procedure on the candidate and on the active model, so the comparison is like for
like (spec 5.4):
  1. Contract: the bundle carries every key the web app needs.
  2. Held-out: a clone of the bundle's pipeline is fitted on the capped training split of all three
     sources and scored on each source's test split. Needs macro-F1 >= 0.85 on every source.
  3. Leave-one-source-out: a clone is fitted on the capped training split of the other two sources
     and scored on the left-out source in full. Needs a mean macro-F1 no lower than the active
     model's freshly computed mean minus 0.01 (A2's tie margin).
  4. The model-agnostic app smoke test with the candidate set as the active model.
The result (passed or rejected, with reasons and scores) is written to the registry.

Usage:  python ml/scripts/check_model.py models/<file>.joblib --id <version-id> [--skip-app-tests]
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import subprocess
import sys
import tempfile
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import _common  # noqa: F401
import pandas as pd
from sklearn.base import clone

from _common import log
from run_evaluation import SOURCES, metrics
from run_final_model import TARGET, TIE_MARGIN, final_training_set
from run_lodo import cap
from spamsentinel_ml.config import MODELS_DIR, ROOT
from spamsentinel_ml.export import load_bundle
from spamsentinel_ml.registry import (
    SCORE_COLUMNS, ModelVersion, contract_problems, read_registry, upsert_version, write_registry,
)

DATA_PATH = ROOT / "dataset" / "spamsentinel_final_data.csv"
REGISTRY_PATH = MODELS_DIR / "registry.json"
DEFAULT_ACTIVE = "a2-final"


@dataclass
class CheckResult:
    """Outcome of the offline scoring steps: pass flag, reasons for a rejection and the scores."""

    passed: bool
    reasons: list[str] = field(default_factory=list)
    scores: dict = field(default_factory=dict)


def _score(est, test: pd.DataFrame, features: list[str]) -> dict:
    """The five registry metrics of a fitted model on one test set."""
    y = test["label"].to_numpy(dtype=int)
    m = metrics(y, est.predict_proba(test[features])[:, 1])
    return {c: float(m[c]) for c in SCORE_COLUMNS}


def heldout_scores(model, data: pd.DataFrame, features: list[str]) -> dict:
    """Clone fitted on the capped training split of every source, scored on each source's test split."""
    train = final_training_set(data)
    est = clone(model).fit(train[features], train["label"].to_numpy(dtype=int))
    return {s: _score(est, data[(data["source"] == s) & (data["split"] == "test")], features) for s in SOURCES}


def lodo_scores(model, data: pd.DataFrame, features: list[str]) -> dict:
    """Per source: clone fitted on the other two sources' capped training splits, scored on the left-out source in full."""
    out = {}
    for s in SOURCES:
        train = cap(data[(data["source"] != s) & (data["split"] == "train")])
        est = clone(model).fit(train[features], train["label"].to_numpy(dtype=int))
        out[s] = _score(est, data[data["source"] == s], features)
    return out


def score_bundle(bundle: dict, data: pd.DataFrame) -> dict:
    """Both score sets for one bundle, using the bundle's own feature list."""
    return {"heldout": heldout_scores(bundle["model"], data, bundle["features"]),
            "lodo": lodo_scores(bundle["model"], data, bundle["features"])}


def lodo_mean(scores: dict) -> float:
    """Mean macro-F1 over the left-out sources."""
    vals = [v["f1_macro"] for v in scores["lodo"].values()]
    return sum(vals) / len(vals)


def check(candidate_path: Path, active_path: Path, data_path: Path) -> CheckResult:
    """Contract, held-out and leave-one-source-out steps; both models are scored the same way."""
    cand = load_bundle(candidate_path)
    problems = contract_problems(cand)
    if problems:
        return CheckResult(False, problems, {})  # nothing is scored when the bundle cannot be served
    data = pd.read_csv(data_path, dtype={"user_id": str}, index_col="user_id")
    scores = score_bundle(cand, data)
    same = Path(candidate_path).resolve() == Path(active_path).resolve()
    # Comparing a model with itself passes the LODO rule trivially, so its fresh scores are reused.
    active_mean = lodo_mean(scores) if same else lodo_mean(score_bundle(load_bundle(active_path), data))
    reasons = [f"held-out macro-F1 {v['f1_macro']:.3f} on {s} is below {TARGET}"
               for s, v in scores["heldout"].items() if v["f1_macro"] < TARGET]
    mean = lodo_mean(scores)
    if mean < active_mean - TIE_MARGIN:
        reasons.append(f"unseen-source mean macro-F1 {mean:.3f} against {active_mean:.3f} for the active model "
                       f"(needs at least {active_mean - TIE_MARGIN:.3f})")
    return CheckResult(not reasons, reasons, scores)


def run_app_tests(registry: Path, version: ModelVersion) -> tuple[bool, str]:
    """Smoke-test the app with the candidate active, using a temporary copy of the registry."""
    def absolute(v: ModelVersion) -> ModelVersion:
        """Copy of an entry whose file is absolute, so the temporary registry can live elsewhere."""
        return ModelVersion(**{**v.__dict__, "file": str((registry.parent / v.file).resolve())})

    others = [absolute(v) for v in (read_registry(registry) if registry.exists() else []) if v.id != version.id]
    as_passed = ModelVersion(**{**version.__dict__, "status": "passed", "reasons": []})
    with tempfile.TemporaryDirectory() as tmp:
        temp_reg = Path(tmp) / "registry.json"
        write_registry(temp_reg, others + [absolute(as_passed)])
        env = {**os.environ, "REGISTRY_PATH": str(temp_reg), "ACTIVE_MODEL": version.id, "PYTHONNOUSERSITE": "1"}
        proc = subprocess.run([sys.executable, "-m", "pytest", "tests/test_smoke_model.py", "-q"],
                              cwd=ROOT / "backend", env=env, capture_output=True, text=True)
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("candidate", type=Path, help="model bundle, such as models/a2-tuned.joblib")
    ap.add_argument("--id", required=True, help="version id to record in the registry")
    ap.add_argument("--registry", type=Path, default=REGISTRY_PATH)
    ap.add_argument("--data", type=Path, default=DATA_PATH)
    ap.add_argument("--active", help="id of the model to compare with (default ACTIVE_MODEL, else the first passed version)")
    ap.add_argument("--skip-app-tests", action="store_true")
    args = ap.parse_args()
    warnings.filterwarnings("ignore")

    registry = args.registry.resolve()
    versions = read_registry(registry) if registry.exists() else []
    active_id = args.active or os.environ.get("ACTIVE_MODEL") or next((v.id for v in versions if v.status == "passed"), DEFAULT_ACTIVE)
    active = next((v for v in versions if v.id == active_id), None)
    if active is None:
        sys.exit(f"active model '{active_id}' is not in {registry}")

    log(f"checking {args.candidate} as '{args.id}' against active '{active_id}'")
    result = check(args.candidate, registry.parent / active.file, args.data)
    bundle = load_bundle(args.candidate)
    version = ModelVersion(id=args.id, file=Path(args.candidate).resolve().relative_to(registry.parent).as_posix(),
                           model_name=str(bundle.get("model_name", "")), created=next((v.created for v in versions if v.id == args.id), dt.date.today().isoformat()),  # a re-check keeps the date
                           n_features=len(bundle.get("features", [])), status="rejected",
                           reasons=result.reasons, scores=result.scores)
    if not contract_problems(bundle):
        if args.skip_app_tests:
            result.reasons.append("app tests skipped (--skip-app-tests)")
        else:
            ok, output = run_app_tests(registry, version)
            log(f"app smoke test {'passed' if ok else 'FAILED'}")
            if not ok:
                result.passed = False
                tail = output.splitlines()[-1] if output else "no output"
                result.reasons.append(f"app smoke test failed: {tail}")
    version.status = "passed" if result.passed else "rejected"
    version.reasons = result.reasons
    upsert_version(registry, version)
    log(f"{args.id}: {version.status}" + "".join(f"\n  - {r}" for r in result.reasons))
    if result.scores:
        log(f"unseen-source mean macro-F1 {lodo_mean(result.scores):.3f}")


if __name__ == "__main__":
    main()
