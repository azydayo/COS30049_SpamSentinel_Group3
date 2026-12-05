"""The Canvas ZIP for A3 (scripts/build_a3_zip.py): what must be in it and what must never be."""

import subprocess
import zipfile
from pathlib import PurePosixPath

import pytest

from conftest import REPO_ROOT, run_script

REQUIRED = [
    "README.md", ".env.example",
    "backend/app/main.py", "backend/requirements.txt",
    "frontend/package.json", "frontend/src/main.tsx",
    "ml/spamsentinel_ml/__init__.py",
    "models/registry.json", "models/spamsentinel_final.joblib",
    "docs/api.md", "docs/testing.md",
    "scripts/run_tests.py", "requirements-dev.txt",
]
LIMIT_MB = 50  # about 16 MB today; a jump past this means something large slipped in


@pytest.fixture(scope="module")
def members(tmp_path_factory) -> list[str]:
    out = tmp_path_factory.mktemp("zip") / "a3.zip"
    proc = run_script("scripts/build_a3_zip.py", "--out", str(out))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert out.stat().st_size < LIMIT_MB * 1e6, f"{out.stat().st_size / 1e6:.1f} MB"
    with zipfile.ZipFile(out) as z:
        return z.namelist()


@pytest.mark.parametrize("name", REQUIRED)
def test_a3_zip_has_required_file(members, name):
    assert name in members


def _forbidden(name: str) -> bool:
    """Files that must never ship, whatever .gitignore says: secrets, databases, builds and licensed data."""
    path = PurePosixPath(name)
    return (
        path.name == ".env"
        or path.suffix in {".db", ".safetensors", ".pyc"}
        or bool(set(path.parts) & {"node_modules", "dist", ".venv", "__pycache__"})
        or name.startswith(("data/raw/", "data/processed/", "submission/"))
    )


def _ignored(names: list[str]) -> list[str]:
    """The names .gitignore excludes (local settings, databases, test output), whether or not git tracks them."""
    # Bytes, not text: in text mode Windows would send "\r\n" and git would read the "\r" as part of each name.
    proc = subprocess.run(["git", "check-ignore", "--no-index", "--stdin"], cwd=REPO_ROOT,
                          input="\n".join(names).encode(), capture_output=True)
    assert proc.returncode in (0, 1), proc.stderr  # 0: some ignored, 1: none, 128: git error
    return proc.stdout.decode().split()


def test_a3_zip_leaves_out_private_and_local_files(members):
    assert not [n for n in members if _forbidden(n)]


def test_a3_zip_ships_nothing_gitignore_excludes(members):
    assert _ignored(members) == []


def test_forbidden_rules_catch_each_kind():
    # Guards the guards: each of these must be caught, or the tests above prove nothing.
    for name in [".env", "backend/app.db", "frontend/node_modules/x/index.js", "ml/__pycache__/a.pyc",
                 "data/raw/cresci/x.csv", "models/llm_lora/adapter.safetensors"]:
        assert _forbidden(name), name
    assert not _forbidden(".env.example")
    assert _ignored([".env", "backend/app.db", "frontend/test-results/x.txt", "README.md"]) == [
        ".env", "backend/app.db", "frontend/test-results/x.txt"]
