# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.file logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_file import (
    DATA_DIR,
    EXPECTED_CASES,
    check_file_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_file_data_assets_present() -> None:
    assert (DATA_DIR / "file_test.sh").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_file_check_passes_and_detects_failure() -> None:
    results = check_file_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="help=FAIL"):
        check_file_output(
            _passing_output().replace("help: TEST-PASS", "help: TEST-FAIL")
        )
    with pytest.raises(
        AssertionError,
        match="missing=\\['detect_bash_file_type'\\]",
    ):
        check_file_output(" -> help: TEST-PASS\n")
