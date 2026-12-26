# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.initscripts logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_initscripts import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_initscripts_output,
    parse_initscripts_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_initscripts_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_initscripts_check_passes_and_detects_failure() -> None:
    results = check_initscripts_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)

    skipped = _passing_output().replace(
        " -> ifdown_ifup: TEST-PASS",
        " -> ifdown_ifup: TEST-SKIP",
    )
    parsed = parse_initscripts_output(skipped)
    assert parsed.cases["ifdown_ifup"] == "SKIP"
    assert check_initscripts_output(skipped).cases["ifdown_ifup"] == "SKIP"

    with pytest.raises(AssertionError, match="halt=FAIL"):
        check_initscripts_output(
            _passing_output().replace(
                " -> halt: TEST-PASS",
                " -> halt: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\['sendsigs'\]"):
        check_initscripts_output(missing)
