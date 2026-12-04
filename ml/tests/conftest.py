import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET = REPO_ROOT / "dataset" / "spamsentinel_final_data.csv"


@pytest.fixture(scope="session")
def _small_accounts_cached() -> pd.DataFrame:
    """Read the shipped data package once: up to 200 accounts per source, class and split.

    The package (dataset/) is the cleaned, ID-free subset that ships with the repo, so these tests
    never need the licensed raw data. 200 per cell is the smallest slice the final-model script
    accepts (it times 1,000 held-out accounts and samples 300 per source).
    """
    df = pd.read_csv(DATASET, dtype={"user_id": str}, index_col="user_id")
    # Shuffle once, then keep the first 200 of each cell: a seeded random sample that keeps every column.
    return df.sample(frac=1, random_state=42).groupby(["source", "label", "split"]).head(200).sort_index()


def _fingerprint() -> dict[str, tuple[int, int]]:
    """Size and modification time of every file the pipeline publishes."""
    out = {}
    for folder in ("models", "results", "dataset"):
        for p in (REPO_ROOT / folder).rglob("*"):
            if p.is_file():
                st = p.stat()
                out[p.relative_to(REPO_ROOT).as_posix()] = (st.st_size, st.st_mtime_ns)
    return out


@pytest.fixture(scope="session", autouse=True)
def repo_outputs_untouched():
    """Fail the run if any test wrote to models/, results/ or dataset/ instead of a temporary folder."""
    before = _fingerprint()
    yield
    after = _fingerprint()
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    assert not changed, f"tests changed shipped files: {changed}"


@pytest.fixture
def small_accounts(_small_accounts_cached) -> pd.DataFrame:
    # A fresh copy per test, so one test editing the frame cannot change what the next one sees.
    return _small_accounts_cached.copy()
