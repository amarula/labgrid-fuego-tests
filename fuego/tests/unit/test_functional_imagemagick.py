# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.imagemagick logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_imagemagick import (
    DATA_DIR,
    EXPECTED_CASES,
    REQUIRED_PROGRAMS,
    SCRIPT_NAME,
    check_imagemagick_output,
)


def _passing_output() -> str:
    return "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES) + 1)
    )


def test_imagemagick_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "incantation.msl").is_file()
    assert (DATA_DIR / "images" / "rose.jpg").is_file()
    assert len(list((DATA_DIR / "images").iterdir())) >= 40
    assert len(REQUIRED_PROGRAMS) == 8


def test_imagemagick_check_passes_and_detects_failure() -> None:
    results = check_imagemagick_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="test12=FAIL"):
        check_imagemagick_output(
            _passing_output().replace("TEST-12 OK", "TEST-12 FAIL")
        )
    missing = "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES))
    )
    with pytest.raises(AssertionError, match=r"missing=\['test21'\]"):
        check_imagemagick_output(missing)
