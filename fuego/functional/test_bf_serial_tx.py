# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.BF_serial_tx test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires the board-farm serial client and "
    "SERIAL_ID/SERIAL_DEV/BAUD_RATES configuration."
)


def test_bf_serial_tx() -> None:
    """Record why the Functional.BF_serial_tx Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
