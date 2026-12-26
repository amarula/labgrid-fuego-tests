# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.reboot test."""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]
SKIP_REASON = (
    "Requires board reboot orchestration and power-control support; reboot "
    "tests are disabled by default."
)


def test_reboot() -> None:
    """Record why the Functional.reboot Fuego test is skipped."""
    pytest.skip(SKIP_REASON)
