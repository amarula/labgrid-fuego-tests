# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.brctl logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_brctl import (
    DATA_DIR,
    EXPECTED_CASES,
    check_brctl_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_brctl_data_assets_present() -> None:
    assert (DATA_DIR / "brctl_test.sh").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_brctl_check_passes_and_detects_failure() -> None:
    results = check_brctl_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="brctl->show=PASS|brctl->show=FAIL"):
        check_brctl_output(
            _passing_output().replace(
                "brctl->show: TEST-PASS",
                "brctl->show: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match="missing=\\['brctl->showstp'\\]"):
        check_brctl_output(missing)
