# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.fixesproto logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_fixesproto import (
    DATA_DIR,
    EXPECTED_CASES,
    check_fixesproto_output,
)


def _passing_output() -> str:
    return "\n".join(f"TEST-{index} OK" for index in range(1, 4))


def test_fixesproto_data_assets_present() -> None:
    assert (DATA_DIR / "run-tests.sh").is_file()


def test_fixesproto_check_passes_and_detects_failure() -> None:
    results = check_fixesproto_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="test2=FAIL"):
        check_fixesproto_output(
            _passing_output().replace("TEST-2 OK", "TEST-2 FAIL")
        )
    missing = "\n".join(f"TEST-{index} OK" for index in range(1, 3))
    with pytest.raises(AssertionError, match="missing=\\['test3'\\]"):
        check_fixesproto_output(missing)
