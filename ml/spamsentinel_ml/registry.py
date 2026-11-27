"""Model registry file: which model versions exist and whether each passed the checks."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

# Keys a bundle must carry for the web app to run it.
REQUIRED_KEYS = ("model", "features", "feature_meta", "reference", "review_band", "threshold", "metrics", "model_name")
SCORE_COLUMNS = ("accuracy", "tpr", "tnr", "f1_macro", "roc_auc")


@dataclass
class ModelVersion:
    """One registry entry; file is relative to the registry file's folder."""

    id: str
    file: str
    model_name: str
    created: str  # ISO date
    n_features: int
    status: Literal["passed", "rejected"]
    reasons: list[str] = field(default_factory=list)
    scores: dict = field(default_factory=dict)


def read_registry(path: Path) -> list[ModelVersion]:
    """Load every version from the registry JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [ModelVersion(**v) for v in data["versions"]]


def write_registry(path: Path, versions: list[ModelVersion]) -> None:
    """Save the versions, replacing the file."""
    Path(path).write_text(json.dumps({"versions": [asdict(v) for v in versions]}, indent=2) + "\n", encoding="utf-8")


def upsert_version(path: Path, version: ModelVersion) -> None:
    """Add a version, or replace the one with the same id (creating the file if needed)."""
    versions = read_registry(path) if Path(path).exists() else []
    for i, v in enumerate(versions):
        if v.id == version.id:
            versions[i] = version  # replace in place, keeping order
            break
    else:
        versions.append(version)
    write_registry(path, versions)


def contract_problems(bundle: dict) -> list[str]:
    """Names of required keys the bundle lacks (empty list means it meets the contract)."""
    return [f"missing key: {k}" for k in REQUIRED_KEYS if k not in bundle]


def scores_from_final_model_csv(csv_path: Path, candidate: str) -> dict:
    """Pick one candidate's rows: {"heldout"|"lodo": {source: {accuracy, tpr, tnr, f1_macro, roc_auc}}}."""
    out: dict = {"heldout": {}, "lodo": {}}
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["candidate"] != candidate or row["experiment"] not in out:
                continue
            out[row["experiment"]][row["tested_on"]] = {c: float(row[c]) for c in SCORE_COLUMNS}
    return out
