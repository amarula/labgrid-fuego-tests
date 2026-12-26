# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.serial_rx_from_host test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires host and DUT serial device configuration and baud-rate "
    "specifications."
)


def test_serial_rx_from_host() -> None:
    """Record why the Functional.serial_rx_from_host Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
