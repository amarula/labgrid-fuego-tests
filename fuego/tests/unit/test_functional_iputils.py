# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.iputils logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_iputils import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_iputils_output,
)


def _passing_output() -> str:
    return "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES) + 1)
    )


def test_iputils_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()


def test_iputils_check_passes_and_detects_failure() -> None:
    results = check_iputils_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="test3=FAIL"):
        check_iputils_output(
            _passing_output().replace("TEST-3 OK", "TEST-3 FAILED")
        )
    missing = "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES))
    )
    with pytest.raises(AssertionError, match=r"missing=\['test6'\]"):
        check_iputils_output(missing)
