"""Shared helpers for the packaging and test-runner tests."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SUBMISSION = REPO_ROOT / "submission"


def run_script(*args: str) -> subprocess.CompletedProcess:
    """Run a repo script from the repo root, as the README tells people to."""
    env = {**os.environ, "PYTHONNOUSERSITE": "1"}
    return subprocess.run([sys.executable, *args], cwd=REPO_ROOT, env=env, capture_output=True, text=True)


def _listing() -> dict[str, tuple[int, int]]:
    if not SUBMISSION.exists():
        return {}
    return {p.relative_to(SUBMISSION).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in SUBMISSION.rglob("*") if p.is_file()}


GUARD = {"active": False}


@pytest.fixture(scope="session", autouse=True)
def submission_folder_untouched():
    """Packaging tests build into tmp_path only; the real submission/ folder must not change.

    Session-wide, so it is already watching when a module-scoped fixture builds a ZIP.
    """
    before = _listing()
    GUARD["active"] = True
    yield
    GUARD["active"] = False
    assert _listing() == before, "a test wrote to submission/"
