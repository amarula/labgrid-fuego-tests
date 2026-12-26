# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.raspi_kinstall test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires Raspberry Pi kernel checkout/build, /boot installation, and "
    "board reboot support."
)


def test_raspi_kinstall() -> None:
    """Record why the Functional.raspi_kinstall Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
