# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.bgpd logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_bgpd import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    _sed_escape,
    check_bgpd_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_bgpd_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "fuego_board_function_lib.sh").is_file()
    assert (DATA_DIR / "data" / "bgpd.conf").is_file()
    assert (DATA_DIR / "data" / "zebra.conf").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_bgpd_check_passes_and_detects_failure() -> None:
    results = check_bgpd_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="syslog=FAIL"):
        check_bgpd_output(
            _passing_output().replace(
                " -> syslog: TEST-PASS",
                " -> syslog: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\['syslog'\]"):
        check_bgpd_output(missing)
    assert _sed_escape("a/b&c", "/") == "a\\/b\\&c"
    assert _sed_escape("a|b&c", "|") == "a\\|b\\&c"
