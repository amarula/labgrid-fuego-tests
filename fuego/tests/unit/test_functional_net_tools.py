# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.net-tools logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_net_tools import (
    DATA_DIR,
    EXPECTED_CASES,
    REQUIRED_PROGRAMS,
    SCRIPT_NAME,
    check_net_tools_output,
)


def _passing_output() -> str:
    return "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES) + 1)
    )


def test_net_tools_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert len(REQUIRED_PROGRAMS) == len(EXPECTED_CASES)


def test_net_tools_check_passes_and_detects_failure() -> None:
    results = check_net_tools_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="test1=FAIL"):
        check_net_tools_output(
            _passing_output().replace("TEST-1 OK", "TEST-1 FAIL")
        )
    missing = "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES))
    )
    with pytest.raises(AssertionError, match=r"missing=\['test7'\]"):
        check_net_tools_output(missing)
