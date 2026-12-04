"""Build a ZIP of the project: the Canvas submission, or a fuller copy for a GitHub repository.

Both are built from rules, so a new file cannot slip in by accident.

Canvas (default): code, README, processed data, results and final models. Left out on purpose:
  data/                          raw data is not ours to share, and data/processed holds real account IDs
  results/llm_lodo/              per-account scores keyed by real account IDs
  results/adversarial_rewrites.jsonl   rewritten tweets, and real account IDs
  results/logs/                  run logs, which add nothing to the results
  models/*_checkpoint/           resume state for interrupted LLM training, not needed to use a model

GitHub (--github): everything the Canvas ZIP has, plus the report and plan sources, run logs, data
reports and LLM training records. Left out on purpose:
  data/raw, data/processed CSVs  licensed data, and real account IDs
  results/llm_lodo/*/*.csv, results/adversarial_rewrites.jsonl   real account IDs and tweets
  model weights over 50 MB       GitHub refuses files over 100 MB and warns above 50 MB
  contribution form, meeting minutes, assignment brief   team admin and unit material, not project work

Usage:  python ml/scripts/build_submission.py [--github] [--out PATH]
Output: submission/COS30049_Group03_SpamSentinel_A2.zip, or submission/SpamSentinel_github.zip
"""

from __future__ import annotations

import argparse
import subprocess
import zipfile
from pathlib import Path

import _common  # noqa: F401

from _common import log
from spamsentinel_ml.config import MODELS_DIR, ROOT

ROOT_FILES = {"README.md", "environment.yml", "requirements.txt", "requirements-llm.txt"}
# Already compressed, or close to it, so deflating them costs minutes and saves almost nothing.
STORED = {".safetensors", ".joblib", ".png", ".pdf"}

CANVAS = {
    "out": "COS30049_Group03_SpamSentinel_A2.zip",
    "files": ROOT_FILES,
    "folders": ("ml/", "dataset/", "results/", "models/"),
    "excluded": ("results/llm_lodo/", "results/logs/", "results/adversarial_rewrites.jsonl"),
    "max_mb": None,
}
GITHUB = {
    "out": "SpamSentinel_github.zip",
    "files": ROOT_FILES | {".gitignore"},
    "folders": ("ml/", "dataset/", "results/", "models/", "ReportA2/", "Plan/",
                # Counts and the data dictionary only: these files hold no account IDs.
                "data/processed/cleaning_report.json", "data/processed/pooled_report.json",
                "data/processed/text_report.json", "data/processed/data_dictionary.csv",
                "data/processed/LICENSE_DISCLAIMER.txt"),
    "excluded": ("results/adversarial_rewrites.jsonl", "ReportA2/Instruction.txt",
                 "Plan/Group Assessment Contribution Form - Group 03.docx", "Plan/Meeting Minutes - Group 03.docx"),
    "max_mb": 50,
}
# Added to the GitHub copy's .gitignore, so a teammate who rebuilds the data cannot commit real IDs.
GITHUB_IGNORE = """
# Added for the GitHub copy: these hold real account IDs or are too large for GitHub
data/processed/*.csv
!data/processed/data_dictionary.csv
results/llm_lodo/*/*.csv
models/*_checkpoint/
models/**/*.safetensors
"""


def github_gitignore(text: str) -> str:
    """The local file ignores whole LLM model folders; the GitHub copy keeps their small files."""
    lines = [x for x in text.splitlines() if not x.startswith("models/")]
    return "\n".join(lines).rstrip("\n") + "\n" + GITHUB_IGNORE


def tracked_files() -> set[str]:
    """Tracked and new files; anything .gitignore covers, such as __pycache__, stays out."""
    out = subprocess.run(["git", "ls-files", "-c", "-o", "--exclude-standard"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    return set(out.splitlines())


def model_files() -> set[str]:
    """The LLM and encoder folders are gitignored for their size, so they are added here."""
    found = set()
    for folder in MODELS_DIR.iterdir():
        if folder.is_dir() and not folder.name.endswith("_checkpoint"):
            found |= {f.relative_to(ROOT).as_posix() for f in folder.rglob("*") if f.is_file()}
    return found


def keep(name: str, rules: dict) -> bool:
    if name.startswith(rules["excluded"]):
        return False
    # Per-account LLM scores carry real IDs; the training records beside them do not.
    if name.startswith("results/llm_lodo/") and name.endswith(".csv"):
        return False
    return name in rules["files"] or name.startswith(rules["folders"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--github", action="store_true", help="the fuller copy for a GitHub repository")
    ap.add_argument("--out", type=Path, help="where to write the ZIP (default: submission/, named by variant)")
    args = ap.parse_args()
    rules = GITHUB if args.github else CANVAS
    out = args.out or ROOT / "submission" / rules["out"]

    names, too_big = [], []
    for name in sorted(tracked_files() | model_files()):
        path = ROOT / name
        if not path.is_file() or not keep(name, rules):
            continue
        if rules["max_mb"] and path.stat().st_size > rules["max_mb"] * 1e6:
            too_big.append(name)
            continue
        names.append(name)

    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", allowZip64=True) as zf:
        for name in names:
            path = ROOT / name
            method = zipfile.ZIP_STORED if path.suffix in STORED else zipfile.ZIP_DEFLATED
            if args.github and name == ".gitignore":
                zf.writestr(name, github_gitignore(path.read_text(encoding="utf-8")), compress_type=method)
            else:
                zf.write(path, name, compress_type=method)
    for name in too_big:
        log(f"left out, over {rules['max_mb']} MB: {name}")
    log(f"wrote {out} with {len(names)} files, {out.stat().st_size / 1e6:,.1f} MB")


if __name__ == "__main__":
    main()
