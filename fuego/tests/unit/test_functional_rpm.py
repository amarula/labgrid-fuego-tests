# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.rpm logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_rpm import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_rpm_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_rpm_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "tests").is_dir()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) >= len(EXPECTED_CASES)
    assert (DATA_DIR / 'test-manual-1.2.3.noarch.rpm').is_file()


def test_rpm_check_passes_and_detects_failure() -> None:
    results = check_rpm_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match='rpm01=FAIL'):
        check_rpm_output(
            _passing_output().replace(
                " -> rpm01: TEST-PASS",
                " -> rpm01: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\[.*\]"):
        check_rpm_output(missing)
