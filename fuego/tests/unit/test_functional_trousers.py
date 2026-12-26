# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.trousers logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_trousers import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_trousers_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_trousers_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "fuego_board_function_lib.sh").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_trousers_check_passes_and_detects_failure() -> None:
    results = check_trousers_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="start=FAIL"):
        check_trousers_output(
            _passing_output().replace(
                " -> start: TEST-PASS",
                " -> start: TEST-FAIL",
            )
        )
    with pytest.raises(AssertionError, match=r"missing=\['start'\]"):
        check_trousers_output(" -> help: TEST-PASS")
