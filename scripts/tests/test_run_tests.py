"""The one-command test runner (scripts/run_tests.py): reading each tool's report and the final verdict."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run_tests import (AreaResult, exit_code, markdown_table, parse_junit,  # noqa: E402
                       parse_playwright, parse_vitest)

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" errors="1" failures="1" skipped="1" tests="5" time="1.0">
<testcase classname="t" name="a"/></testsuite></testsuites>"""


def test_summary_counts_from_junit():
    assert parse_junit(JUNIT) == (2, 2, 1)  # 5 tests: 1 failure + 1 error count as failed, 1 skipped


def test_junit_counts_add_up_across_suites():
    two = JUNIT.replace("</testsuites>", '<testsuite errors="0" failures="0" skipped="0" tests="3"/></testsuites>')
    assert parse_junit(two) == (5, 2, 1)


def test_vitest_json_counts():
    report = {"numPassedTests": 101, "numFailedTests": 0, "numPendingTests": 2, "numTodoTests": 1}
    assert parse_vitest(json.dumps(report)) == (101, 0, 3)


def test_playwright_json_counts_flaky_as_passed():
    report = {"stats": {"expected": 17, "unexpected": 1, "skipped": 2, "flaky": 1}}
    assert parse_playwright(json.dumps(report)) == (18, 1, 2)


def _result(name: str, failed: int = 0, ok: bool = True, coverage: float | None = None) -> AreaResult:
    return AreaResult(name=name, passed=10, failed=failed, skipped=1, seconds=2.5, coverage=coverage, exited_ok=ok)


def test_exit_code_is_zero_only_when_every_area_passes():
    assert exit_code([_result("Back end"), _result("ML")]) == 0


def test_exit_code_is_one_when_any_area_fails():
    assert exit_code([_result("Back end"), _result("ML", failed=1)]) == 1


def test_a_crashed_area_fails_even_with_no_failed_tests():
    # A command that exits non-zero before running anything (missing tool, collection error) is a failure.
    assert exit_code([_result("Browser", ok=False)]) == 1


def test_markdown_summary_has_one_row_per_area():
    table = markdown_table([_result("Back end", coverage=91.24), _result("ML", failed=2)], with_coverage=True)
    lines = table.strip().splitlines()
    assert lines[0].startswith("| Area |") and "Coverage" in lines[0]
    assert len(lines) == 2 + 2  # header, divider, two areas
    assert "| Back end | 10 | 0 | 1 | 2.5 s | 91.2% | pass |" in table
    assert "| ML | 10 | 2 | 1 | 2.5 s | n/a | FAIL |" in table


def test_markdown_summary_leaves_out_coverage_when_not_measured():
    assert "Coverage" not in markdown_table([_result("Back end")], with_coverage=False)


def test_skip_e2e_leaves_out_the_browser_area(tmp_path):
    from run_tests import areas
    assert [a.name for a in areas(tmp_path, coverage=False, skip_e2e=True)] == ["Back end", "ML", "Packaging", "Front end"]


def test_browser_area_always_runs_against_its_own_local_servers(tmp_path, monkeypatch):
    # A BASE_URL left in the shell from checking the live site must not send the full suite there.
    from run_tests import area_env, areas
    monkeypatch.setenv("BASE_URL", "https://live.example")
    browser = next(a for a in areas(tmp_path, coverage=False, skip_e2e=False) if a.name == "Browser")
    env = area_env(browser)
    assert "BASE_URL" not in env
    assert env["E2E_PYTHON"] == sys.executable
    assert env["PYTHONNOUSERSITE"] == "1"


def test_coverage_flag_adds_coverage_to_pytest_areas(tmp_path):
    from run_tests import areas
    backend = areas(tmp_path, coverage=True, skip_e2e=True)[0]
    assert "--cov=app" in backend.command and backend.coverage_file is not None
