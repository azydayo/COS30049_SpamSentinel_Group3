"""Registry library tests: the final bundle meets the contract and registry files round-trip."""

from pathlib import Path

from spamsentinel_ml.export import load_bundle
from spamsentinel_ml.registry import (
    ModelVersion, contract_problems, read_registry, scores_from_final_model_csv, upsert_version, write_registry,
)

ROOT = Path(__file__).resolve().parents[2]


def test_final_bundle_meets_contract():
    """The shipped A2 bundle has every key the web app needs."""
    assert contract_problems(load_bundle(ROOT / "models" / "spamsentinel_final.joblib")) == []


def test_contract_problems_names_missing_keys():
    assert contract_problems({"model": 1}) != []


def test_registry_round_trip_and_upsert(tmp_path):
    p = tmp_path / "registry.json"
    v = ModelVersion(id="x", file="x.joblib", model_name="M", created="2026-01-01", n_features=3,
                     status="passed", reasons=[], scores={})
    write_registry(p, [v])
    assert read_registry(p) == [v]
    upsert_version(p, ModelVersion(**{**v.__dict__, "status": "rejected", "reasons": ["bad"]}))
    upsert_version(p, ModelVersion(**{**v.__dict__, "id": "y"}))
    got = read_registry(p)
    assert [g.id for g in got] == ["x", "y"] and got[0].status == "rejected"


def test_scores_from_final_model_csv():
    s = scores_from_final_model_csv(ROOT / "results" / "final_model.csv", "LogisticRegression")
    assert set(s) == {"heldout", "lodo"}
    assert set(s["heldout"]["cresci"]) == {"accuracy", "tpr", "tnr", "f1_macro", "roc_auc"}
