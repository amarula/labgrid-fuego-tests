# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.logrotate logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_logrotate import (
    DATA_DIR,
    EXPECTED_CASES,
    check_logrotate_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_logrotate_data_assets_present() -> None:
    assert (DATA_DIR / "logrotate_test.sh").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)
    assert (DATA_DIR / "data" / "test.conf").is_file()
    assert (DATA_DIR / "data" / "test.conf.size").is_file()
    assert (DATA_DIR / "data" / "testlog100k").is_file()
    assert (DATA_DIR / "data" / "testlog.sh").is_file()


def test_logrotate_check_passes_and_detects_failure() -> None:
    results = check_logrotate_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="help=FAIL"):
        check_logrotate_output(
            _passing_output().replace("help: TEST-PASS", "help: TEST-FAIL")
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match="missing=\\['log status add'\\]"):
        check_logrotate_output(missing)
