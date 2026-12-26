# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.LTP_one_test test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires a prebuilt Functional.LTP target tree and a selected LTP test "
    "name."
)


def test_ltp_one_test() -> None:
    """Record why the Functional.LTP_one_test Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
