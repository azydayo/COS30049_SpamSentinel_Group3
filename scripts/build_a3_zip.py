"""Build the A3 submission ZIP: submission/COS30049_Group03_SpamSentinel_A3.zip.

The file list comes from git (`git ls-files`, tracked files only), so untracked files such as
node_modules, dist, app.db, .env and the .venv never ship. .gitignore does not protect a file that is
already tracked: such a file is listed, and its current working-tree contents ship as they are (uncommitted
edits included). An allow-list of top-level folders and a deny-list of patterns therefore also keep the
A2 report, the admin documents, databases, logs and screenshots over the size limit out.

Usage (from anywhere):  python scripts/build_a3_zip.py [--out PATH]
`--out` writes the ZIP somewhere else (the packaging tests use a temporary folder).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "submission" / "COS30049_Group03_SpamSentinel_A3.zip"

# Top-level folders and files that belong in the package.
INCLUDE_DIRS = ("frontend/", "backend/", "ml/", "models/", "dataset/", "docs/", "scripts/")
INCLUDE_FILES = ("README.md", ".env.example", "environment.yml", "requirements.txt", "requirements-llm.txt",
                 "requirements-dev.txt")

# Never packaged, even when tracked.
EXCLUDE_PREFIXES = (
    "frontend/node_modules/", "frontend/dist/",
)
EXCLUDE_PARTS = ("__pycache__", ".pytest_cache", "node_modules", ".venv")
EXCLUDE_NAMES = ("app.db", ".env")
EXCLUDE_SUFFIXES = (".safetensors", ".pyc", ".db", ".log")

SCREENSHOT_DIR = "docs/screenshots/"
SCREENSHOT_LIMIT = 5 * 1024 * 1024  # screenshots are left out when together they exceed this


def candidate_files() -> list[str]:
    """Git-tracked files only (untracked files can never ship), as repo-relative POSIX paths."""
    out = subprocess.run(["git", "ls-files", "-z", "--cached"], cwd=ROOT,
                         check=True, capture_output=True).stdout.decode("utf-8")
    return sorted({p for p in out.split("\0") if p and (ROOT / p).is_file()})


def wanted(path: str) -> bool:
    """True when the file belongs in the package."""
    if not (path in INCLUDE_FILES or path.startswith(INCLUDE_DIRS)):
        return False
    if path.startswith(EXCLUDE_PREFIXES):
        return False
    parts = path.split("/")
    if any(p in EXCLUDE_PARTS for p in parts) or parts[-1] in EXCLUDE_NAMES or path.endswith(EXCLUDE_SUFFIXES):
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the A3 Canvas ZIP.")
    ap.add_argument("--out", type=Path, default=OUT, help=f"where to write the ZIP (default {OUT.relative_to(ROOT)})")
    out = ap.parse_args(argv).out.resolve()

    files = [p for p in candidate_files() if wanted(p)]
    shots = [p for p in files if p.startswith(SCREENSHOT_DIR)]
    shot_bytes = sum((ROOT / p).stat().st_size for p in shots)
    if shot_bytes > SCREENSHOT_LIMIT:
        files = [p for p in files if p not in shots]
        print(f"Screenshots total {shot_bytes / 1e6:.1f} MB (over 5 MB): left out.")
    else:
        print(f"Screenshots total {shot_bytes / 1e6:.1f} MB: kept.")

    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            z.write(ROOT / p, p)

    # Self-check: nothing forbidden got in.
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
    bad = [n for n in names if not wanted(n)]
    if bad:
        print("Forbidden files in the ZIP:", bad[:10])
        return 1
    top: dict[str, int] = {}
    for n in names:
        key = n.split("/")[0] + ("/" if "/" in n else "")
        top[key] = top.get(key, 0) + 1
    shown = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    print(f"Wrote {shown}: {len(names)} files, {out.stat().st_size / 1e6:.1f} MB")
    for k, v in sorted(top.items()):
        print(f"  {k:<16}{v:>5} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
