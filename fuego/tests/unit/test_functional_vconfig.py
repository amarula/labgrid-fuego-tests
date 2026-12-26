# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.vconfig logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_vconfig import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_vconfig_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_vconfig_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "tests").is_dir()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) >= len(EXPECTED_CASES)


def test_vconfig_check_passes_and_detects_failure() -> None:
    results = check_vconfig_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match='add=FAIL'):
        check_vconfig_output(
            _passing_output().replace(
                " -> add: TEST-PASS",
                " -> add: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\[.*\]"):
        check_vconfig_output(missing)
