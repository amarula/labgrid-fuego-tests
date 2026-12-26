# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.sdhi_0 test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires SDHI_DEV_NAME, SDHI_BLOCK_NUM, and SDHI_DRIVER_NAME "
    "configuration plus SD/MMC device access."
)


def test_sdhi_0() -> None:
    """Record why the Functional.sdhi_0 Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
