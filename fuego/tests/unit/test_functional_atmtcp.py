# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.atmtcp logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_atmtcp import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_atmtcp_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_atmtcp_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_atmtcp_check_passes_and_detects_failure() -> None:
    results = check_atmtcp_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="virtual=FAIL"):
        check_atmtcp_output(
            _passing_output().replace(
                " -> virtual: TEST-PASS",
                " -> virtual: TEST-FAIL",
            )
        )
    with pytest.raises(AssertionError, match=r"missing=\['virtual'\]"):
        check_atmtcp_output(" -> help: TEST-PASS")
