# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.expat logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_expat import (
    DATA_DIR,
    MAX_FAILED,
    MIN_PASSED,
    SUITE_ARCHIVE,
    check_expat_output,
)


def _output(passed: int, failed: int) -> str:
    lines = [f"file{index}.xml passed." for index in range(passed)]
    lines.extend(f"bad{index}.xml failed." for index in range(failed))
    return "\n".join(lines)


def test_expat_data_assets_present() -> None:
    assert SUITE_ARCHIVE.is_file()
    assert (DATA_DIR / "int_cast_fix.patch").is_file()
    assert (DATA_DIR / "xmltest.sh.patch").is_file()
    assert (DATA_DIR / "xmltest_use_local_xmlwf.patch").is_file()


def test_expat_criteria() -> None:
    assert check_expat_output(_output(MIN_PASSED, MAX_FAILED)) == (
        MIN_PASSED,
        MAX_FAILED,
    )
    assert check_expat_output(_output(MIN_PASSED + 5, 2)) == (
        MIN_PASSED + 5,
        2,
    )
    with pytest.raises(AssertionError, match="passed 1767 < 1768"):
        check_expat_output(_output(MIN_PASSED - 1, 0))
    with pytest.raises(AssertionError, match="failed 42 > 41"):
        check_expat_output(_output(MIN_PASSED, MAX_FAILED + 1))
