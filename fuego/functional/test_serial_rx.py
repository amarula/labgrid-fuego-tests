# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.serial_rx test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires a serial receive peer and "
    "SERIAL_ID/SERIAL_DEV/FUNCTIONAL_SERIAL_RX_BAUDRATES configuration."
)


def test_serial_rx() -> None:
    """Record why the Functional.serial_rx Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
