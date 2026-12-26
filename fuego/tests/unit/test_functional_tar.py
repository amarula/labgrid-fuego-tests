# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.tar logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_tar import (
    DATA_DIR,
    EXPECTED_CASES,
    check_tar_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_tar_data_assets_are_present() -> None:
    assert (DATA_DIR / "tar_test.sh").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)
    for name in ("data/test.tar", "data/test.tar.gz", "data/test.tar.bz2"):
        assert (DATA_DIR / name).is_file()


def test_tar_check_output_passes() -> None:
    results = check_tar_output(_passing_output() + "\nignored line\n")
    assert results.cases == {name: "PASS" for name in EXPECTED_CASES}
    assert results.passed == len(EXPECTED_CASES)
    assert results.failed == 0


def test_tar_check_output_detects_failure_and_case_mismatch() -> None:
    with pytest.raises(AssertionError, match="create01=FAIL"):
        check_tar_output(
            _passing_output().replace(
                "create01: TEST-PASS",
                "create01: TEST-FAIL",
            )
        )

    missing = "\n".join(
        f" -> {name}: TEST-PASS"
        for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match="missing=\\['list03'\\]"):
        check_tar_output(missing)

    unexpected = _passing_output() + "\n -> extra: TEST-PASS"
    with pytest.raises(AssertionError, match="unexpected=\\['extra'\\]"):
        check_tar_output(unexpected)
