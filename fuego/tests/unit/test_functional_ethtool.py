# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.ethtool logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_ethtool import (
    DATA_DIR,
    EXPECTED_CASES,
    check_ethtool_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_ethtool_data_assets_present() -> None:
    assert (DATA_DIR / "ethtool_test.sh").is_file()
    assert (DATA_DIR / "fuego_board_function_lib.sh").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_ethtool_check_passes_and_detects_failure() -> None:
    results = check_ethtool_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="show=FAIL"):
        check_ethtool_output(
            _passing_output().replace("show: TEST-PASS", "show: TEST-FAIL")
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match="missing=\\['show'\\]"):
        check_ethtool_output(missing)
