# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.year2038 logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_year2038 import (
    DATA_DIR,
    SCRIPT_NAME,
    check_year2038_output,
)

_PASSING_OUTPUT = (
    "Tue Jan 19 03:14:01 2038\n"
    "Tue Jan 19 03:14:02 2038\n"
    "Tue Jan 19 03:14:03 2038"
)


def test_year2038_script_asset_is_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()


def test_year2038_check_output_passes() -> None:
    assert check_year2038_output(_PASSING_OUTPUT) == 0
    assert check_year2038_output(_PASSING_OUTPUT + "\nFri Dec 13 1901\n") == 1


def test_year2038_check_rejects_multiple_1901_dates() -> None:
    output = _PASSING_OUTPUT + "\n1901\n1901\n"
    with pytest.raises(AssertionError, match="2 matches"):
        check_year2038_output(output)
