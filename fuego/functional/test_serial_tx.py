# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.serial_tx test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires a serial transmit peer and "
    "SERIAL_ID/SERIAL_DEV/FUNCTIONAL_SERIAL_TX_BAUDRATES configuration."
)


def test_serial_tx() -> None:
    """Record why the Functional.serial_tx Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
