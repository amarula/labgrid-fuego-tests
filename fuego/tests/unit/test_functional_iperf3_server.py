# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.iperf3_server logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_iperf3_server import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_iperf3_server_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_iperf3_server_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == len(EXPECTED_CASES)


def test_iperf3_server_check_passes_and_detects_failure() -> None:
    results = check_iperf3_server_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="TCP port=FAIL"):
        check_iperf3_server_output(
            _passing_output().replace(
                " -> TCP port: TEST-PASS",
                " -> TCP port: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\[.*version.*\]"):
        check_iperf3_server_output(missing)
