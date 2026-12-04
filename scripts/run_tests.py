"""Run every test area in turn and print one table: back end, ML, packaging, front end, browser.

Usage, from the repo root with the Python that has the requirements installed (see README, Testing):
  python scripts/run_tests.py                  every area
  python scripts/run_tests.py --coverage       also measure code coverage (back end, ML, front end)
  python scripts/run_tests.py --skip-e2e       leave out the browser tests (no Chromium needed)
  python scripts/run_tests.py --summary FILE   also write the table as Markdown (used in the report)

Each tool writes a machine-readable report to a temporary folder (JUnit XML for pytest, JSON for Vitest and
Playwright), and the counts come from those, not from console text. A failing area does not stop the
others; the exit code is 1 if any area failed.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
Counts = tuple[int, int, int]  # passed, failed, skipped


@dataclass
class AreaResult:
    """What one area's run produced."""

    name: str
    passed: int
    failed: int
    skipped: int
    seconds: float
    coverage: float | None  # percent of lines run by the tests, when measured
    exited_ok: bool  # the tool exited with code 0 and wrote its report

    @property
    def ok(self) -> bool:
        return self.exited_ok and self.failed == 0


@dataclass
class Area:
    """How to run one area and where its reports land."""

    name: str
    command: list[str]
    cwd: Path
    report: Path
    parse: Callable[[str], Counts]
    coverage_file: Path | None = None
    read_coverage: Callable[[Path], float] | None = None
    env: dict[str, str] = field(default_factory=dict)
    unset: tuple[str, ...] = ()  # variables removed from the inherited environment


# ---- Reading each tool's report -------------------------------------------------------------

def parse_junit(text: str) -> Counts:
    """pytest's --junitxml report. Errors (a crash in setup) count as failures."""
    root = ET.fromstring(text)
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    tests = failed = skipped = 0
    for s in suites:
        tests += int(s.get("tests", 0))
        failed += int(s.get("failures", 0)) + int(s.get("errors", 0))
        skipped += int(s.get("skipped", 0))
    return tests - failed - skipped, failed, skipped


def parse_vitest(text: str) -> Counts:
    """Vitest's JSON reporter (Jest-compatible fields)."""
    r = json.loads(text)
    return r["numPassedTests"], r["numFailedTests"], r.get("numPendingTests", 0) + r.get("numTodoTests", 0)


def parse_playwright(text: str) -> Counts:
    """Playwright's JSON reporter. A flaky test failed once and then passed on retry: it counts as passed."""
    s = json.loads(text)["stats"]
    return s["expected"] + s.get("flaky", 0), s["unexpected"], s["skipped"]


def pytest_coverage(path: Path) -> float:
    return json.loads(path.read_text(encoding="utf-8"))["totals"]["percent_covered"]


def vitest_coverage(path: Path) -> float:
    return json.loads(path.read_text(encoding="utf-8"))["total"]["lines"]["pct"]


# ---- The verdict and the table --------------------------------------------------------------

def exit_code(results: list[AreaResult]) -> int:
    return 0 if all(r.ok for r in results) else 1


def markdown_table(results: list[AreaResult], with_coverage: bool) -> str:
    head = ["Area", "Passed", "Failed", "Skipped", "Time"] + (["Coverage"] if with_coverage else []) + ["Result"]
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join(" --- " for _ in head) + "|"]
    for r in results:
        cells = [r.name, str(r.passed), str(r.failed), str(r.skipped), f"{r.seconds:.1f} s"]
        if with_coverage:
            cells.append(f"{r.coverage:.1f}%" if r.coverage is not None else "n/a")
        cells.append("pass" if r.ok else "FAIL")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


# ---- Running ---------------------------------------------------------------------------------

def areas(tmp: Path, coverage: bool, skip_e2e: bool) -> list[Area]:
    py = sys.executable
    npx = shutil.which("npx") or "npx"  # on Windows this finds npx.cmd

    def pytest_area(name: str, cwd: Path, target: str, cov: list[str], slug: str) -> Area:
        cmd = [py, "-m", "pytest", target, "-q", "-p", "no:cacheprovider", f"--junitxml={tmp / f'{slug}.xml'}"]
        if coverage and cov:
            cmd += [f"--cov={c}" for c in cov]
            cmd += [f"--cov-report=json:{tmp / f'{slug}-cov.json'}", f"--cov-report=html:{ROOT / 'htmlcov' / slug}"]
        return Area(name, cmd, cwd, tmp / f"{slug}.xml", parse_junit,
                    coverage_file=tmp / f"{slug}-cov.json" if coverage and cov else None,
                    read_coverage=pytest_coverage,
                    # Keeps coverage's data file out of the working tree.
                    env={"COVERAGE_FILE": str(tmp / f".coverage-{slug}")})

    out = [
        pytest_area("Back end", ROOT / "backend", "tests", ["app"], "backend"),
        pytest_area("ML", ROOT, "ml/tests", ["ml/spamsentinel_ml", "ml/scripts"], "ml"),
        # The packaging tests run the builders in a subprocess, so line coverage would not see them.
        pytest_area("Packaging", ROOT, "scripts/tests", [], "packaging"),
    ]
    vitest = [npx, "vitest", "run", "--reporter=default", "--reporter=json", f"--outputFile.json={tmp / 'vitest.json'}"]
    if coverage:
        vitest.append("--coverage")
    out.append(Area("Front end", vitest, ROOT / "frontend", tmp / "vitest.json", parse_vitest,
                    coverage_file=ROOT / "frontend" / "coverage" / "coverage-summary.json" if coverage else None,
                    read_coverage=vitest_coverage))
    if not skip_e2e:
        report = tmp / "playwright.json"
        out.append(Area("Browser", [npx, "playwright", "test", "--reporter=list,json"], ROOT / "frontend", report,
                        parse_playwright,
                        # Playwright starts the back end with the same Python as this script.
                        env={"E2E_PYTHON": py, "PLAYWRIGHT_JSON_OUTPUT_FILE": str(report),
                             "PLAYWRIGHT_JSON_OUTPUT_NAME": str(report)},
                        # A BASE_URL left in the shell after checking the live site would point the tests
                        # there; this run is always against the local servers Playwright starts itself.
                        unset=("BASE_URL",)))
    return out


def area_env(area: Area) -> dict[str, str]:
    """The environment an area runs with: this one, minus area.unset, plus PYTHONNOUSERSITE and area.env."""
    env = {k: v for k, v in os.environ.items() if k not in area.unset}
    return {**env, "PYTHONNOUSERSITE": "1", **area.env}


def run_area(area: Area) -> AreaResult:
    """Run one area with its output shown live, then read its report."""
    print(f"\n=== {area.name}: {' '.join(Path(area.command[0]).name if i == 0 else a for i, a in enumerate(area.command))}",
          flush=True)
    start = time.perf_counter()
    try:
        code = subprocess.run(area.command, cwd=area.cwd, env=area_env(area)).returncode
    except FileNotFoundError as err:  # e.g. Node is not installed
        print(f"could not start {area.command[0]}: {err}", flush=True)
        code = 127
    seconds = time.perf_counter() - start
    if not area.report.exists():
        return AreaResult(area.name, 0, 0, 0, seconds, None, exited_ok=False)
    passed, failed, skipped = area.parse(area.report.read_text(encoding="utf-8"))
    cov = None
    if area.coverage_file and area.read_coverage and area.coverage_file.exists():
        cov = area.read_coverage(area.coverage_file)
    return AreaResult(area.name, passed, failed, skipped, seconds, cov, exited_ok=code == 0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run every SpamSentinel test area and print one table.")
    ap.add_argument("--coverage", action="store_true", help="also measure code coverage (back end, ML, front end)")
    ap.add_argument("--skip-e2e", action="store_true", help="leave out the browser tests")
    ap.add_argument("--summary", type=Path, help="also write the table as Markdown to this file")
    args = ap.parse_args(argv)

    # A report file still held open (Windows) must not stop the table from printing.
    with tempfile.TemporaryDirectory(prefix="spamsentinel-tests-", ignore_cleanup_errors=True) as tmp:
        results = [run_area(a) for a in areas(Path(tmp), args.coverage, args.skip_e2e)]

    table = markdown_table(results, with_coverage=args.coverage)
    total = sum(r.passed for r in results), sum(r.failed for r in results), sum(r.skipped for r in results)
    print("\n" + table + f"\nTotal: {total[0]} passed, {total[1]} failed, {total[2]} skipped.", flush=True)
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(table, encoding="utf-8")
    return exit_code(results)


if __name__ == "__main__":
    sys.exit(main())
