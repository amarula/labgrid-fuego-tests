# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.iptables logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_iptables import (
    DATA_DIR,
    EXPECTED_CASES,
    SCRIPT_NAME,
    check_iptables_output,
)


def _passing_output() -> str:
    return "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES) + 1)
    )


def test_iptables_data_assets_present() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()


def test_iptables_check_passes_and_detects_failure() -> None:
    results = check_iptables_output(_passing_output())
    assert results.passed == len(EXPECTED_CASES)
    with pytest.raises(AssertionError, match="test8=FAIL"):
        check_iptables_output(
            _passing_output().replace("TEST-8 OK", "TEST-8 FAIL")
        )
    missing = "\n".join(
        f"TEST-{index} OK" for index in range(1, len(EXPECTED_CASES))
    )
    with pytest.raises(AssertionError, match=r"missing=\['test9'\]"):
        check_iptables_output(missing)
