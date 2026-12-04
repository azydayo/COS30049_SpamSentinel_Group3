"""The guard on submission/ must already be watching when module-scoped fixtures build a ZIP."""

import pytest

import conftest


@pytest.fixture(scope="module")
def guard_active_at_module_setup() -> bool:
    # Stands in for test_build_a3_zip.py's module-scoped build, which runs before function-scoped fixtures.
    return conftest.GUARD["active"]


def test_guard_is_active_before_module_scoped_builds(guard_active_at_module_setup):
    assert guard_active_at_module_setup
