# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.bind logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_bind import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_bind_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_bind_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "tests").is_dir()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) >= len(EXPECTED_CASES)
    assert (DATA_DIR / "fuego_board_function_lib.sh").is_file()
    assert (DATA_DIR / 'data').is_dir()


def test_bind_check_passes_and_detects_failure() -> None:
    results = check_bind_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match='chroot_chkconf=FAIL'):
        check_bind_output(
            _passing_output().replace(
                " -> chroot_chkconf: TEST-PASS",
                " -> chroot_chkconf: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\[.*\]"):
        check_bind_output(missing)
