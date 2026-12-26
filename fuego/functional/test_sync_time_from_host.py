# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.sync_time_from_host test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires root clock-setting permission and host/DUT time "
    "synchronization setup."
)


def test_sync_time_from_host() -> None:
    """Record why the Functional.sync_time_from_host Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
