# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.nss logic."""
from __future__ import annotations

import pytest

from fuego.functional.test_nss import check_nss_output

_PASSING_OUTPUT = " -> nss: TEST-PASS\n"


def test_nss_check_passes() -> None:
    assert check_nss_output(_PASSING_OUTPUT) == {"nss": "PASS"}


def test_nss_check_detects_failure() -> None:
    with pytest.raises(AssertionError, match="nss test did not pass"):
        check_nss_output(" -> nss: TEST-FAIL\n")
