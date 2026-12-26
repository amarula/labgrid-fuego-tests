# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.netperf logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_netperf import (
    DATA_DIR,
    SCRIPT_NAME,
    check_netperf_rr_output,
    netperf_rr_command,
)


def test_functional_netperf_assets_and_command() -> None:
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert netperf_rr_command("10.0.0.1") == (
        "sh netperf-random_rr_script 10.0.0.1 50 5"
    )
    assert netperf_rr_command("10.0.0.2", "10", "3") == (
        "sh netperf-random_rr_script 10.0.0.2 10 3"
    )


def test_functional_netperf_check_output() -> None:
    passing = "\n".join(
        f"=== {value} iterations left ===" for value in range(5, 0, -1)
    )
    assert check_netperf_rr_output(passing) == 5
    with pytest.raises(AssertionError, match="missing netperf iteration"):
        check_netperf_rr_output("=== 4 iterations left ===")
    with pytest.raises(AssertionError, match=r"missing netperf iteration.*\[2, 1\]"):
        check_netperf_rr_output(
            "\n".join(
                f"=== {value} iterations left ===" for value in range(5, 2, -1)
            )
        )
