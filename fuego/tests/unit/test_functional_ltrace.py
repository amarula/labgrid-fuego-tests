# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.ltrace logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_ltrace import (
    DATA_DIR,
    EXPECTED_CASES,
    check_ltrace_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_ltrace_data_assets_present() -> None:
    assert (DATA_DIR / "ltrace_test.sh").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_ltrace_check_passes_and_detects_failure() -> None:
    results = check_ltrace_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="count=FAIL"):
        check_ltrace_output(
            _passing_output().replace("count: TEST-PASS", "count: TEST-FAIL")
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match="missing=\\['time'\\]"):
        check_ltrace_output(missing)
