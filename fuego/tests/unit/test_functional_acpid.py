# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.acpid logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_acpid import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_acpid_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_acpid_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "fuego_board_function_lib.sh").is_file()
    assert (DATA_DIR / "data" / "testhkey").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_acpid_check_passes_and_detects_failure() -> None:
    results = check_acpid_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="reload=FAIL"):
        check_acpid_output(
            _passing_output().replace(
                " -> reload: TEST-PASS",
                " -> reload: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\['socketfile'\]"):
        check_acpid_output(missing)
