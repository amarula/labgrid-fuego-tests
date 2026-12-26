# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.cryptsetup logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_cryptsetup import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_cryptsetup_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_cryptsetup_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_cryptsetup_check_passes_and_detects_failure() -> None:
    results = check_cryptsetup_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="create=FAIL"):
        check_cryptsetup_output(
            _passing_output().replace(
                " -> create: TEST-PASS",
                " -> create: TEST-FAIL",
            )
        )
    with pytest.raises(AssertionError, match=r"missing=\['help'\]"):
        check_cryptsetup_output(" -> create: TEST-PASS")
