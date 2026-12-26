# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.module_init_tools logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_module_init_tools import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    SPECS,
    check_module_init_tools_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_module_init_tools_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "fuego_board_function_lib.sh").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)
    assert SPECS == {"default": {"module": "uvesafb"}, "ufs": {"module": "ufs"}}


def test_module_init_tools_check_passes_and_detects_failure() -> None:
    results = check_module_init_tools_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="modprobe=FAIL"):
        check_module_init_tools_output(
            _passing_output().replace(
                " -> modprobe: TEST-PASS",
                " -> modprobe: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\['rmmod'\]"):
        check_module_init_tools_output(missing)
