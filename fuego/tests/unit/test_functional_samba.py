# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.samba logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_samba import (
    DATA_DIR,
    EXPECTED_CASES,
    REQUIRED_PROGRAMS,
    SCRIPT_NAME,
    check_samba_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_samba_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "fuego_board_function_lib.sh").is_file()
    assert (DATA_DIR / "tests").is_dir()
    assert (DATA_DIR / "data").is_dir()
    assert REQUIRED_PROGRAMS == ("samba", "expect", "smbclient", "sed")


def test_samba_check_passes_and_detects_failure() -> None:
    results = check_samba_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="smbd04=FAIL"):
        check_samba_output(
            _passing_output().replace(
                " -> smbd04: TEST-PASS",
                " -> smbd04: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\[.*\]"):
        check_samba_output(missing)
