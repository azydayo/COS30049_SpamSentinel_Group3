"""The pipeline scripts the web app depends on, run end to end on a slice of the shipped data package.

Every script writes into tmp_path (see script_runner.py); the session fixture repo_outputs_untouched
in conftest.py fails the run if one ever writes to the real models/, results/ or dataset/ folders.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from script_runner import SCRIPTS, load_script, run_main
from spamsentinel_ml.export import load_bundle, predict
from spamsentinel_ml.registry import ModelVersion, read_registry, write_registry

REPO_ROOT = Path(__file__).resolve().parents[2]
FINAL_BUNDLE = REPO_ROOT / "models" / "spamsentinel_final.joblib"
LABELS = {"likely_spam", "needs_review", "likely_genuine"}


def _cli(*args: str) -> subprocess.CompletedProcess:
    """Run a script the way a person would, from the repo root."""
    env = {**os.environ, "PYTHONNOUSERSITE": "1"}
    return subprocess.run([sys.executable, str(SCRIPTS / args[0]), *args[1:]], cwd=REPO_ROOT, env=env,
                          capture_output=True, text=True)


@pytest.fixture
def accounts_csv(small_accounts, tmp_path) -> Path:
    path = tmp_path / "accounts.csv"
    small_accounts.to_csv(path)
    return path


def test_run_final_model_writes_bundle_and_report(accounts_csv, tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    script = load_script("run_final_model")
    # Fewer tuning draws and bootstrap resamples: this test checks that the pipeline runs and writes
    # a correct bundle, not the scores themselves, and the full settings take several minutes.
    monkeypatch.setattr(script, "N_DRAWS", 2)
    monkeypatch.setattr(sys.modules["run_evaluation"], "N_BOOT", 50)

    run_main(script, ["--data", str(accounts_csv)], monkeypatch, MODELS_DIR=out, RESULTS_DIR=out)

    for name in ("spamsentinel_final.joblib", "sample_accounts.json", "final_model.csv", "final_model.json",
                 "final_model.md"):
        assert (out / name).is_file(), name
    bundle = load_bundle(out / "spamsentinel_final.joblib")
    # The final model must not use the collection artefact or any time-dependent feature (A2 finding).
    assert "n_tweets_collected" not in bundle["features"]
    assert not [f for f in bundle["features"] if f.startswith(tuple(script.TIME_PREFIXES))]
    report = json.loads((out / "final_model.json").read_text(encoding="utf-8"))
    assert report["winner"] in script.CANDIDATES
    assert report["n_features"] == len(bundle["features"])


def test_export_candidate_saves_named_bundle(accounts_csv, small_accounts, tmp_path, monkeypatch):
    script = load_script("export_candidate")
    candidate = script.CANDIDATES[0]

    run_main(script, ["--candidate", candidate, "--id", "test-candidate", "--data", str(accounts_csv)],
             monkeypatch, MODELS_DIR=tmp_path)

    bundle = load_bundle(tmp_path / "test-candidate.joblib")
    assert bundle["model_name"] == candidate
    scores = predict(bundle, small_accounts)["spam_score"]
    assert scores.between(0, 1).all()


def test_check_model_records_the_candidate_in_the_given_registry_only(accounts_csv, tmp_path, monkeypatch):
    # A self-contained registry: the shipped final model as the active version and a copy as the candidate.
    shutil.copy(FINAL_BUNDLE, tmp_path / "active.joblib")
    shutil.copy(FINAL_BUNDLE, tmp_path / "candidate.joblib")
    registry = tmp_path / "registry.json"
    write_registry(registry, [ModelVersion(id="a2-final", file="active.joblib", model_name="LogisticRegression",
                                           created="2026-11-26", n_features=38, status="passed", reasons=[],
                                           scores={})])
    script = load_script("check_model")

    run_main(script, [str(tmp_path / "candidate.joblib"), "--id", "test-candidate", "--registry", str(registry),
                      "--data", str(accounts_csv), "--active", "a2-final", "--skip-app-tests"], monkeypatch)

    versions = {v.id: v for v in read_registry(registry)}
    assert set(versions) == {"a2-final", "test-candidate"}
    recorded = versions["test-candidate"]
    assert recorded.file == "candidate.joblib"
    assert recorded.status in {"passed", "rejected"}
    assert "app tests skipped (--skip-app-tests)" in recorded.reasons
    assert set(recorded.scores) == {"heldout", "lodo"}


def test_predict_account_json():
    bundle = load_bundle(FINAL_BUNDLE)
    account = {f: m["train_median"] for f, m in zip(bundle["features"], bundle["feature_meta"])}
    proc = _cli("predict.py", "--account", json.dumps(account))
    assert proc.returncode == 0, proc.stderr
    assert "spam_score" in proc.stdout
    assert any(label in proc.stdout for label in LABELS)


def test_predict_input_csv_to_output(small_accounts, tmp_path):
    src, dst = tmp_path / "in.csv", tmp_path / "out.csv"
    small_accounts.head(20).reset_index().rename(columns={"user_id": "id"}).to_csv(src, index=False)

    proc = _cli("predict.py", "--input", str(src), "--output", str(dst))

    assert proc.returncode == 0, proc.stderr
    out = pd.read_csv(dst)
    assert len(out) == 20
    assert out["spam_score"].between(0, 1).all()
    assert set(out["label"]) <= LABELS
    assert list(out["id"]) == list(small_accounts.head(20).index)  # identifiers kept for joining back


def test_predict_samples():
    proc = _cli("predict.py", "--samples")
    assert proc.returncode == 0, proc.stderr
    assert "true_label" in proc.stdout


def test_predict_list_features():
    proc = _cli("predict.py", "--list-features")
    assert proc.returncode == 0, proc.stderr
    names = [line.split()[0] for line in proc.stdout.splitlines() if line.strip()]
    assert names == load_bundle(FINAL_BUNDLE)["features"]


def test_predict_rejects_an_account_that_is_not_json():
    proc = _cli("predict.py", "--account", "{not json")
    assert proc.returncode != 0
    assert "JSON" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_predict_needs_an_input():
    proc = _cli("predict.py")
    assert proc.returncode != 0
    assert "supply --input, --account or --samples" in proc.stderr


def test_build_data_package_hides_real_ids(small_accounts, tmp_path, monkeypatch):
    processed, out = tmp_path / "processed", tmp_path / "dataset"
    processed.mkdir()
    pooled = small_accounts.copy()
    # Stand-ins for real Twitter IDs (long numbers) and a text column, which must never reach the package.
    pooled.index = pd.Index([str(10**11 + i) for i in range(len(pooled))], name="user_id")
    pooled["bio_text"] = "some private bio"
    pooled.to_csv(processed / "pooled_content.csv")
    (processed / "LICENSE_DISCLAIMER.txt").write_text("Academic use only.", encoding="utf-8")
    script = load_script("build_data_package")

    run_main(script, [], monkeypatch, PROCESSED_DIR=processed, OUT=out)

    data_path = out / "spamsentinel_final_data.csv"
    text = data_path.read_text(encoding="utf-8")
    assert not [i for i in pooled.index if i in text]
    data = pd.read_csv(data_path, index_col="user_id")
    assert data.index[0] == "a000001" and len(data) == len(pooled)
    assert "bio_text" not in data.columns
    features = [c for c in data.columns if c not in script.KEY_COLUMNS]
    assert data[features].select_dtypes(exclude="number").empty
    for name in ("data_dictionary.csv", "README.md", "LICENSE_DISCLAIMER.txt"):
        assert (out / name).is_file(), name
    assert "Academic use only." in (out / "LICENSE_DISCLAIMER.txt").read_text(encoding="utf-8")


@pytest.mark.skipif(not (REPO_ROOT / "data" / "processed" / "train.csv").exists(),
                    reason="needs data/processed/ from the licensed raw data (not shipped)")
def test_export_model_quick_run(tmp_path, monkeypatch):
    script = load_script("export_model")
    run_main(script, ["--quick"], monkeypatch, MODELS_DIR=tmp_path, RESULTS_DIR=tmp_path)
    assert list(tmp_path.glob("*.joblib"))


@pytest.mark.parametrize("name", ["train_llm_qlora", "train_text_encoder", "run_llm_lodo", "adversarial_rewrite"])
def test_gpu_scripts_parse_arguments(name):
    if importlib.util.find_spec("torch") is None:
        pytest.skip("torch not installed (optional LLM extension, requirements-llm.txt)")
    proc = _cli(f"{name}.py", "--help")
    assert proc.returncode == 0, proc.stderr
    assert "usage" in proc.stdout.lower()


def test_predict_rejects_json_that_is_not_one_object():
    proc = _cli("predict.py", "--account", "[1, 2]")
    assert proc.returncode != 0
    assert "one JSON object" in proc.stderr
    assert "Traceback" not in proc.stderr
