"""The A2 package builder (ml/scripts/build_submission.py), kept working inside the A3 repo."""

import zipfile

import pytest

from conftest import run_script


@pytest.mark.parametrize("variant", [[], ["--github"]], ids=["canvas", "github"])
def test_a2_package_builds_without_licensed_data(variant, tmp_path):
    out = tmp_path / "a2.zip"
    proc = run_script("ml/scripts/build_submission.py", *variant, "--out", str(out))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    with zipfile.ZipFile(out) as z:
        infos = z.infolist()
    names = [i.filename for i in infos]
    assert names, "empty package"
    assert not [n for n in names if n.startswith("data/raw/")]
    assert not [n for n in names if n.startswith("data/processed/") and n.endswith((".parquet", ".csv"))
                and not n.endswith("data_dictionary.csv")]
    if variant:
        # GitHub refuses files over 100 MB.
        assert not [i.filename for i in infos if i.file_size > 100e6]


# The ZIP test above cannot meet licensed files in this repo (data/ is not shipped), so the rule that keeps
# them out is also tested directly, with the names it must refuse on the machine that has the data.
LICENSED = ["data/raw/cresci-2017/genuine_accounts.csv", "data/processed/train.csv",
            "data/processed/pooled_content.csv", "data/processed/pooled_content.parquet",
            "results/llm_lodo/pooled_text/scores.csv", "results/adversarial_rewrites.jsonl"]


@pytest.fixture(scope="module")
def builder():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ml" / "scripts"))
    import build_submission
    return build_submission


@pytest.mark.parametrize("variant", ["CANVAS", "GITHUB"])
@pytest.mark.parametrize("name", LICENSED)
def test_licensed_and_id_holding_files_are_never_kept(builder, variant, name):
    assert not builder.keep(name, getattr(builder, variant))


@pytest.mark.parametrize("variant", ["CANVAS", "GITHUB"])
def test_the_data_package_and_final_model_are_kept(builder, variant):
    rules = getattr(builder, variant)
    for name in ["dataset/spamsentinel_final_data.csv", "models/spamsentinel_final.joblib", "README.md"]:
        assert builder.keep(name, rules), name
