# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.pam logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_pam import (
    DATA_DIR,
    EXPECTED_CASES,
    check_pam_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_pam_data_assets_present() -> None:
    assert (DATA_DIR / "pam_test.sh").is_file()
    assert (DATA_DIR / "tests" / "pam_timestamp_check.sh").is_file()


def test_pam_check_passes_and_detects_failure() -> None:
    results = check_pam_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(
        AssertionError,
        match="pam_timestamp_check=FAIL",
    ):
        check_pam_output(
            _passing_output().replace("TEST-PASS", "TEST-FAIL")
        )
    with pytest.raises(AssertionError, match="missing=\\['pam_timestamp_check'\\]"):
        check_pam_output("")
