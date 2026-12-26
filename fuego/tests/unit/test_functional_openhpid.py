# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.openhpid logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_openhpid import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_openhpid_output,
)


def test_openhpid_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "fuego_board_function_lib.sh").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_openhpid_check_passes_and_detects_failure() -> None:
    results = check_openhpid_output(" -> ps: TEST-PASS")
    assert results.passed == 1
    with pytest.raises(AssertionError, match="ps=FAIL"):
        check_openhpid_output(" -> ps: TEST-FAIL")
    with pytest.raises(AssertionError, match=r"missing=\['ps'\]"):
        check_openhpid_output("")
