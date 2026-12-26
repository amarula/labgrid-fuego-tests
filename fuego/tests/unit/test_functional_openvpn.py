# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.openvpn logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_openvpn import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_openvpn_output,
)


def _passing_output() -> str:
    return "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES
    )


def test_openvpn_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "fuego_board_function_lib.sh").is_file()
    assert (DATA_DIR / "data" / "testcli.conf").is_file()
    assert (DATA_DIR / "data" / "testsrv.conf").is_file()
    assert (DATA_DIR / "data" / "host-target.key").is_file()
    assert (DATA_DIR / "data" / "testenv.sh").is_file()
    assert len(list((DATA_DIR / "tests").glob("*.sh"))) == 6


def test_openvpn_check_passes_and_detects_failure() -> None:
    results = check_openvpn_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="syslog-ng_server=FAIL"):
        check_openvpn_output(
            _passing_output().replace(
                " -> syslog-ng_server: TEST-PASS",
                " -> syslog-ng_server: TEST-FAIL",
            )
        )
    missing = "\n".join(
        f" -> {name}: TEST-PASS" for name in EXPECTED_CASES[:-1]
    )
    with pytest.raises(AssertionError, match=r"missing=\['tun_server'\]"):
        check_openvpn_output(missing)
